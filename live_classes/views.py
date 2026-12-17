from datetime import date, time
import hmac
import hashlib
import json
import os
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db.models import Count, Q
from .models import LiveClass, LiveClassAttendance, DemoSession, DemoBooking, LiveClassProviderConfig, ClassReminderDispatch
from .forms import LiveClassScheduleForm
from courses.models import Course
from courses.services import InstructorAccessService
from enrollments.models import Enrollment
from accounts.models import CustomUser
from accounts.permissions import trainer_required, admin_required
from accounts.email_utils import send_email_detailed, _render_branded_card
from core.notifications import NotificationService
from core.models import Notification


def _has_trainer_conflict(trainer, start_time, duration_minutes, exclude_id=None):
    """Detects overlapping scheduled live sessions for the same trainer."""
    end_time = start_time + timezone.timedelta(minutes=duration_minutes or 60)
    qs = LiveClass.objects.filter(trainer=trainer).exclude(status=LiveClass.Status.CANCELLED)
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    for existing in qs:
        ex_start = existing.scheduled_start_time
        ex_end = ex_start + timezone.timedelta(minutes=existing.duration_minutes or 60)
        if start_time < ex_end and ex_start < end_time:
            return existing
    return None


def _compute_student_attendance_summary(student, course_id=None):
    enr_qs = Enrollment.objects.filter(user=student, is_active=True)
    if course_id:
        enr_qs = enr_qs.filter(course_id=course_id)
    course_ids = list(enr_qs.values_list('course_id', flat=True))
    now = timezone.now()

    conducted_classes = LiveClass.objects.filter(
        course_id__in=course_ids
    ).exclude(status=LiveClass.Status.CANCELLED).filter(
        Q(status=LiveClass.Status.COMPLETED) | Q(scheduled_start_time__lte=now)
    ).select_related('course').order_by('-scheduled_start_time')

    records = {
        att.live_class_id: att
        for att in LiveClassAttendance.objects.filter(student=student, live_class__in=conducted_classes)
    }

    history = []
    present_or_late = 0
    absent_count = 0
    for cls in conducted_classes:
        att = records.get(cls.id)
        status = att.status if att else LiveClassAttendance.AttendanceStatus.ABSENT
        if status in (LiveClassAttendance.AttendanceStatus.PRESENT, LiveClassAttendance.AttendanceStatus.LATE):
            present_or_late += 1
        elif status == LiveClassAttendance.AttendanceStatus.ABSENT:
            absent_count += 1
        history.append({
            'live_class': cls,
            'status': status,
            'attendance': att,
        })

    total = conducted_classes.count()
    pct = round((present_or_late / total) * 100, 1) if total > 0 else 0.0
    return {
        'total_sessions': total,
        'attended_count': present_or_late,
        'missed_count': absent_count,
        'attendance_pct': pct,
        'history': history,
    }


@login_required
def live_classes_list_view(request):
    """
    Displays course-wise upcoming and past live classes, attendance summary,
    and trainer scheduling/attendance management controls.
    """
    now = timezone.now()
    course_filter = request.GET.get('course', '').strip()
    is_staff_role = request.user.is_trainer or request.user.is_administrator

    if is_staff_role:
        courses = InstructorAccessService.accessible_courses_queryset(request.user).filter(is_published=True)
        upcoming_qs = LiveClass.objects.filter(
            scheduled_start_time__gte=now - timezone.timedelta(hours=2)
        ).select_related('course', 'trainer').order_by('scheduled_start_time')
        past_qs = LiveClass.objects.filter(
            scheduled_start_time__lt=now - timezone.timedelta(hours=2)
        ).select_related('course', 'trainer').order_by('-scheduled_start_time')
        attendance_summary = None
    else:
        enrolled_course_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        courses = Course.objects.filter(id__in=enrolled_course_ids)
        upcoming_qs = LiveClass.objects.filter(
            course_id__in=enrolled_course_ids,
            scheduled_start_time__gte=now - timezone.timedelta(hours=2)
        ).select_related('course', 'trainer').order_by('scheduled_start_time')
        past_qs = LiveClass.objects.filter(
            course_id__in=enrolled_course_ids,
            scheduled_start_time__lt=now - timezone.timedelta(hours=2)
        ).select_related('course', 'trainer').order_by('-scheduled_start_time')
        attendance_summary = _compute_student_attendance_summary(request.user, course_id=course_filter or None)

    if course_filter:
        upcoming_qs = upcoming_qs.filter(course_id=course_filter)
        past_qs = past_qs.filter(course_id=course_filter)

    context = {
        'upcoming_classes': upcoming_qs,
        'past_classes': past_qs[:15],
        'courses': courses,
        'selected_course_id': course_filter,
        'is_trainer': is_staff_role,
        'attendance_summary': attendance_summary,
    }
    return render(request, 'live_classes/list.html', context)


