from django.contrib import admin
from .models import (
    ContactInquiry, FAQItem, SiteConfiguration, Notification, SupportTicket, SupportTicketReply,
    AutomationEventLog, DatabaseBackupRecord, SecurityAuditLog, BlogPost,
)

admin.site.register(ContactInquiry)
admin.site.register(FAQItem)
admin.site.register(SiteConfiguration)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'category', 'is_read', 'email_sent', 'created_at')
    list_filter = ('category', 'is_read', 'email_sent')
    search_fields = ('user__email', 'title', 'message')


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('ticket_id', 'user', 'category', 'priority', 'status', 'assigned_to', 'updated_at')
    list_filter = ('category', 'priority', 'status')
    search_fields = ('ticket_id', 'user__email', 'subject')


@admin.register(SupportTicketReply)
class SupportTicketReplyAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'author', 'is_staff_reply', 'created_at')


@admin.register(AutomationEventLog)
class AutomationEventLogAdmin(admin.ModelAdmin):
    list_display = ('event_type', 'status', 'attempts', 'response_code', 'created_at')
    list_filter = ('event_type', 'status')
    search_fields = ('idempotency_key', 'event_type')


@admin.register(DatabaseBackupRecord)
class DatabaseBackupRecordAdmin(admin.ModelAdmin):
    list_display = ('engine', 'file_path', 'file_size_bytes', 'verified', 'triggered_by', 'created_at')
    list_filter = ('engine', 'verified')


@admin.register(SecurityAuditLog)
class SecurityAuditLogAdmin(admin.ModelAdmin):
    list_display = ('action', 'status', 'actor_email', 'target_type', 'ip_address', 'created_at')
    list_filter = ('action', 'status')
    search_fields = ('actor_email', 'action', 'target_id')


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'is_published', 'is_author_verified', 'published_at', 'updated_at')
    list_filter = ('category', 'is_published', 'is_author_verified')
    search_fields = ('title', 'summary', 'keywords')
    prepopulated_fields = {'slug': ('title',)}

