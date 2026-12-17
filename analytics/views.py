import csv
import json
from datetime import date, datetime, time as dt_time
from decimal import Decimal
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Avg, Sum, Max, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.models import CustomUser
from courses.models import Course
from enrollments.models import Enrollment
from payments.models import Order, Payment, Refund
from progress.models import CourseProgress, LessonProgress
from assessments.models import QuizAttempt, AssignmentSubmission
from live_classes.models import LiveClass, LiveClassAttendance, DemoBooking
from certificates.models import Certificate
from core.models import ContactInquiry
from accounts.permissions import trainer_required, admin_required
from analytics.models import ApplicationErrorLog, ObservabilityAlertConfig, LandingConversionEvent
from analytics.observability import ObservabilityService
from analytics.conversion import record_conversion_event


def _parse_date_bounds(request):
    start_raw = request.GET.get('start_date', '').strip()
    end_raw = request.GET.get('end_date', '').strip()
    course_raw = request.GET.get('course', '').strip()

    start_dt = None
    end_dt = None
    try:
        if start_raw:
            d = date.fromisoformat(start_raw)
            start_dt = timezone.make_aware(datetime.combine(d, dt_time.min))
    except ValueError:
        start_raw = ''
    try:
        if end_raw:
            d = date.fromisoformat(end_raw)
            end_dt = timezone.make_aware(datetime.combine(d, dt_time.max))
    except ValueError:
        end_raw = ''

    return start_raw, end_raw, course_raw, start_dt, end_dt