@login_required
def join_live_class_view(request, class_id):
    live_class = get_object_or_404(LiveClass, id=class_id)

    has_access = False
    if request.user.is_administrator or request.user == live_class.trainer:
        has_access = True
    else:
        has_access = Enrollment.objects.filter(user=request.user, course=live_class.course, is_active=True).exists()

    if not has_access:
        messages.error(request, "Enrollment in this course is required to join this live masterclass.")
        return redirect('courses:detail', slug=live_class.course.slug)

    # Record join timestamp and mark initial Present for students
    if request.user.is_student:
        att, created = LiveClassAttendance.objects.get_or_create(
            live_class=live_class,
            student=request.user,
            defaults={
                'status': LiveClassAttendance.AttendanceStatus.PRESENT,
                'joined_at': timezone.now(),
            },
        )
        if not created and not att.joined_at:
            att.joined_at = timezone.now()
            att.save(update_fields=['joined_at', 'updated_at'])

    return redirect(live_class.meeting_link)


@trainer_required
def schedule_live_class_view(request):
    if request.method == 'POST':
        form = LiveClassScheduleForm(request.POST)
        if form.is_valid():
            live_class = form.save(commit=False)
            if not InstructorAccessService.has_course_permission(request.user, live_class.course, permission='live_class'):
                messages.error(request, "You are not authorized to schedule live classes for this course.")
                return redirect('live_classes:list')
            conflict = _has_trainer_conflict(request.user, live_class.scheduled_start_time, live_class.duration_minutes)
            if conflict:
                messages.error(
                    request,
                    f"Scheduling conflict detected with '{conflict.title}' at {timezone.localtime(conflict.scheduled_start_time).strftime('%b %d, %I:%M %p')}.",
                )
                return render(request, 'live_classes/schedule.html', {'form': form})

            live_class.trainer = request.user
            live_class.history_log = [{
                'event': 'SCHEDULED',
                'at': timezone.now().isoformat(),
                'by': request.user.email,
                'start_time': live_class.scheduled_start_time.isoformat(),
            }]
            live_class.save()
            InstructorAccessService.log_activity(live_class.course, request.user, 'Scheduled Live Class', live_class.title)
            from accounts.email_utils import send_live_class_notification
            enrolled = Enrollment.objects.filter(course=live_class.course, is_active=True).select_related('user')
            notified = 0
            for enr in enrolled:
                if send_live_class_notification(enr.user, live_class, action='scheduled'):
                    notified += 1
            messages.success(
                request,
                f"Live class '{live_class.title}' scheduled successfully! Notified {notified} enrolled student(s)."
            )
            return redirect('live_classes:list')
    else:
        form = LiveClassScheduleForm()

    return render(request, 'live_classes/schedule.html', {'form': form})


@trainer_required
def cancel_live_class_view(request, class_id):
    if request.method == 'POST':
        live_class = get_object_or_404(LiveClass, id=class_id)
        if InstructorAccessService.has_course_permission(request.user, live_class.course, permission='live_class') or live_class.trainer == request.user:
            live_class.status = LiveClass.Status.CANCELLED
            log = list(live_class.history_log or [])
            log.append({'event': 'CANCELLED', 'at': timezone.now().isoformat(), 'by': request.user.email})
            live_class.history_log = log
            live_class.save(update_fields=['status', 'history_log'])
            InstructorAccessService.log_activity(live_class.course, request.user, 'Cancelled Live Class', live_class.title)
            messages.success(request, f"Live class '{live_class.title}' cancelled.")
        else:
            messages.error(request, "You are not authorized to cancel this live class.")
    return redirect('live_classes:list')


