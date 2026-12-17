import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone


class LiveClass(models.Model):
    class Status(models.TextChoices):
        UPCOMING = 'UPCOMING', 'Upcoming'
        LIVE = 'LIVE', 'Live Now'
        RESCHEDULED = 'RESCHEDULED', 'Rescheduled'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    class Provider(models.TextChoices):
        GOOGLE_MEET = 'GOOGLE_MEET', 'Google Meet'
        ZOOM = 'ZOOM', 'Zoom'
        MICROSOFT_TEAMS = 'MICROSOFT_TEAMS', 'Microsoft Teams'
        CUSTOM = 'CUSTOM', 'Custom Meeting URL'

    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='live_classes')
    module = models.ForeignKey('courses.Module', on_delete=models.SET_NULL, null=True, blank=True, related_name='live_classes')
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='scheduled_classes')
    provider = models.CharField(max_length=25, choices=Provider.choices, default=Provider.GOOGLE_MEET)
    external_meeting_id = models.CharField(max_length=120, blank=True, default='')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    scheduled_start_time = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField(default=60)
    meeting_link = models.URLField(help_text="Google Meet, Zoom, or Teams URL")
    recording_url = models.URLField(blank=True, help_text="Link to class recording if published")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UPCOMING)
    reschedule_count = models.PositiveIntegerField(default=0)
    history_log = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['scheduled_start_time']

    def __str__(self):
        return f"{self.course.title}: {self.title} ({self.scheduled_start_time.strftime('%b %d, %Y %I:%M %p')})"

    @property
    def is_joinable(self):
        now = timezone.now()
        # Joinable from 15 minutes before start until duration after start
        start_buffer = self.scheduled_start_time - timezone.timedelta(minutes=15)
        end_time = self.scheduled_start_time + timezone.timedelta(minutes=self.duration_minutes)
        return start_buffer <= now <= end_time and self.status in [self.Status.UPCOMING, self.Status.LIVE]


class LiveClassAttendance(models.Model):
    class AttendanceStatus(models.TextChoices):
        PRESENT = 'PRESENT', 'Present'
        LATE = 'LATE', 'Late'
        ABSENT = 'ABSENT', 'Absent'
        EXCUSED = 'EXCUSED', 'Excused'

    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='attendances')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='class_attendances')
    status = models.CharField(max_length=20, choices=AttendanceStatus.choices, default=AttendanceStatus.PRESENT)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='marked_attendances'
    )
    joined_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('live_class', 'student')
        ordering = ['-live_class__scheduled_start_time', 'student__email']

    def __str__(self):
        return f"{self.student.email} - {self.live_class.title}: {self.status}"


class DemoSession(models.Model):
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='demo_sessions')
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hosted_demo_sessions')
    title = models.CharField(max_length=200)
    session_date = models.DateField()
    start_time = models.TimeField()
    duration_minutes = models.PositiveIntegerField(default=45)
    meeting_link = models.URLField(blank=True)
    max_seats = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['session_date', 'start_time']

    @property
    def booked_seats(self):
        return self.bookings.filter(status__in=[DemoBooking.Status.PENDING, DemoBooking.Status.APPROVED]).count()

    @property
    def seats_remaining(self):
        return max(0, self.max_seats - self.booked_seats)

    def __str__(self):
        return f"Demo: {self.course.title} ({self.session_date} {self.start_time.strftime('%H:%M')})"


class DemoBooking(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    booking_code = models.CharField(max_length=24, unique=True, editable=False)
    demo_session = models.ForeignKey(
        DemoSession, on_delete=models.SET_NULL, null=True, blank=True, related_name='bookings'
    )
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='demo_bookings')
    preferred_date = models.DateField()
    preferred_time = models.TimeField()
    visitor_name = models.CharField(max_length=150)
    visitor_email = models.EmailField()
    visitor_phone = models.CharField(max_length=20)
    notes = models.TextField(blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='demo_bookings'
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    trainer_notes = models.TextField(blank=True)
    confirmation_email_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.booking_code:
            self.booking_code = f"DEMO-{uuid.uuid4().hex[:6].upper()}"
        self.visitor_email = (self.visitor_email or '').strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.booking_code}: {self.visitor_name} - {self.course.title} ({self.status})"


class LiveClassProviderConfig(models.Model):
    """Configurable Zoom / Google Meet / Microsoft Teams integration metadata (tokens/secrets stored in env)."""
    provider = models.CharField(max_length=25, choices=LiveClass.Provider.choices, unique=True)
    is_enabled = models.BooleanField(default=False)
    client_id = models.CharField(max_length=200, blank=True, default='')
    account_id = models.CharField(max_length=200, blank=True, default='')
    webhook_secret_env_key = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="Environment variable name holding webhook secret (e.g. ZOOM_WEBHOOK_SECRET)",
    )
    default_meeting_prefix = models.URLField(blank=True, default='')
    notes = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='updated_provider_configs'
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.get_provider_display()} ({'Enabled' if self.is_enabled else 'Disabled'})"


class ClassReminderDispatch(models.Model):
    """Deduplication log ensuring reminders are not re-dispatched for the same reminder interval."""
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='reminder_dispatches')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='received_class_reminders')
    reminder_window_minutes = models.PositiveIntegerField(default=30)
    dispatched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('live_class', 'student', 'reminder_window_minutes')
        ordering = ['-dispatched_at']
