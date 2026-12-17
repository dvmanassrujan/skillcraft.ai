from django.contrib import admin
from .models import LiveClass, LiveClassAttendance, DemoSession, DemoBooking, LiveClassProviderConfig


@admin.register(LiveClass)
class LiveClassAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'trainer', 'scheduled_start_time', 'status')
    list_filter = ('status', 'course')
    search_fields = ('title', 'course__title')


@admin.register(LiveClassAttendance)
class LiveClassAttendanceAdmin(admin.ModelAdmin):
    list_display = ('live_class', 'student', 'status', 'joined_at', 'updated_at')
    list_filter = ('status', 'live_class__course')
    search_fields = ('student__email', 'live_class__title')


@admin.register(DemoSession)
class DemoSessionAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'trainer', 'session_date', 'start_time', 'max_seats', 'is_active')
    list_filter = ('is_active', 'course')


@admin.register(DemoBooking)
class DemoBookingAdmin(admin.ModelAdmin):
    list_display = ('booking_code', 'visitor_name', 'visitor_email', 'course', 'preferred_date', 'status', 'confirmation_email_sent')
    list_filter = ('status', 'course')
    search_fields = ('booking_code', 'visitor_email', 'visitor_name')


@admin.register(LiveClassProviderConfig)
class LiveClassProviderConfigAdmin(admin.ModelAdmin):
    list_display = ('provider', 'is_enabled', 'client_id', 'webhook_secret_env_key', 'updated_at')
    list_filter = ('is_enabled', 'provider')

