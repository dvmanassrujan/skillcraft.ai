from django.db import models
from django.conf import settings


class Enrollment(models.Model):
    class EnrollmentType(models.TextChoices):
        PAID_INDIVIDUAL = 'PAID_INDIVIDUAL', 'Individual Course Purchase'
        PAID_COMBO = 'PAID_COMBO', 'Combo Package Purchase'
        COMPLIMENTARY_ADMIN = 'COMPLIMENTARY_ADMIN', 'Complimentary Admin Access'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enrollments')
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='enrollments')
    enrollment_type = models.CharField(
        max_length=30,
        choices=EnrollmentType.choices,
        default=EnrollmentType.PAID_INDIVIDUAL
    )
    order = models.ForeignKey('payments.Order', on_delete=models.SET_NULL, null=True, blank=True, related_name='enrollments')
    is_active = models.BooleanField(default=True)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True, help_text="Null represents lifetime access")

    class Meta:
        unique_together = ('user', 'course')
        ordering = ['-enrolled_at']
        indexes = [
            models.Index(fields=['user', 'course']),
            models.Index(fields=['is_active']),
        ]

    def __str__(self):
        return f"{self.user.email} -> {self.course.title} ({self.get_enrollment_type_display()})"


class PrerequisiteOverride(models.Model):
    """Admin/trainer override granting course enrollment despite unmet prerequisites."""
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='prerequisite_overrides')
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='prerequisite_overrides')
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_prerequisite_overrides'
    )
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'course')
        ordering = ['-created_at']

    def __str__(self):
        return f"Prereq Override: {self.student.email} -> {self.course.title}"


class WaitlistEntry(models.Model):
    """FIFO waiting list for capacity-capped courses with timed seat offers."""
    class Status(models.TextChoices):
        WAITING = 'WAITING', 'Waiting'
        OFFERED = 'OFFERED', 'Seat Offered'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        DECLINED = 'DECLINED', 'Declined'
        EXPIRED = 'EXPIRED', 'Offer Expired'
        CANCELLED = 'CANCELLED', 'Cancelled'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='waitlist_entries')
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='waitlist_entries')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.WAITING, db_index=True)
    offered_at = models.DateTimeField(null=True, blank=True)
    offer_expires_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [
            models.Index(fields=['course', 'status', 'created_at']),
            models.Index(fields=['user', 'status']),
        ]

    @property
    def queue_position(self):
        if self.status != self.Status.WAITING:
            return None
        return WaitlistEntry.objects.filter(
            course=self.course,
            status=self.Status.WAITING,
            created_at__lte=self.created_at,
        ).exclude(created_at=self.created_at, id__gt=self.id).count()

    def __str__(self):
        return f"Waitlist {self.user.email} -> {self.course.title} ({self.status})"


class EnrollmentAuditLog(models.Model):
    """Audit trail for enrollments, capacity waitlist promotions, and prerequisite overrides."""
    class Action(models.TextChoices):
        ENROLLED = 'ENROLLED', 'Enrolled'
        WAITLIST_JOINED = 'WAITLIST_JOINED', 'Joined Waitlist'
        SEAT_OFFERED = 'SEAT_OFFERED', 'Seat Offered'
        SEAT_ACCEPTED = 'SEAT_ACCEPTED', 'Seat Offer Accepted'
        SEAT_DECLINED = 'SEAT_DECLINED', 'Seat Offer Declined'
        OFFER_EXPIRED = 'OFFER_EXPIRED', 'Seat Offer Expired'
        ADMIN_ALLOCATED = 'ADMIN_ALLOCATED', 'Admin Seat Allocation'
        PREREQ_OVERRIDE = 'PREREQ_OVERRIDE', 'Prerequisite Override'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enrollment_audit_logs')
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='enrollment_audit_logs')
    action = models.CharField(max_length=30, choices=Action.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='performed_enrollment_audits'
    )
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action}: {self.user.email} -> {self.course.title}"