@trainer_required
def delete_live_class_view(request, class_id):
    if request.method != 'POST':
        return redirect('live_classes:list')
    live_class = get_object_or_404(LiveClass.objects.select_related('course'), id=class_id)
    if not (
        InstructorAccessService.has_course_permission(request.user, live_class.course, permission='live_class')
        or live_class.trainer == request.user
    ):
        messages.error(request, "You are not authorized to delete this live class.")
        return redirect('live_classes:list')

    title = live_class.title
    course = live_class.course
    live_class.delete()
    InstructorAccessService.log_activity(course, request.user, 'Deleted Live Class', title)
    messages.success(request, f"Live class '{title}' deleted.")
    return redirect('live_classes:list')


@trainer_required
def reschedule_live_class_view(request, class_id):
    live_class = get_object_or_404(LiveClass, id=class_id)
    if not (InstructorAccessService.has_course_permission(request.user, live_class.course, permission='live_class') or live_class.trainer == request.user):
        messages.error(request, "Unauthorized to reschedule this session.")
        return redirect('live_classes:list')

    if request.method == 'POST':
        new_start_raw = request.POST.get('scheduled_start_time', '').strip()
        new_link = request.POST.get('meeting_link', '').strip() or live_class.meeting_link
        try:
            from django.utils.dateparse import parse_datetime
            parsed = parse_datetime(new_start_raw)
            if parsed is None:
                raise ValueError("Invalid datetime")
            if timezone.is_naive(parsed):
                parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
        except Exception:
            messages.error(request, "Please provide a valid date and time for rescheduling.")
            return redirect('live_classes:list')

        conflict = _has_trainer_conflict(live_class.trainer, parsed, live_class.duration_minutes, exclude_id=live_class.id)
        if conflict:
            messages.error(request, f"Schedule conflict with '{conflict.title}'. Choose another slot.")
            return redirect('live_classes:list')

        live_class.scheduled_start_time = parsed
        live_class.meeting_link = new_link
        live_class.status = LiveClass.Status.RESCHEDULED
        live_class.reschedule_count += 1
        log = list(live_class.history_log or [])
        log.append({'event': 'RESCHEDULED', 'at': timezone.now().isoformat(), 'by': request.user.email, 'new_time': parsed.isoformat()})
        live_class.history_log = log
        live_class.save(update_fields=['scheduled_start_time', 'meeting_link', 'status', 'reschedule_count', 'history_log'])
        for enr in Enrollment.objects.filter(course=live_class.course, is_active=True).select_related('user'):
            NotificationService.notify(
                user=enr.user,
                category=Notification.Category.LIVE_CLASS,
                title=f"Class Rescheduled: {live_class.title}",
                message=f"Moved to {timezone.localtime(parsed).strftime('%b %d, %Y %I:%M %p')}.",
                action_url='/live-classes/',
                created_by=request.user,
            )
        messages.success(request, f"Live class '{live_class.title}' rescheduled cleanly.")
    return redirect('live_classes:list')


@trainer_required
def manage_meeting_integrations_view(request):
    """Configurable Zoom / Google Meet / Microsoft Teams integration settings (secrets kept in env)."""
    providers = []
    for code, _label in LiveClass.Provider.choices:
        if code == LiveClass.Provider.CUSTOM:
            continue
        cfg, _ = LiveClassProviderConfig.objects.get_or_create(provider=code)
        providers.append(cfg)

    if request.method == 'POST' and request.user.is_administrator:
        prov_code = request.POST.get('provider', '')
        cfg = get_object_or_404(LiveClassProviderConfig, provider=prov_code)
        cfg.is_enabled = bool(request.POST.get('is_enabled'))
        cfg.client_id = request.POST.get('client_id', '').strip()[:200]
        cfg.account_id = request.POST.get('account_id', '').strip()[:200]
        cfg.webhook_secret_env_key = request.POST.get('webhook_secret_env_key', '').strip()[:100]
        cfg.default_meeting_prefix = request.POST.get('default_meeting_prefix', '').strip()
        cfg.notes = request.POST.get('notes', '').strip()
        cfg.updated_by = request.user
        cfg.save()
        messages.success(request, f"Updated {cfg.get_provider_display()} integration configuration.")
        return redirect('live_classes:manage_integrations')

    return render(request, 'live_classes/manage_integrations.html', {'providers': providers})


