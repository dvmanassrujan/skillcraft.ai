from django.db import models
from django.conf import settings


class VideoEngagementMetric(models.Model):
    video = models.ForeignKey('videos.VideoAsset', on_delete=models.CASCADE, related_name='engagement_metrics')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    play_count = models.PositiveIntegerField(default=1)
    seconds_watched = models.PositiveIntegerField(default=0)
    completion_count = models.PositiveIntegerField(default=0)
    last_engaged_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('video', 'user')

    def __str__(self):
        return f"{self.user.email} - {self.video.title} ({self.seconds_watched}s)"


class DailyPlatformMetric(models.Model):
    date = models.DateField(unique=True)
    active_students_count = models.PositiveIntegerField(default=0)
    video_views_count = models.PositiveIntegerField(default=0)
    quiz_attempts_count = models.PositiveIntegerField(default=0)
    enrollments_count = models.PositiveIntegerField(default=0)
    revenue_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.0)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"Metrics for {self.date}"


class ApplicationErrorLog(models.Model):
    """Sanitized, secret-redacted log of application exceptions, slow requests, and integration/webhook failures."""
    class Level(models.TextChoices):
        ERROR = 'ERROR', 'Application Exception'
        WARNING = 'WARNING', 'Warning'
        SLOW_REQUEST = 'SLOW_REQUEST', 'Slow Request'
        INTEGRATION_FAILURE = 'INTEGRATION_FAILURE', 'Integration Failure'
        WEBHOOK_FAILURE = 'WEBHOOK_FAILURE', 'Webhook Failure'

    level = models.CharField(max_length=25, choices=Level.choices, default=Level.ERROR, db_index=True)
    source = models.CharField(max_length=120, db_index=True)
    path = models.CharField(max_length=300, blank=True, default='')
    message = models.TextField()
    details = models.TextField(blank=True, default='')
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    occurrence_count = models.PositiveIntegerField(default=1)
    is_resolved = models.BooleanField(default=False, db_index=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_system_errors'
    )
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['is_resolved', '-last_seen_at']
        indexes = [
            models.Index(fields=['level', 'is_resolved', 'last_seen_at']),
        ]

    def __str__(self):
        return f"[{self.level}] {self.source}: {self.message[:60]}"


class ObservabilityAlertConfig(models.Model):
    slow_request_threshold_ms = models.PositiveIntegerField(default=1500)
    error_burst_threshold = models.PositiveIntegerField(default=5)
    alert_email = models.EmailField(blank=True, default='')
    enable_exception_capture = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_active(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f"Observability Config (Slow > {self.slow_request_threshold_ms}ms)"


class LandingConversionEvent(models.Model):
    class EventType(models.TextChoices):
        PAGE_VIEW = 'PAGE_VIEW', 'Page View'
        CTA_CLICK = 'CTA_CLICK', 'CTA Click'
        ENQUIRY = 'ENQUIRY', 'Enquiry Submitted'
        REGISTRATION = 'REGISTRATION', 'Student Registration'

    page_path = models.CharField(max_length=255, db_index=True)
    event_type = models.CharField(max_length=24, choices=EventType.choices, default=EventType.PAGE_VIEW, db_index=True)
    cta_label = models.CharField(max_length=120, blank=True, default='')
    utm_source = models.CharField(max_length=120, blank=True, default='', db_index=True)
    referrer_host = models.CharField(max_length=160, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'created_at'], name='analytics_l_event_t_804ef2_idx'),
        ]

    def __str__(self):
        return f"{self.event_type} on {self.page_path}"
