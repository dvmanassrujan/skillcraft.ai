from datetime import timedelta
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from core.notifications import NotificationService
from core.models import Notification
from progress.models import CourseProgress
from courses.models import Course
from assessments.models import Quiz, QuizAttempt
from .models import Enrollment, PrerequisiteOverride, WaitlistEntry, EnrollmentAuditLog


class PrerequisiteDiagnosticService:
    """Evaluates course prerequisites, diagnostic test results, preparatory course links, and admin overrides."""

    @classmethod
    def evaluate_user_for_course(cls, user, course) -> dict:
        prereq_courses = list(course.prerequisite_courses.select_related('category').all())
        diagnostic_quiz = Quiz.objects.filter(course=course, is_diagnostic=True).order_by('id').first()
        has_override = False
        completed_ids = set()
        diagnostic_latest = None
        diagnostic_passed = False

        if user and user.is_authenticated:
            has_override = PrerequisiteOverride.objects.filter(student=user, course=course).exists()
            if prereq_courses:
                completed_ids = set(
                    CourseProgress.objects.filter(
                        user=user,
                        course_id__in=[c.id for c in prereq_courses],
                        is_completed=True,
                    ).values_list('course_id', flat=True)
                )
            if diagnostic_quiz:
                diagnostic_latest = (
                    QuizAttempt.objects.filter(student=user, quiz=diagnostic_quiz)
                    .order_by('-attempted_at')
                    .first()
                )
                diagnostic_passed = QuizAttempt.objects.filter(
                    student=user,
                    quiz=diagnostic_quiz,
                    passed=True,
                ).exists()

        missing_courses = [c for c in prereq_courses if c.id not in completed_ids]

        weak_topics = []
        recommended_courses = list(missing_courses)
        if diagnostic_latest and not diagnostic_latest.passed and isinstance(diagnostic_latest.answers_summary, dict):
            seen_course_ids = {c.id for c in recommended_courses}
            questions = diagnostic_quiz.questions.select_related('recommended_course').all()
            for q in questions:
                ans = diagnostic_latest.answers_summary.get(str(q.id), {})
                if not ans.get('is_correct'):
                    if q.topic_tag and q.topic_tag not in weak_topics:
                        weak_topics.append(q.topic_tag)
                    if q.recommended_course and q.recommended_course.id not in seen_course_ids:
                        recommended_courses.append(q.recommended_course)
                        seen_course_ids.add(q.recommended_course.id)

        # Unmet if course prerequisites exist without override or passed diagnostic
        prereqs_met = True
        if missing_courses and not has_override and not diagnostic_passed:
            prereqs_met = False

        return {
            'met': prereqs_met,
            'has_override': has_override,
            'prereq_courses': prereq_courses,
            'missing_courses': missing_courses,
            'diagnostic_quiz': diagnostic_quiz,
            'diagnostic_latest': diagnostic_latest,
            'diagnostic_passed': diagnostic_passed,
            'weak_topics': weak_topics,
            'recommended_courses': recommended_courses,
            'required_skill_level': course.get_required_skill_level_display() if course.required_skill_level else '',
            'prerequisite_skills': course.prerequisite_skills or [],
        }

    @classmethod
    def grant_override(cls, admin_user, student, course, reason: str = ''):
        override, _ = PrerequisiteOverride.objects.update_or_create(
            student=student,
            course=course,
            defaults={'approved_by': admin_user, 'reason': reason.strip()},
        )
        EnrollmentAuditLog.objects.create(
            user=student,
            course=course,
            action=EnrollmentAuditLog.Action.PREREQ_OVERRIDE,
            actor=admin_user,
            details=reason.strip() or 'Prerequisite override granted by administrator.',
        )
        NotificationService.notify(
            user=student,
            category=Notification.Category.COURSE,
            title=f"Prerequisite Override Approved: {course.title}",
            message=f"You have been approved to enroll directly in {course.title}.",
            action_url=reverse('courses:detail', kwargs={'slug': course.slug}),
            created_by=admin_user,
        )
        return override