@csrf_exempt
def meeting_provider_webhook_api(request, provider: str):
    """Verifies incoming Zoom/Meet/Teams webhooks via HMAC and updates authorized meeting/attendance records."""
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    provider_code = provider.upper()
    cfg = LiveClassProviderConfig.objects.filter(provider=provider_code, is_enabled=True).first()
    if not cfg:
        return JsonResponse({'status': 'ignored', 'reason': 'Provider disabled or unconfigured'}, status=202)

    secret_env = cfg.webhook_secret_env_key or f"{provider_code}_WEBHOOK_SECRET"
    secret = os.getenv(secret_env, '')
    if secret:
        sig = request.headers.get('X-Signature', '')
        expected = hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            from analytics.observability import ObservabilityService
            ObservabilityService.record_event(
                'WEBHOOK_FAILURE',
                'live_classes.meeting_webhook',
                'Live-class provider webhook signature verification failed.',
                path=request.path,
            )
            return HttpResponse("Invalid webhook signature", status=401)

    try:
        payload = json.loads(request.body)
    except Exception as exc:
        from analytics.observability import ObservabilityService
        ObservabilityService.record_event(
            'WEBHOOK_FAILURE',
            'live_classes.meeting_webhook',
            f'Invalid live-class webhook JSON payload: {exc}',
            path=request.path,
        )
        return HttpResponseBadRequest("Invalid JSON payload")

    meeting_id = str(payload.get('external_meeting_id', '')).strip()
    event_type = str(payload.get('event', '')).lower()
    if not meeting_id:
        return HttpResponseBadRequest("external_meeting_id required")

    live_class = LiveClass.objects.filter(external_meeting_id=meeting_id, provider=provider_code).first()
    if not live_class:
        return JsonResponse({'status': 'ignored', 'reason': 'Matching session not found'}, status=200)

    log = list(live_class.history_log or [])
    log.append({'event': f'WEBHOOK:{event_type}', 'at': timezone.now().isoformat(), 'provider': provider_code})
    live_class.history_log = log

    if event_type in ('meeting.ended', 'ended'):
        live_class.status = LiveClass.Status.COMPLETED
        if payload.get('recording_url'):
            live_class.recording_url = str(payload['recording_url'])[:200]
        live_class.save(update_fields=['status', 'recording_url', 'history_log'])
    elif event_type in ('participant.joined', 'joined'):
        email = str(payload.get('participant_email', '')).strip().lower()
        student = CustomUser.objects.filter(email=email, role=CustomUser.Role.STUDENT).first()
        if student and Enrollment.objects.filter(user=student, course=live_class.course, is_active=True).exists():
            LiveClassAttendance.objects.update_or_create(
                live_class=live_class,
                student=student,
                defaults={
                    'status': LiveClassAttendance.AttendanceStatus.PRESENT,
                    'joined_at': timezone.now(),
                    'remarks': f'Verified via {cfg.get_provider_display()} webhook',
                },
            )
        live_class.save(update_fields=['history_log'])
    else:
        live_class.save(update_fields=['history_log'])

    return JsonResponse({'status': 'ok', 'live_class_id': live_class.id})


@trainer_required
def send_class_reminder_view(request, class_id):
    if request.method == 'POST':
        live_class = get_object_or_404(LiveClass, id=class_id)
        if not (InstructorAccessService.has_course_permission(request.user, live_class.course, permission='live_class') or live_class.trainer == request.user):
            messages.error(request, "Unauthorized action.")
            return redirect('live_classes:list')

        window_raw = request.POST.get('reminder_window_minutes', '30').strip()
        window_mins = int(window_raw) if window_raw.isdigit() else 30
        from accounts.email_utils import send_live_class_notification
        enrolled = Enrollment.objects.filter(course=live_class.course, is_active=True).select_related('user')
        sent_count = 0
        skipped_dup = 0
        wa_recipients = []
        for enr in enrolled:
            student_window = window_mins or getattr(enr.user, 'reminder_minutes_before', 30)
            _, created = ClassReminderDispatch.objects.get_or_create(
                live_class=live_class,
                student=enr.user,
                reminder_window_minutes=student_window,
            )
            if not created:
                skipped_dup += 1
                continue
            if send_live_class_notification(enr.user, live_class, action='reminder'):
                sent_count += 1
                if enr.user.effective_whatsapp_number:
                    wa_recipients.append({
                        'email': enr.user.email,
                        'name': enr.user.get_full_name() or enr.user.username,
                        'whatsapp_number': enr.user.effective_whatsapp_number,
                    })
        messages.success(request, f"Sent live class reminders to {sent_count} student(s) (skipped {skipped_dup} duplicate reminder(s)).")
        if sent_count > 0:
            from core.automation import N8nAutomationService
            N8nAutomationService.emit(
                'live_class.reminder',
                f"live_class_reminder:{live_class.id}:{timezone.now().strftime('%Y%m%d%H')}",
                {
                    'live_class_id': live_class.id,
                    'title': live_class.title,
                    'course_title': live_class.course.title,
                    'scheduled_start_time': live_class.scheduled_start_time.isoformat(),
                    'trainer_whatsapp': live_class.trainer.effective_whatsapp_number if live_class.trainer else '',
                    'sent_count': sent_count,
                    'recipients': wa_recipients,
                },
            )
    return redirect('live_classes:list')


