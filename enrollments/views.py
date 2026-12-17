from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Enrollment, WaitlistEntry, PrerequisiteOverride, EnrollmentAuditLog
from .services import CapacityWaitlistService, PrerequisiteDiagnosticService
from courses.models import Course
from courses.services import DripContentService
from accounts.permissions import student_required, admin_required
from accounts.models import CustomUser


@student_required
def my_courses_view(request):
    enrollments = Enrollment.objects.filter(
        user=request.user,
        is_active=True
    ).select_related('course', 'course__category', 'course__trainer')

    # Check active/offered waitlist seats cleanly (auto-expire stale holds first)
    waitlist_entries = list(
        WaitlistEntry.objects.filter(
            user=request.user,
            status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
        ).select_related('course')
    )
    for w in waitlist_entries:
        if w.status == WaitlistEntry.Status.OFFERED:
            CapacityWaitlistService.expire_stale_offers_and_promote(w.course)
    waitlist_entries = list(
        WaitlistEntry.objects.filter(
            user=request.user,
            status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
        ).select_related('course')
    )
    upcoming_unlocks = DripContentService.get_upcoming_unlocks(request.user, limit=6)

    return render(request, 'enrollments/my_courses.html', {
        'enrollments': enrollments,
        'waitlist_entries': waitlist_entries,
        'upcoming_unlocks': upcoming_unlocks,
    })


@student_required
def join_waitlist_view(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    if request.method == 'POST':
        entry, msg = CapacityWaitlistService.join_waitlist(request.user, course)
        if entry:
            messages.success(request, msg)
        else:
            messages.info(request, msg)
    return redirect('courses:detail', slug=course.slug)


@student_required
def accept_waitlist_offer_view(request, entry_id):
    entry = get_object_or_404(WaitlistEntry.objects.select_related('course'), id=entry_id, user=request.user)
    if request.method == 'POST':
        grant_free = (entry.course.price == 0)
        ok, msg = CapacityWaitlistService.accept_offer(request.user, entry, grant_free_enrollment=grant_free)
        if ok:
            messages.success(request, msg)
            if not grant_free:
                return redirect('payments:checkout_course', slug=entry.course.slug)
        else:
            messages.error(request, msg)
    return redirect('enrollments:my_courses')


@student_required
def decline_waitlist_offer_view(request, entry_id):
    entry = get_object_or_404(WaitlistEntry.objects.select_related('course'), id=entry_id, user=request.user)
    if request.method == 'POST':
        ok, msg = CapacityWaitlistService.decline_offer(request.user, entry)
        messages.info(request, msg)
    return redirect('enrollments:my_courses')


@admin_required
def complimentary_enrollment_view(request):
    if request.method == 'POST':
        student_email = request.POST.get('student_email', '').strip()
        course_id = request.POST.get('course_id')
        bypass_capacity = bool(request.POST.get('bypass_capacity'))

        try:
            student = CustomUser.objects.get(email=student_email, role=CustomUser.Role.STUDENT)
            course = Course.objects.get(id=course_id)
            ok, msg = CapacityWaitlistService.admin_allocate_seat(
                request.user, student, course, bypass_capacity=bypass_capacity
            )
            if ok:
                messages.success(request, msg)
            else:
                messages.warning(request, msg)
        except CustomUser.DoesNotExist:
            messages.error(request, f"No student found with email: {student_email}")
        except Course.DoesNotExist:
            messages.error(request, "Selected course does not exist.")

        return redirect('accounts:admin_dashboard')

    students = CustomUser.objects.filter(role=CustomUser.Role.STUDENT)
    courses = Course.objects.filter(is_published=True)
    return render(request, 'enrollments/complimentary_enrollment.html', {'students': students, 'courses': courses})


@admin_required
def manage_waitlists_view(request):
    """Admin Capacity, Waitlist Queue, Seat Allocation & Prerequisite Override Control Panel."""
    if request.method == 'POST':
        action = request.POST.get('action', '')
        course_id = request.POST.get('course_id')
        course = get_object_or_404(Course, id=course_id)

        if action == 'refresh_promotions':
            CapacityWaitlistService.expire_stale_offers_and_promote(course)
            messages.success(request, f"Refreshed expired offers and checked waitlist promotions for '{course.title}'.")
        elif action == 'allocate_seat':
            student_email = request.POST.get('student_email', '').strip()
            bypass = bool(request.POST.get('bypass_capacity'))
            student = CustomUser.objects.filter(email=student_email).first()
            if not student:
                messages.error(request, f"No user found with email '{student_email}'.")
            else:
                ok, msg = CapacityWaitlistService.admin_allocate_seat(request.user, student, course, bypass_capacity=bypass)
                (messages.success if ok else messages.warning)(request, msg)
        elif action == 'grant_prereq_override':
            student_email = request.POST.get('student_email', '').strip()
            reason = request.POST.get('reason', '').strip()
            student = CustomUser.objects.filter(email=student_email).first()
            if not student:
                messages.error(request, f"No user found with email '{student_email}'.")
            else:
                PrerequisiteDiagnosticService.grant_override(request.user, student, course, reason=reason)
                messages.success(request, f"Granted prerequisite override for {student.email} on '{course.title}'.")
        return redirect('enrollments:manage_waitlists')

    capped_courses = Course.objects.filter(is_published=True).order_by('title')
    course_capacities = []
    for c in capped_courses:
        snap = CapacityWaitlistService.get_seat_status(c)
        course_capacities.append({'course': c, 'snap': snap})

    waitlist_entries = WaitlistEntry.objects.select_related('user', 'course').order_by('-created_at')[:50]
    overrides = PrerequisiteOverride.objects.select_related('student', 'course', 'approved_by')[:30]
    audit_logs = EnrollmentAuditLog.objects.select_related('user', 'course', 'actor')[:40]
    students = CustomUser.objects.filter(role=CustomUser.Role.STUDENT).order_by('email')

    return render(request, 'enrollments/manage_waitlists.html', {
        'course_capacities': course_capacities,
        'waitlist_entries': waitlist_entries,
        'overrides': overrides,
        'audit_logs': audit_logs,
        'students': students,
        'courses': capped_courses,
    })
