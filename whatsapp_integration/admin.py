from django.conf import settings
from django.contrib import admin
from django.template.response import TemplateResponse
from django.urls import path

from .models import (
    WhatsAppDeliveryLog,
    WhatsAppMessage,
    WhatsAppPhoneVerification,
    WhatsAppTemplate,
    WhatsAppWebhookEvent,
)
from .services import get_business_phone_numbers, get_phone_number_details


class WhatsAppMessageAdmin(admin.ModelAdmin):
    change_list_template = "admin/whatsapp_integration/whatsappmessage/change_list.html"
    list_display = (
        "recipient_phone",
        "direction",
        "template_name",
        "status",
        "meta_message_id",
        "created_at",
    )
    list_filter = ("direction", "status", "template_name", "created_at")
    search_fields = ("recipient_phone", "template_name", "meta_message_id", "idempotency_key")
    readonly_fields = (
        "user",
        "direction",
        "recipient_phone",
        "template_name",
        "template_parameters",
        "status",
        "meta_message_id",
        "idempotency_key",
        "payload",
        "error_code",
        "error_message",
        "created_at",
        "updated_at",
    )
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "test-connection/",
                self.admin_site.admin_view(self.test_connection),
                name="whatsapp_integration_test_connection",
            )
        ]
        return custom + urls

    def test_connection(self, request):
        from .click_to_chat import get_click_to_chat_status
        click_to_chat = get_click_to_chat_status()
        context = {
            **self.admin_site.each_context(request),
            "title": "WhatsApp Business App Integration Status (Option C)",
            "enabled": bool(getattr(settings, "WHATSAPP_ENABLED", False)),
            "cloud_api_enabled": bool(getattr(settings, "WHATSAPP_CLOUD_API_ENABLED", False)),
            "click_to_chat": click_to_chat,
            "phone_number_id": getattr(settings, "WHATSAPP_PHONE_NUMBER_ID", ""),
            "business_account_id": getattr(settings, "WHATSAPP_BUSINESS_ACCOUNT_ID", ""),
            "api_version": getattr(settings, "WHATSAPP_API_VERSION", ""),
            "details": {"success": False, "data": {}, "error": "Cloud API is disabled (Option C Click-to-Chat active)."},
            "business_numbers": {"success": False, "data": {}, "error": "Cloud API is disabled (Option C Click-to-Chat active)."},
            "message_total": WhatsAppMessage.objects.count(),
            "message_successful": WhatsAppMessage.objects.filter(
                status__in=[
                    WhatsAppMessage.Status.ACCEPTED,
                    WhatsAppMessage.Status.SENT,
                    WhatsAppMessage.Status.DELIVERED,
                    WhatsAppMessage.Status.READ,
                ]
            ).count(),
            "message_failed": WhatsAppMessage.objects.filter(
                status=WhatsAppMessage.Status.FAILED
            ).count(),
            "latest_message": WhatsAppMessage.objects.order_by("-created_at").first(),
            "webhook_count": WhatsAppWebhookEvent.objects.count(),
            "templates": WhatsAppTemplate.objects.all(),
        }
        return TemplateResponse(
            request,
            "admin/whatsapp_integration/status.html",
            context,
        )


@admin.register(WhatsAppTemplate)
class WhatsAppTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "language", "approval_status", "is_active", "updated_at")
    list_filter = ("category", "approval_status", "is_active")
    search_fields = ("name", "meta_template_id")
    readonly_fields = ("updated_at",)


@admin.register(WhatsAppWebhookEvent)
class WhatsAppWebhookEventAdmin(admin.ModelAdmin):
    list_display = ("event_id", "event_type", "processed", "received_at", "processed_at")
    list_filter = ("event_type", "processed", "received_at")
    search_fields = ("event_id", "processing_error")
    readonly_fields = (
        "event_id",
        "event_type",
        "payload",
        "processed",
        "processing_error",
        "received_at",
        "processed_at",
    )

    def has_add_permission(self, request):
        return False


@admin.register(WhatsAppDeliveryLog)
class WhatsAppDeliveryLogAdmin(admin.ModelAdmin):
    list_display = ("message", "status", "timestamp", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("message__meta_message_id", "message__recipient_phone")
    readonly_fields = ("message", "status", "timestamp", "raw_data", "created_at")

    def has_add_permission(self, request):
        return False


@admin.register(WhatsAppPhoneVerification)
class WhatsAppPhoneVerificationAdmin(admin.ModelAdmin):
    list_display = ("phone_number", "user", "attempts", "expires_at", "is_used", "created_at")
    list_filter = ("is_used", "created_at")
    search_fields = ("phone_number", "user__email")
    exclude = ("otp_hash",)
    readonly_fields = (
        "user",
        "phone_number",
        "created_at",
        "expires_at",
        "resend_available_at",
        "attempts",
        "is_used",
    )

    def has_add_permission(self, request):
        return False


admin.site.register(WhatsAppMessage, WhatsAppMessageAdmin)