@login_required
def live_classes_ics_feed_view(request):
    """Exports authenticated user's authorized live classes & assignment deadlines in RFC 5545 iCalendar (.ics) format."""
    from datetime import timezone as dt_tz
    from assessments.models import Assignment

    now = timezone.now()
    if request.user.is_trainer or request.user.is_administrator:
        courses = InstructorAccessService.accessible_courses_queryset(request.user)
        course_ids = list(courses.values_list('id', flat=True))
    else:
        course_ids = list(Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True))

    classes = LiveClass.objects.filter(
        course_id__in=course_ids,
        scheduled_start_time__gte=now - timezone.timedelta(days=1),
    ).exclude(status=LiveClass.Status.CANCELLED).select_related('course')

    assignments = Assignment.objects.filter(
        course_id__in=course_ids,
        due_date__isnull=False,
        due_date__gte=now - timezone.timedelta(days=1),
    ).select_related('course')

    reminder_mins = getattr(request.user, 'reminder_minutes_before', 30) or 30
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SkillCraft.AI//LMS Schedule//EN",
        "CALSCALE:GREGORIAN",
    ]
    for cls in classes:
        dt_start = cls.scheduled_start_time.astimezone(dt_tz.utc).strftime('%Y%m%dT%H%M%SZ')
        dt_end = (cls.scheduled_start_time + timezone.timedelta(minutes=cls.duration_minutes or 60)).astimezone(dt_tz.utc).strftime('%Y%m%dT%H%M%SZ')
        summary = cls.title.replace(',', '\\,')
        desc = f"{cls.course.title} ({cls.get_provider_display()}) - {cls.meeting_link}".replace(',', '\\,')
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:liveclass-{cls.id}@skillcraft.ai",
            f"DTSTART:{dt_start}",
            f"DTEND:{dt_end}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{desc}",
            f"LOCATION:{cls.meeting_link}",
            "BEGIN:VALARM",
            f"TRIGGER:-PT{reminder_mins}M",
            "ACTION:DISPLAY",
            "DESCRIPTION:Upcoming Live Class Reminder",
            "END:VALARM",
            "END:VEVENT",
        ])
    for assign in assignments:
        due_utc = assign.due_date.astimezone(dt_tz.utc).strftime('%Y%m%dT%H%M%SZ')
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:assignment-{assign.id}@skillcraft.ai",
            f"DTSTART:{due_utc}",
            f"DTEND:{due_utc}",
            f"SUMMARY:Due: {assign.title.replace(',', '\\,')}",
            f"DESCRIPTION:Assignment deadline for {assign.course.title}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")

    resp = HttpResponse("\r\n".join(lines) + "\r\n", content_type='text/calendar; charset=utf-8')
    resp['Content-Disposition'] = 'attachment; filename="skillcraft_schedule.ics"'
    return resp


@trainer_required
def update_live_class_recording_view(request, class_id):
    if request.method == 'POST':
        live_class = get_object_or_404(LiveClass, id=class_id)
        if not (request.user.is_administrator or live_class.trainer == request.user):
            messages.error(request, "Unauthorized action.")
            return redirect('live_classes:list')
        rec_url = request.POST.get('recording_url', '').strip()
        if rec_url:
            live_class.recording_url = rec_url
        live_class.status = LiveClass.Status.COMPLETED
        live_class.save(update_fields=['recording_url', 'status', 'updated_at'])
        messages.success(request, f"Updated recording & marked '{live_class.title}' Completed.")
    return redirect('live_classes:list')


