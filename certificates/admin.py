from django.contrib import admin

from .models import Certificate, CertificateAuditLog, CertificateRequirement


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ('certificate_code', 'user', 'course', 'status', 'issue_date', 'reissue_count')
    list_filter = ('status', 'issue_date')
    search_fields = (
        'certificate_code',
        'verification_token',
        'user__email',
        'user__first_name',
        'user__last_name',
        'course__title',
    )
    readonly_fields = ('id', 'verification_token', 'created_at')


@admin.register(CertificateRequirement)
class CertificateRequirementAdmin(admin.ModelAdmin):
    list_display = ('course', 'is_enabled', 'required_lesson_completion_percentage', 'minimum_quiz_score')
    list_filter = ('is_enabled', 'require_mandatory_assignments', 'require_final_assessment')
    search_fields = ('course__title',)


@admin.register(CertificateAuditLog)
class CertificateAuditLogAdmin(admin.ModelAdmin):
    list_display = ('certificate', 'action', 'actor', 'created_at')
    list_filter = ('action', 'created_at')
    search_fields = ('certificate__certificate_code', 'actor__email', 'reason')
    readonly_fields = ('certificate', 'actor', 'action', 'reason', 'metadata', 'created_at')
