from django.contrib import admin
from .models import Enrollment, PrerequisiteOverride, WaitlistEntry, EnrollmentAuditLog


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('user', 'course', 'enrollment_type', 'is_active', 'enrolled_at')
    list_filter = ('enrollment_type', 'is_active', 'course')
    search_fields = ('user__email', 'course__title')


@admin.register(PrerequisiteOverride)
class PrerequisiteOverrideAdmin(admin.ModelAdmin):
    list_display = ('student', 'course', 'approved_by', 'created_at')
    search_fields = ('student__email', 'course__title')


@admin.register(WaitlistEntry)
class WaitlistEntryAdmin(admin.ModelAdmin):
    list_display = ('user', 'course', 'status', 'offered_at', 'offer_expires_at', 'created_at')
    list_filter = ('status', 'course')
    search_fields = ('user__email', 'course__title')


@admin.register(EnrollmentAuditLog)
class EnrollmentAuditLogAdmin(admin.ModelAdmin):
    list_display = ('action', 'user', 'course', 'actor', 'created_at')
    list_filter = ('action', 'course')
    search_fields = ('user__email', 'course__title')