@trainer_required
def mark_attendance_view(request, class_id):
    live_class = get_object_or_404(LiveClass, id=class_id)
    if not (InstructorAccessService.has_course_permission(request.user, live_class.course, permission='live_class') or live_class.trainer == request.user):
        messages.error(request, "You are not authorized to mark attendance for this session.")
        return redirect('live_classes:list')

    enrollments = Enrollment.objects.filter(course=live_class.course, is_active=True).select_related('user').order_by('user__email')
    existing_map = {
        att.student_id: att
        for att in LiveClassAttendance.objects.filter(live_class=live_class)
    }

    if request.method == 'POST':
        valid_statuses = {c[0] for c in LiveClassAttendance.AttendanceStatus.choices}
        for enr in enrollments:
            st_val = request.POST.get(f'status_{enr.user_id}', LiveClassAttendance.AttendanceStatus.ABSENT)
            if st_val not in valid_statuses:
                st_val = LiveClassAttendance.AttendanceStatus.ABSENT
            remarks = request.POST.get(f'remarks_{enr.user_id}', '').strip()[:255]
            LiveClassAttendance.objects.update_or_create(
                live_class=live_class,
                student=enr.user,
                defaults={
                    'status': st_val,
                    'remarks': remarks,
                    'marked_by': request.user,
                },
            )
        if live_class.status == LiveClass.Status.UPCOMING:
            live_class.status = LiveClass.Status.COMPLETED
            live_class.save(update_fields=['status'])
        InstructorAccessService.log_activity(live_class.course, request.user, 'Marked Live Attendance', live_class.title)
        from core.audit import AuditService
        AuditService.log(
            'ATTENDANCE_MARKED',
            actor=request.user,
            request=request,
            target_type='LiveClass',
            target_id=str(live_class.id),
            metadata={'course_id': live_class.course_id, 'students_count': enrollments.count()},
        )
        messages.success(request, f"Attendance saved for '{live_class.title}'.")
        return redirect('live_classes:attendance_report')

    rows = [
        {
            'student': enr.user,
            'attendance': existing_map.get(enr.user_id),
            'current_status': existing_map[enr.user_id].status if enr.user_id in existing_map else LiveClassAttendance.AttendanceStatus.PRESENT,
            'remarks': existing_map[enr.user_id].remarks if enr.user_id in existing_map else '',
        }
        for enr in enrollments
    ]
    return render(request, 'live_classes/mark_attendance.html', {
        'live_class': live_class,
        'rows': rows,
        'statuses': LiveClassAttendance.AttendanceStatus.choices,
    })


@login_required
def attendance_report_view(request):
    course_filter = request.GET.get('course', '').strip()
    is_staff_role = request.user.is_trainer or request.user.is_administrator

    if not is_staff_role:
        summary = _compute_student_attendance_summary(request.user, course_id=course_filter or None)
        enrolled_courses = Course.objects.filter(
            id__in=Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
        )
        return render(request, 'live_classes/attendance_report.html', {
            'is_trainer': False,
            'summary': summary,
            'courses': enrolled_courses,
            'selected_course_id': course_filter,
        })

    courses = Course.objects.all() if request.user.is_administrator else Course.objects.filter(trainer=request.user)
    sessions_qs = LiveClass.objects.filter(course__in=courses).exclude(status=LiveClass.Status.CANCELLED).select_related('course').order_by('-scheduled_start_time')
    if course_filter:
        sessions_qs = sessions_qs.filter(course_id=course_filter)

    session_reports = []
    for cls in sessions_qs[:25]:
        enrolled_count = Enrollment.objects.filter(course=cls.course, is_active=True).count()
        present_count = cls.attendances.filter(status__in=['PRESENT', 'LATE']).count()
        absent_count = cls.attendances.filter(status='ABSENT').count()
        pct = round((present_count / enrolled_count) * 100, 1) if enrolled_count > 0 else 0.0
        session_reports.append({
            'live_class': cls,
            'enrolled_count': enrolled_count,
            'present_count': present_count,
            'absent_count': absent_count,
            'attendance_pct': pct,
        })

    return render(request, 'live_classes/attendance_report.html', {
        'is_trainer': True,
        'session_reports': session_reports,
        'courses': courses,
        'selected_course_id': course_filter,
    })


