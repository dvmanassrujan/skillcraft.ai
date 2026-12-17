from django.contrib import admin
from .models import (
    VideoEngagementMetric, DailyPlatformMetric, ApplicationErrorLog, ObservabilityAlertConfig,
    LandingConversionEvent,
)


@admin.register(VideoEngagementMetric)
class VideoEngagementMetricAdmin(admin.ModelAdmin):
    list_display = ('video', 'user', 'play_count', 'seconds_watched', 'completion_count', 'last_engaged_at')


@admin.register(DailyPlatformMetric)
class DailyPlatformMetricAdmin(admin.ModelAdmin):
    list_display = ('date', 'active_students_count', 'enrollments_count', 'revenue_amount')


@admin.register(ApplicationErrorLog)
class ApplicationErrorLogAdmin(admin.ModelAdmin):
    list_display = ('level', 'source', 'path', 'occurrence_count', 'is_resolved', 'last_seen_at')
    list_filter = ('level', 'is_resolved', 'source')


@admin.register(ObservabilityAlertConfig)
class ObservabilityAlertConfigAdmin(admin.ModelAdmin):
    list_display = ('slow_request_threshold_ms', 'error_burst_threshold', 'enable_exception_capture', 'updated_at')


@admin.register(LandingConversionEvent)
class LandingConversionEventAdmin(admin.ModelAdmin):
    list_display = ('event_type', 'page_path', 'cta_label', 'utm_source', 'referrer_host', 'created_at')
    list_filter = ('event_type', 'utm_source')
    search_fields = ('page_path', 'cta_label', 'referrer_host')