@trainer_required
def trainer_analytics_view(request):
    from interviews.models import InterviewSession, StudentJobReadiness

    trainer = request.user
    start_raw, end_raw, course_raw, start_dt, end_dt = _parse_date_bounds(request)

    all_trainer_courses = Course.objects.all() if trainer.is_administrator else Course.objects.filter(trainer=trainer)
    courses = all_trainer_courses.filter(id=course_raw) if course_raw else all_trainer_courses

    enroll_qs = Enrollment.objects.filter(course__in=courses, is_active=True)
    if start_dt:
        enroll_qs = enroll_qs.filter(enrolled_at__gte=start_dt)
    if end_dt:
        enroll_qs = enroll_qs.filter(enrolled_at__lte=end_dt)

    student_ids = list(enroll_qs.values_list('user_id', flat=True).distinct())
    students = CustomUser.objects.filter(id__in=student_ids, role=CustomUser.Role.STUDENT).order_by('email')
    total_students = students.count()
    active_students = CourseProgress.objects.filter(course__in=courses, user_id__in=student_ids).values('user_id').distinct().count()

    # Attendance metrics
    att_qs = LiveClassAttendance.objects.filter(live_class__course__in=courses)
    if start_dt:
        att_qs = att_qs.filter(live_class__scheduled_start_time__gte=start_dt)
    if end_dt:
        att_qs = att_qs.filter(live_class__scheduled_start_time__lte=end_dt)
    att_total = att_qs.count()
    att_present = att_qs.filter(status__in=['PRESENT', 'LATE']).count()
    attendance_rate = round((att_present / att_total) * 100, 1) if att_total > 0 else 0.0

    # Assignment performance
    sub_qs = AssignmentSubmission.objects.filter(assignment__course__in=courses)
    if start_dt:
        sub_qs = sub_qs.filter(submitted_at__gte=start_dt)
    if end_dt:
        sub_qs = sub_qs.filter(submitted_at__lte=end_dt)
    graded_subs = sub_qs.filter(is_graded=True, marks_obtained__isnull=False).select_related('assignment')
    if graded_subs.exists():
        pcts = [((s.marks_obtained / s.assignment.max_marks) * 100) for s in graded_subs if s.assignment.max_marks > 0]
        avg_assignment_pct = round(sum(pcts) / len(pcts), 1) if pcts else 0.0
    else:
        avg_assignment_pct = 0.0

    # Mock Interview & Job Readiness across trainer's students
    interviews_qs = InterviewSession.objects.filter(user_id__in=student_ids, status=InterviewSession.Status.COMPLETED)
    avg_mock_score = round(float(interviews_qs.aggregate(v=Avg('overall_score'))['v'] or 0.0), 1)
    readiness_qs = StudentJobReadiness.objects.filter(student_id__in=student_ids)
    readiness_stats = {
        'eligible': readiness_qs.filter(status=StudentJobReadiness.Status.ELIGIBLE).count(),
        'pending_review': readiness_qs.filter(status=StudentJobReadiness.Status.PENDING_REVIEW).count(),
        'in_progress': readiness_qs.filter(status=StudentJobReadiness.Status.IN_PROGRESS).count(),
        'not_eligible': readiness_qs.filter(status=StudentJobReadiness.Status.NOT_ELIGIBLE).count(),
    }

    course_stats = []
    for c in courses:
        enroll_count = Enrollment.objects.filter(course=c, is_active=True).count()
        progresses = CourseProgress.objects.filter(course=c)
        avg_pct = progresses.aggregate(avg=Avg('completion_percentage'))['avg'] or 0.0
        completed_count = progresses.filter(is_completed=True).count()
        c_att = LiveClassAttendance.objects.filter(live_class__course=c)
        c_att_pct = round((c_att.filter(status__in=['PRESENT', 'LATE']).count() / c_att.count()) * 100, 1) if c_att.count() > 0 else 0.0
        course_stats.append({
            'course': c,
            'enrollments': enroll_count,
            'avg_completion': round(float(avg_pct), 1),
            'completed_students': completed_count,
            'attendance_pct': c_att_pct,
        })

    quiz_attempts = QuizAttempt.objects.filter(quiz__course__in=courses)
    if start_dt:
        quiz_attempts = quiz_attempts.filter(attempted_at__gte=start_dt)
    if end_dt:
        quiz_attempts = quiz_attempts.filter(attempted_at__lte=end_dt)
    avg_quiz_score = quiz_attempts.aggregate(avg=Avg('percentage'))['avg'] or 0.0

    # Student-wise performance & advisory support detection
    student_rows = []
    students_needing_support = 0
    for stu in students[:40]:
        cp_avg = float(CourseProgress.objects.filter(user=stu, course__in=courses).aggregate(v=Avg('completion_percentage'))['v'] or 0.0)
        q_avg = float(QuizAttempt.objects.filter(student=stu, quiz__course__in=courses).aggregate(v=Avg('percentage'))['v'] or 0.0)
        best_mock = float(InterviewSession.objects.filter(user=stu, status=InterviewSession.Status.COMPLETED).aggregate(v=Max('overall_score'))['v'] or 0.0)
        stu_att = LiveClassAttendance.objects.filter(student=stu, live_class__course__in=courses)
        stu_att_pct = round((stu_att.filter(status__in=['PRESENT', 'LATE']).count() / stu_att.count()) * 100, 1) if stu_att.count() > 0 else None
        sr = StudentJobReadiness.objects.filter(student=stu).first()
        needs_support = (cp_avg < 40.0) or (q_avg > 0 and q_avg < 60.0) or (stu_att_pct is not None and stu_att_pct < 60.0)
        if needs_support:
            students_needing_support += 1
        student_rows.append({
            'student': stu,
            'course_pct': round(cp_avg, 1),
            'quiz_pct': round(q_avg, 1),
            'best_mock': round(best_mock, 1),
            'attendance_pct': stu_att_pct,
            'readiness_status': sr.get_status_display() if sr else 'Not Started',
            'needs_support': needs_support,
        })

    context = {
        'course_stats': course_stats,
        'all_courses': all_trainer_courses,
        'selected_course_id': course_raw,
        'start_date': start_raw,
        'end_date': end_raw,
        'total_students': total_students,
        'active_students': active_students,
        'attendance_rate': attendance_rate,
        'att_total': att_total,
        'avg_assignment_pct': avg_assignment_pct,
        'assignment_submissions_count': sub_qs.count(),
        'avg_quiz_score': round(float(avg_quiz_score), 1),
        'total_attempts': quiz_attempts.count(),
        'avg_mock_score': avg_mock_score,
        'readiness_stats': readiness_stats,
        'student_rows': student_rows,
        'students_needing_support': students_needing_support,
    }
    return render(request, 'analytics/trainer_analytics.html', context)