def book_demo_view(request):
    """
    Public Free Demo Class booking with duplicate/seat/schedule conflict checks
    and automated transactional email confirmation.
    """
    today = timezone.localdate()
    demo_sessions = DemoSession.objects.filter(
        is_active=True, session_date__gte=today
    ).select_related('course', 'trainer').order_by('session_date', 'start_time')
    courses = Course.objects.filter(is_published=True).order_by('title')
    preselect_slug = request.GET.get('course', '').strip()
    preselected_course = courses.filter(slug=preselect_slug).first() if preselect_slug else None
    confirmed_booking = None

    if request.method == 'POST':
        demo_session_id = request.POST.get('demo_session_id', '').strip()
        course_id = request.POST.get('course_id', '').strip()
        pref_date_raw = request.POST.get('preferred_date', '').strip()
        pref_time_raw = request.POST.get('preferred_time', '').strip()
        visitor_name = request.POST.get('visitor_name', '').strip()
        visitor_email = request.POST.get('visitor_email', '').strip().lower()
        visitor_phone = request.POST.get('visitor_phone', '').strip()
        notes = request.POST.get('notes', '').strip()

        demo_session = DemoSession.objects.filter(id=demo_session_id, is_active=True).first() if demo_session_id else None
        if demo_session:
            course = demo_session.course
            preferred_date = demo_session.session_date
            preferred_time = demo_session.start_time
        else:
            course = courses.filter(id=course_id).first() if course_id else None
            try:
                preferred_date = date.fromisoformat(pref_date_raw)
                preferred_time = time.fromisoformat(pref_time_raw)
            except Exception:
                preferred_date = None
                preferred_time = None

        if not course or not visitor_name or not visitor_email or not visitor_phone or not preferred_date or not preferred_time:
            messages.error(request, "Please select a course/session, date & time, and enter your full contact details.")
        elif DemoBooking.objects.filter(
            visitor_email=visitor_email,
            course=course,
            status__in=[DemoBooking.Status.PENDING, DemoBooking.Status.APPROVED],
        ).exists():
            messages.error(request, f"A demo booking for '{course.title}' already exists for {visitor_email}.")
        elif demo_session and demo_session.seats_remaining <= 0:
            messages.error(request, "This demo session has reached maximum seat capacity. Please select another slot.")
        elif (not demo_session) and DemoBooking.objects.filter(
            demo_session__isnull=True,
            preferred_date=preferred_date,
            preferred_time=preferred_time,
            status__in=[DemoBooking.Status.PENDING, DemoBooking.Status.APPROVED],
        ).exists():
            messages.error(request, "That custom demo time slot is already booked. Please choose a different time or open session.")
        else:
            booking = DemoBooking.objects.create(
                demo_session=demo_session,
                course=course,
                preferred_date=preferred_date,
                preferred_time=preferred_time,
                visitor_name=visitor_name,
                visitor_email=visitor_email,
                visitor_phone=visitor_phone,
                notes=notes,
                user=request.user if request.user.is_authenticated else None,
            )

            email_subject = f"Free Demo Booking Received ({booking.booking_code}) | SkillCraft.AI"
            email_text = (
                f"Hi {booking.visitor_name},\n\n"
                f"Your free demo request has been received!\n"
                f"Booking ID: {booking.booking_code}\n"
                f"Course: {booking.course.title}\n"
                f"Date & Time: {booking.preferred_date} at {booking.preferred_time.strftime('%I:%M %p')}\n"
                f"Our trainer team will approve and share final joining details shortly."
            )
            email_html = _render_branded_card(
                "Free Demo Class Booking Confirmed",
                f"Reference Code: {booking.booking_code}",
                f"<p>Hi <strong>{booking.visitor_name}</strong>,</p>"
                f"<p>We received your free demo request for <strong>{booking.course.title}</strong> on "
                f"<strong>{booking.preferred_date} at {booking.preferred_time.strftime('%I:%M %p')}</strong>.</p>"
                f"<p>Our trainer will review your slot and send joining confirmation.</p>",
            )
            res = send_email_detailed(email_subject, email_text, email_html, booking.visitor_email)
            booking.confirmation_email_sent = bool(res.get('sent'))
            booking.save(update_fields=['confirmation_email_sent'])

            for staff in CustomUser.objects.filter(role__in=[CustomUser.Role.ADMIN, CustomUser.Role.TRAINER], is_active=True):
                NotificationService.notify(
                    user=staff,
                    category=Notification.Category.LIVE_CLASS,
                    title=f"New Free Demo Booking ({booking.booking_code})",
                    message=f"{booking.visitor_name} requested a demo for {booking.course.title} on {booking.preferred_date}.",
                    action_url="/live-classes/manage-demos/",
                )

            confirmed_booking = booking
            messages.success(request, f"Free demo booked! Reference Code: {booking.booking_code}")

    return render(request, 'live_classes/book_demo.html', {
        'demo_sessions': demo_sessions,
        'courses': courses,
        'preselected_course': preselected_course,
        'confirmed_booking': confirmed_booking,
    })