class CapacityWaitlistService:
    """Thread/transaction-safe capacity checks, waitlist queuing, timed seat offers, and FIFO promotion."""

    @classmethod
    @transaction.atomic
    def expire_stale_offers_and_promote(cls, course: Course):
        """Expire overdue seat offers under row lock and promote next eligible waiters."""
        locked_course = Course.objects.select_for_update().get(pk=course.pk)
        now = timezone.now()
        stale_offers = list(
            WaitlistEntry.objects.select_for_update()
            .filter(course=locked_course, status=WaitlistEntry.Status.OFFERED, offer_expires_at__lte=now)
            .select_related('user')
        )
        for entry in stale_offers:
            entry.status = WaitlistEntry.Status.EXPIRED
            entry.responded_at = now
            entry.save(update_fields=['status', 'responded_at'])
            EnrollmentAuditLog.objects.create(
                user=entry.user,
                course=locked_course,
                action=EnrollmentAuditLog.Action.OFFER_EXPIRED,
                details='Waitlist seat offer expired past acceptance deadline.',
            )
            NotificationService.notify(
                user=entry.user,
                category=Notification.Category.COURSE,
                title=f"Seat Offer Expired: {locked_course.title}",
                message=f"Your reserved seat offer for {locked_course.title} expired. Rejoin the waitlist anytime.",
                action_url=reverse('courses:detail', kwargs={'slug': locked_course.slug}),
            )

        cls._offer_open_seats_locked(locked_course)
        return locked_course

    @classmethod
    def _seats_snapshot_locked(cls, course: Course) -> dict:
        now = timezone.now()
        active_enrollments = Enrollment.objects.filter(course=course, is_active=True).count()
        active_offers = WaitlistEntry.objects.filter(
            course=course,
            status=WaitlistEntry.Status.OFFERED,
            offer_expires_at__gt=now,
        ).count()
        waiting_count = WaitlistEntry.objects.filter(course=course, status=WaitlistEntry.Status.WAITING).count()
        max_cap = course.max_capacity
        seats_taken = active_enrollments + active_offers
        if max_cap is None:
            seats_remaining = None
            is_full = False
        else:
            seats_remaining = max(0, max_cap - seats_taken)
            is_full = seats_remaining <= 0
        return {
            'max_capacity': max_cap,
            'active_enrollments': active_enrollments,
            'active_offers': active_offers,
            'seats_taken': seats_taken,
            'seats_remaining': seats_remaining,
            'is_full': is_full,
            'waiting_count': waiting_count,
        }

    @classmethod
    def get_seat_status(cls, course: Course) -> dict:
        locked_course = cls.expire_stale_offers_and_promote(course)
        return cls._seats_snapshot_locked(locked_course)

    @classmethod
    def _offer_open_seats_locked(cls, locked_course: Course):
        if locked_course.max_capacity is None:
            return 0
        offered_count = 0
        while True:
            snap = cls._seats_snapshot_locked(locked_course)
            if snap['seats_remaining'] <= 0:
                break
            next_waiter = (
                WaitlistEntry.objects.select_for_update()
                .filter(course=locked_course, status=WaitlistEntry.Status.WAITING)
                .select_related('user')
                .order_by('created_at', 'id')
                .first()
            )
            if not next_waiter:
                break
            now = timezone.now()
            hours = locked_course.waitlist_acceptance_hours or 24
            next_waiter.status = WaitlistEntry.Status.OFFERED
            next_waiter.offered_at = now
            next_waiter.offer_expires_at = now + timedelta(hours=hours)
            next_waiter.save(update_fields=['status', 'offered_at', 'offer_expires_at'])
            offered_count += 1

            EnrollmentAuditLog.objects.create(
                user=next_waiter.user,
                course=locked_course,
                action=EnrollmentAuditLog.Action.SEAT_OFFERED,
                details=f"Seat offered for {hours}h until {next_waiter.offer_expires_at.isoformat()}.",
            )
            NotificationService.notify(
                user=next_waiter.user,
                category=Notification.Category.COURSE,
                title=f"Seat Available in {locked_course.title}!",
                message=f"A seat opened in {locked_course.title}. Please respond within {hours} hours before {timezone.localtime(next_waiter.offer_expires_at).strftime('%b %d, %I:%M %p')}.",
                action_url=reverse('enrollments:my_courses'),
                send_email=True,
            )
        return offered_count

    @classmethod
    @transaction.atomic
    def user_has_seat_for_checkout_locked(cls, user, course: Course) -> tuple[bool, str]:
        """Must be called on active enrollment/checkout paths; reserves via offered waitlist or open capacity."""
        locked_course = cls.expire_stale_offers_and_promote(course)
        if Enrollment.objects.filter(user=user, course=locked_course, is_active=True).exists():
            return True, 'Already enrolled'

        now = timezone.now()
        has_valid_offer = WaitlistEntry.objects.filter(
            user=user,
            course=locked_course,
            status__in=[WaitlistEntry.Status.OFFERED, WaitlistEntry.Status.ACCEPTED],
        ).exclude(status=WaitlistEntry.Status.OFFERED, offer_expires_at__lte=now).exists()
        if has_valid_offer:
            return True, 'Reserved waitlist offer'

        snap = cls._seats_snapshot_locked(locked_course)
        if not snap['is_full']:
            return True, 'Seat available'
        return False, 'Course capacity is full. Join the waitlist to reserve the next available seat.'

    @classmethod
    @transaction.atomic
    def join_waitlist(cls, user, course: Course) -> tuple[WaitlistEntry | None, str]:
        locked_course = cls.expire_stale_offers_and_promote(course)
        if Enrollment.objects.filter(user=user, course=locked_course, is_active=True).exists():
            return None, "You are already enrolled in this course."

        now = timezone.now()
        existing = WaitlistEntry.objects.filter(
            user=user,
            course=locked_course,
            status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
        ).first()
        if existing:
            if existing.status == WaitlistEntry.Status.OFFERED and existing.offer_expires_at and existing.offer_expires_at > now:
                return existing, "You already have an active seat offer for this course."
            if existing.status == WaitlistEntry.Status.WAITING:
                return existing, f"You are already on the waitlist at position #{existing.queue_position}."

        entry = WaitlistEntry.objects.create(
            user=user,
            course=locked_course,
            status=WaitlistEntry.Status.WAITING,
        )
        EnrollmentAuditLog.objects.create(
            user=user,
            course=locked_course,
            action=EnrollmentAuditLog.Action.WAITLIST_JOINED,
            actor=user,
            details=f"Joined waitlist at position #{entry.queue_position}.",
        )
        NotificationService.notify(
            user=user,
            category=Notification.Category.COURSE,
            title=f"Waitlisted: {locked_course.title}",
            message=f"You are #{entry.queue_position} on the waitlist for {locked_course.title}.",
            action_url=reverse('enrollments:my_courses'),
        )
        return entry, f"Joined waitlist at position #{entry.queue_position}."

    @classmethod
    @transaction.atomic
    def accept_offer(cls, user, entry: WaitlistEntry, grant_free_enrollment: bool = False) -> tuple[bool, str]:
        locked_course = cls.expire_stale_offers_and_promote(entry.course)
        locked_entry = WaitlistEntry.objects.select_for_update().get(pk=entry.pk, user=user)
        now = timezone.now()
        if locked_entry.status != WaitlistEntry.Status.OFFERED or not locked_entry.offer_expires_at or locked_entry.offer_expires_at <= now:
            return False, "This seat offer is no longer active or has expired."

        locked_entry.status = WaitlistEntry.Status.ACCEPTED
        locked_entry.responded_at = now
        locked_entry.save(update_fields=['status', 'responded_at'])
        EnrollmentAuditLog.objects.create(
            user=user,
            course=locked_course,
            action=EnrollmentAuditLog.Action.SEAT_ACCEPTED,
            actor=user,
            details='Student accepted offered waitlist seat.',
        )
        if grant_free_enrollment or locked_course.price == 0:
            Enrollment.objects.get_or_create(
                user=user,
                course=locked_course,
                defaults={
                    'enrollment_type': Enrollment.EnrollmentType.COMPLIMENTARY_ADMIN,
                    'is_active': True,
                },
            )
            cp, _ = CourseProgress.objects.get_or_create(user=user, course=locked_course)
            cp.recalculate()
            return True, "Seat confirmed and enrollment activated!"
        return True, "Seat reserved! Please complete checkout to activate your course access."

    @classmethod
    @transaction.atomic
    def decline_offer(cls, user, entry: WaitlistEntry) -> tuple[bool, str]:
        locked_course = Course.objects.select_for_update().get(pk=entry.course_id)
        locked_entry = WaitlistEntry.objects.select_for_update().get(pk=entry.pk, user=user)
        if locked_entry.status not in [WaitlistEntry.Status.OFFERED, WaitlistEntry.Status.WAITING]:
            return False, "Waitlist entry cannot be declined in its current state."

        now = timezone.now()
        was_offered = locked_entry.status == WaitlistEntry.Status.OFFERED
        locked_entry.status = WaitlistEntry.Status.DECLINED if was_offered else WaitlistEntry.Status.CANCELLED
        locked_entry.responded_at = now
        locked_entry.save(update_fields=['status', 'responded_at'])
        EnrollmentAuditLog.objects.create(
            user=user,
            course=locked_course,
            action=EnrollmentAuditLog.Action.SEAT_DECLINED,
            actor=user,
            details='Student declined waitlist seat offer.' if was_offered else 'Student left waitlist.',
        )
        cls._offer_open_seats_locked(locked_course)
        return True, "Seat declined; next eligible student has been notified."

    @classmethod
    @transaction.atomic
    def admin_allocate_seat(cls, admin_user, student, course: Course, bypass_capacity: bool = False) -> tuple[bool, str]:
        locked_course = cls.expire_stale_offers_and_promote(course)
        if Enrollment.objects.filter(user=student, course=locked_course, is_active=True).exists():
            return False, f"{student.email} is already enrolled in '{locked_course.title}'."

        snap = cls._seats_snapshot_locked(locked_course)
        has_offer = WaitlistEntry.objects.filter(
            user=student, course=locked_course, status__in=[WaitlistEntry.Status.OFFERED, WaitlistEntry.Status.ACCEPTED]
        ).exists()
        if not bypass_capacity and snap['is_full'] and not has_offer:
            return False, f"Course '{locked_course.title}' is at full capacity ({snap['max_capacity']} seats)."

        Enrollment.objects.create(
            user=student,
            course=locked_course,
            enrollment_type=Enrollment.EnrollmentType.COMPLIMENTARY_ADMIN,
            is_active=True,
        )
        cp, _ = CourseProgress.objects.get_or_create(user=student, course=locked_course)
        cp.recalculate()

        WaitlistEntry.objects.filter(
            user=student,
            course=locked_course,
            status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
        ).update(status=WaitlistEntry.Status.ACCEPTED, responded_at=timezone.now())

        EnrollmentAuditLog.objects.create(
            user=student,
            course=locked_course,
            action=EnrollmentAuditLog.Action.ADMIN_ALLOCATED,
            actor=admin_user,
            details=f"Manual seat allocation (bypass_capacity={bypass_capacity}).",
        )
        NotificationService.notify(
            user=student,
            category=Notification.Category.COURSE,
            title=f"Seat Allocated: {locked_course.title}",
            message=f"Administrator granted you an active seat in {locked_course.title}.",
            action_url=reverse('courses:detail', kwargs={'slug': locked_course.slug}),
            created_by=admin_user,
        )
        return True, f"Seat allocated to {student.email} for '{locked_course.title}'."