@admin_required
def admin_analytics_view(request):
    from interviews.models import (
        InterviewSession,
        EvaluationConfig,
        StudentJobReadiness,
        JobOpportunity,
        JobApplication,
    )

    start_raw, end_raw, course_raw, start_dt, end_dt = _parse_date_bounds(request)

    orders_qs = Order.objects.all()
    if course_raw:
        orders_qs = orders_qs.filter(Q(course_id=course_raw) | Q(combo_package__courses__id=course_raw)).distinct()
    if start_dt:
        orders_qs = orders_qs.filter(created_at__gte=start_dt)
    if end_dt:
        orders_qs = orders_qs.filter(created_at__lte=end_dt)

    completed_orders = orders_qs.filter(status=Order.Status.COMPLETED)
    total_revenue = completed_orders.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    individual_revenue = completed_orders.filter(item_type=Order.ItemType.COURSE).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    combo_revenue = completed_orders.filter(item_type=Order.ItemType.COMBO).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    total_discounts = completed_orders.aggregate(total=Sum('discount_amount'))['total'] or Decimal('0.00')

    payments_qs = Payment.objects.filter(order__in=orders_qs)
    verified_payments_count = payments_qs.filter(status=Payment.Status.SUCCESS).count()
    pending_payments_count = orders_qs.filter(status=Order.Status.PENDING).count()
    refunds_qs = Refund.objects.filter(payment__order__in=orders_qs)
    refunds_amount = refunds_qs.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    net_revenue = max(Decimal('0.00'), total_revenue - refunds_amount)

    if request.GET.get('export') == 'financial_csv':
        from core.audit import AuditService
        AuditService.log(
            'FINANCIAL_LEDGER_EXPORTED',
            actor=request.user,
            request=request,
            target_type='Analytics',
            metadata={'orders_count': orders_qs.count()},
        )
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = 'attachment; filename="skillcraft_financial_ledger.csv"'
        writer = csv.writer(resp)
        writer.writerow(['Order Number', 'Student Email', 'Item Type', 'Course / Package', 'Applied Code', 'Discount (INR)', 'Total Amount (INR)', 'Status', 'Created At (IST)'])
        for o in orders_qs.select_related('user', 'course', 'combo_package').order_by('-created_at'):
            item_name = o.course.title if o.course else (o.combo_package.title if o.combo_package else o.item_type)
            writer.writerow([
                o.order_number,
                o.user.email,
                o.get_item_type_display(),
                item_name,
                o.applied_code or '',
                f"{o.discount_amount:.2f}",
                f"{o.total_amount:.2f}",
                o.status,
                timezone.localtime(o.created_at).strftime('%Y-%m-%d %H:%M'),
            ])
        return resp

    monthly_orders = (
        completed_orders.annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(
            orders_count=Count('id'),
            gross_revenue=Sum('total_amount'),
            discounts=Sum('discount_amount'),
        )
        .order_by('-month')[:12]
    )
    monthly_refunds_map = {
        row['month']: (row['refunded'] or Decimal('0.00'))
        for row in refunds_qs.annotate(month=TruncMonth('created_at')).values('month').annotate(refunded=Sum('amount'))
    }
    monthly_financial_rows = []
    for m_row in monthly_orders:
        m_dt = m_row['month']
        gross = m_row['gross_revenue'] or Decimal('0.00')
        refunded = monthly_refunds_map.get(m_dt, Decimal('0.00'))
        monthly_financial_rows.append({
            'month': m_dt,
            'orders_count': m_row['orders_count'],
            'gross_revenue': gross,
            'discounts': m_row['discounts'] or Decimal('0.00'),
            'refunds': refunded,
            'net_revenue': max(Decimal('0.00'), gross - refunded),
        })

    reg_qs = CustomUser.objects.filter(role=CustomUser.Role.STUDENT)
    if start_dt:
        reg_qs = reg_qs.filter(created_at__gte=start_dt)
    if end_dt:
        reg_qs = reg_qs.filter(created_at__lte=end_dt)
    total_registrations = reg_qs.count()

    enr_qs = Enrollment.objects.filter(is_active=True)
    if course_raw:
        enr_qs = enr_qs.filter(course_id=course_raw)
    if start_dt:
        enr_qs = enr_qs.filter(enrolled_at__gte=start_dt)
    if end_dt:
        enr_qs = enr_qs.filter(enrolled_at__lte=end_dt)
    total_enrollments = enr_qs.count()

    certs_qs = Certificate.objects.all()
    if course_raw:
        certs_qs = certs_qs.filter(course_id=course_raw)
    certificates_generated_count = certs_qs.count()

    demo_qs = DemoBooking.objects.all()
    if course_raw:
        demo_qs = demo_qs.filter(course_id=course_raw)
    demo_bookings_total = demo_qs.count()
    demo_bookings_approved = demo_qs.filter(status__in=[DemoBooking.Status.APPROVED, DemoBooking.Status.COMPLETED]).count()

    enquiries_qs = ContactInquiry.objects.all()
    enquiry_count = enquiries_qs.count()
    enquiry_emails = list(enquiries_qs.values_list('email', flat=True))
    converted_enquiries = CustomUser.objects.filter(email__in=enquiry_emails, enrollments__is_active=True).distinct().count() if enquiry_emails else 0
    enquiry_conversion_pct = round((converted_enquiries / enquiry_count) * 100, 1) if enquiry_count > 0 else 0.0

    # Category breakdown
    category_data = Course.objects.values('category__name').annotate(total_courses=Count('id'), total_enrollments=Count('enrollments')).order_by('-total_enrollments')

    # Mock Interview & Career Readiness Telemetry
    all_interviews = InterviewSession.objects.all()
    completed_interviews = all_interviews.filter(status=InterviewSession.Status.COMPLETED)
    avg_interview_score = completed_interviews.aggregate(avg=Avg('overall_score'))['avg'] or 0.0
    eval_cfg = EvaluationConfig.get_active()
    cleared_interviews_count = (
        completed_interviews.filter(overall_score__gte=eval_cfg.passing_score).values('user').distinct().count()
    )

    readiness_counts = {
        'pending_review': StudentJobReadiness.objects.filter(status=StudentJobReadiness.Status.PENDING_REVIEW).count(),
        'eligible': StudentJobReadiness.objects.filter(status=StudentJobReadiness.Status.ELIGIBLE).count(),
        'in_progress': StudentJobReadiness.objects.filter(status=StudentJobReadiness.Status.IN_PROGRESS).count(),
        'not_eligible': StudentJobReadiness.objects.filter(status=StudentJobReadiness.Status.NOT_ELIGIBLE).count(),
    }

    published_jobs_count = JobOpportunity.objects.filter(is_active=True).count()
    total_jobs_count = JobOpportunity.objects.count()
    applications_qs = JobApplication.objects.all()
    app_status_breakdown = applications_qs.values('status').annotate(count=Count('id')).order_by('-count')

    # Course-wise Report
    courses_all = Course.objects.filter(is_published=True).order_by('title')
    target_courses = courses_all.filter(id=course_raw) if course_raw else courses_all
    course_report_rows = []
    for c in target_courses:
        c_rev = Order.objects.filter(course=c, status=Order.Status.COMPLETED).aggregate(v=Sum('total_amount'))['v'] or Decimal('0.00')
        c_enr = Enrollment.objects.filter(course=c, is_active=True).count()
        c_comp = float(CourseProgress.objects.filter(course=c).aggregate(v=Avg('completion_percentage'))['v'] or 0.0)
        c_certs = Certificate.objects.filter(course=c).count()
        course_report_rows.append({
            'course': c,
            'enrollments': c_enr,
            'revenue': c_rev,
            'avg_completion': round(c_comp, 1),
            'certificates': c_certs,
        })

    # Student-wise Summary Report
    student_report_rows = []
    for stu in CustomUser.objects.filter(role=CustomUser.Role.STUDENT).order_by('-created_at')[:30]:
        s_enr = Enrollment.objects.filter(user=stu, is_active=True).count()
        s_prog = float(CourseProgress.objects.filter(user=stu).aggregate(v=Avg('completion_percentage'))['v'] or 0.0)
        s_mock = float(InterviewSession.objects.filter(user=stu, status=InterviewSession.Status.COMPLETED).aggregate(v=Max('overall_score'))['v'] or 0.0)
        sr = StudentJobReadiness.objects.filter(student=stu).first()
        student_report_rows.append({
            'student': stu,
            'enrollments': s_enr,
            'avg_completion': round(s_prog, 1),
            'best_mock': round(s_mock, 1),
            'readiness': sr.get_status_display() if sr else 'Not Started',
        })

    context = {
        'total_revenue': total_revenue,
        'net_revenue': net_revenue,
        'total_discounts': total_discounts,
        'monthly_financial_rows': monthly_financial_rows,
        'individual_revenue': individual_revenue,
        'combo_revenue': combo_revenue,
        'verified_payments_count': verified_payments_count,
        'pending_payments_count': pending_payments_count,
        'refunds_count': refunds_qs.count(),
        'refunds_amount': refunds_amount,
        'total_registrations': total_registrations,
        'total_enrollments': total_enrollments,
        'demo_bookings_total': demo_bookings_total,
        'demo_bookings_approved': demo_bookings_approved,
        'enquiry_count': enquiry_count,
        'enquiry_conversion_pct': enquiry_conversion_pct,
        'certificates_generated_count': certificates_generated_count,
        'category_data': category_data,
        'total_mock_interviews': all_interviews.count(),
        'completed_mock_interviews': completed_interviews.count(),
        'avg_interview_score': round(float(avg_interview_score), 1),
        'cleared_students_count': cleared_interviews_count,
        'readiness_counts': readiness_counts,
        'published_jobs_count': published_jobs_count,
        'total_jobs_count': total_jobs_count,
        'total_applications_count': applications_qs.count(),
        'app_status_breakdown': app_status_breakdown,
        'all_courses': courses_all,
        'selected_course_id': course_raw,
        'start_date': start_raw,
        'end_date': end_raw,
        'course_report_rows': course_report_rows,
        'student_report_rows': student_report_rows,
        'conversion_funnel': {
            'page_views': LandingConversionEvent.objects.filter(event_type=LandingConversionEvent.EventType.PAGE_VIEW).count(),
            'cta_clicks': LandingConversionEvent.objects.filter(event_type=LandingConversionEvent.EventType.CTA_CLICK).count(),
            'enquiries': LandingConversionEvent.objects.filter(event_type=LandingConversionEvent.EventType.ENQUIRY).count(),
            'registrations': LandingConversionEvent.objects.filter(event_type=LandingConversionEvent.EventType.REGISTRATION).count(),
        },
        'top_utm_sources': list(
            LandingConversionEvent.objects.exclude(utm_source='')
            .values('utm_source')
            .annotate(total=Count('id'))
            .order_by('-total')[:8]
        ),
    }
    return render(request, 'analytics/admin_analytics.html', context)