@trainer_required
def manage_demos_view(request):
    """Trainer & Admin management for demo class slots and visitor booking approvals."""
    courses = Course.objects.filter(is_published=True) if request.user.is_administrator else Course.objects.filter(trainer=request.user)

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'create_slot':
            course = get_object_or_404(Course, id=request.POST.get('course_id'))
            title = request.POST.get('title', '').strip()
            s_date = date.fromisoformat(request.POST.get('session_date'))
            s_time = time.fromisoformat(request.POST.get('start_time'))
            duration = int(request.POST.get('duration_minutes', '45') or '45')
            max_seats = int(request.POST.get('max_seats', '30') or '30')
            meeting_link = request.POST.get('meeting_link', '').strip()
            DemoSession.objects.create(
                course=course,
                trainer=request.user,
                title=title or f"Live Demo: {course.title}",
                session_date=s_date,
                start_time=s_time,
                duration_minutes=duration,
                max_seats=max_seats,
                meeting_link=meeting_link,
            )
            messages.success(request, f"Created open demo session for {course.title} on {s_date}.")

        elif action == 'delete_slot':
            slot = get_object_or_404(DemoSession, id=request.POST.get('slot_id'))
            if not (request.user.is_administrator or slot.trainer == request.user):
                messages.error(request, "You are not authorized to delete this demo session.")
            elif slot.bookings.exists():
                messages.error(request, "Cannot delete demo slot with existing visitor bookings.")
            else:
                slot.delete()
                messages.success(request, "Open demo session deleted.")

        elif action == 'update_booking':
            booking = get_object_or_404(DemoBooking, id=request.POST.get('booking_id'))
            new_status = request.POST.get('status', booking.status)
            trainer_notes = request.POST.get('trainer_notes', '').strip()
            if new_status in {c[0] for c in DemoBooking.Status.choices}:
                booking.status = new_status
            booking.trainer_notes = trainer_notes
            booking.save()
            if new_status == DemoBooking.Status.APPROVED:
                link_info = booking.demo_session.meeting_link if booking.demo_session and booking.demo_session.meeting_link else "Will be emailed prior to session."
                send_email_detailed(
                    subject=f"Demo Approved ({booking.booking_code}) | SkillCraft.AI",
                    text_content=f"Hi {booking.visitor_name}, your demo for {booking.course.title} on {booking.preferred_date} is APPROVED. Link/Details: {link_info}. {trainer_notes}",
                    html_content=_render_branded_card(
                        "Free Demo Class Approved",
                        booking.course.title,
                        f"<p>Hi {booking.visitor_name}, your demo booking <strong>{booking.booking_code}</strong> is approved for <strong>{booking.preferred_date}</strong>.</p><p>Meeting Info: {link_info}</p>",
                    ),
                    to_email=booking.visitor_email,
                )
            messages.success(request, f"Updated booking {booking.booking_code} to {booking.get_status_display()}.")
        return redirect('live_classes:manage_demos')

    demo_sessions = DemoSession.objects.select_related('course', 'trainer').all()[:20]
    bookings = DemoBooking.objects.select_related('course', 'demo_session').all()[:40]
    return render(request, 'live_classes/manage_demos.html', {
        'courses': courses,
        'demo_sessions': demo_sessions,
        'bookings': bookings,
        'booking_statuses': DemoBooking.Status.choices,
    })