@csrf_exempt
@require_POST
def track_landing_cta_api(request):
    """Lightweight endpoint to record CTA click events from landing/catalog pages (#24)."""
    try:
        body = json.loads((request.body or b'{}').decode('utf-8'))
    except Exception:
        body = {}
    cta_label = str(body.get('cta_label', '')).strip()[:120]
    page_path = str(body.get('page_path', '')).strip()[:255] or '/'
    utm_source = str(body.get('utm_source', '')).strip()[:120]
    if utm_source:
        LandingConversionEvent.objects.create(
            page_path=page_path,
            event_type=LandingConversionEvent.EventType.CTA_CLICK,
            cta_label=cta_label,
            utm_source=utm_source,
        )
    else:
        record_conversion_event(
            request,
            LandingConversionEvent.EventType.CTA_CLICK,
            page_path=page_path,
            cta_label=cta_label,
        )
    return JsonResponse({'status': 'ok'})


def public_health_check_view(request):
    """Lightweight sanitized health probe suitable for Render/load balancers without exposing secrets or data."""
    db = ObservabilityService.check_database_health()
    return JsonResponse(
        {
            'status': 'ok' if db['ok'] else 'degraded',
            'database': 'connected' if db['ok'] else 'error',
            'engine': db['engine'],
            'latency_ms': db['latency_ms'],
        },
        status=200 if db['ok'] else 503,
    )


@admin_required
def system_health_view(request):
    """Admin-only production observability dashboard with redacted error logs, broken media, and retry controls."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'resolve_error':
            err = ApplicationErrorLog.objects.filter(id=request.POST.get('error_id')).first()
            if err:
                err.is_resolved = True
                err.resolved_by = request.user
                err.save(update_fields=['is_resolved', 'resolved_by'])
                messages.success(request, "Log entry marked as resolved.")
        elif action == 'resolve_all_errors':
            updated = ApplicationErrorLog.objects.filter(is_resolved=False).update(
                is_resolved=True, resolved_by=request.user
            )
            messages.success(request, f"Marked {updated} log entries resolved.")
        elif action == 'retry_receipt':
            ok, msg = ObservabilityService.retry_failed_receipt(request.POST.get('payment_id'))
            (messages.success if ok else messages.error)(request, msg)
        elif action == 'retry_notification':
            ok, msg = ObservabilityService.retry_failed_notification(request.POST.get('notif_id'))
            (messages.success if ok else messages.error)(request, msg)
        elif action == 'update_alert_config':
            cfg = ObservabilityAlertConfig.get_active()
            try:
                cfg.slow_request_threshold_ms = max(100, int(request.POST.get('slow_request_threshold_ms', 1500)))
            except (TypeError, ValueError):
                pass
            try:
                cfg.error_burst_threshold = max(1, int(request.POST.get('error_burst_threshold', 5)))
            except (TypeError, ValueError):
                pass
            cfg.alert_email = (request.POST.get('alert_email') or '').strip()[:254]
            cfg.enable_exception_capture = request.POST.get('enable_exception_capture') == 'on'
            cfg.save()
            messages.success(request, "Observability alert thresholds updated.")
        return redirect('analytics:system_health')

    snapshot = ObservabilityService.get_system_snapshot()
    return render(request, 'analytics/system_health.html', {'snapshot': snapshot})
