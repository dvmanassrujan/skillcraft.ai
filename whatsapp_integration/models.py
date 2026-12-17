from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone


class WhatsAppMessage(models.Model):
    class Direction(models.TextChoices):
        OUTBOUND = "OUTBOUND", "Outbound"
        INBOUND = "INBOUND", "Inbound"

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        ACCEPTED = "ACCEPTED", "Accepted"
        SENT = "SENT", "Sent"
        DELIVERED = "DELIVERED", "Delivered"
        READ = "READ", "Read"
        FAILED = "FAILED", "Failed"
        RECEIVED = "RECEIVED", "Received"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="whatsapp_messages",
    )
    direction = models.CharField(max_length=10, choices=Direction.choices, default=Direction.OUTBOUND)
    recipient_phone = models.CharField(max_length=32)
    template_name = models.CharField(max_length=128, blank=True)
    template_parameters = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    meta_message_id = models.CharField(max_length=128, blank=True, db_index=True)
    idempotency_key = models.CharField(max_length=128, unique=True, null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=64, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["direction", "created_at"]),
        ]

    def __str__(self):
        return f"{self.direction} {self.recipient_phone} ({self.status})"


class WhatsAppTemplate(models.Model):
    class Category(models.TextChoices):
        AUTHENTICATION = "AUTHENTICATION", "Authentication"
        UTILITY = "UTILITY", "Utility"
        MARKETING = "MARKETING", "Marketing"

    class ApprovalStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PAUSED = "PAUSED", "Paused"
        DISABLED = "DISABLED", "Disabled"

    name = models.CharField(max_length=128, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices)
    language = models.CharField(max_length=10, default="en")
    variables = models.JSONField(default=list, blank=True)
    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING,
    )
    is_active = models.BooleanField(default=True)
    meta_template_id = models.CharField(max_length=128, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.approval_status})"


class WhatsAppWebhookEvent(models.Model):
    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]

    def mark_processed(self, error=""):
        self.processed = not bool(error)
        self.processing_error = error[:2000]
        self.processed_at = timezone.now()
        self.save(update_fields=["processed", "processing_error", "processed_at"])

    def __str__(self):
        return f"{self.event_type} ({self.event_id})"


class WhatsAppDeliveryLog(models.Model):
    message = models.ForeignKey(
        WhatsAppMessage,
        on_delete=models.CASCADE,
        related_name="delivery_logs",
    )
    status = models.CharField(max_length=20)
    timestamp = models.DateTimeField(null=True, blank=True)
    raw_data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.message_id} - {self.status}"


class WhatsAppPhoneVerification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="whatsapp_phone_verifications",
        null=True,
        blank=True,
    )
    phone_number = models.CharField(max_length=32, db_index=True)
    otp_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    resend_available_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    is_used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["phone_number", "is_used", "created_at"]),
        ]

    @classmethod
    def create_challenge(cls, phone_number, otp, user=None, expiry_minutes=5, cooldown_seconds=60):
        cls.objects.filter(phone_number=phone_number, is_used=False).update(is_used=True)
        now = timezone.now()
        return cls.objects.create(
            user=user,
            phone_number=phone_number,
            otp_hash=make_password(otp),
            expires_at=now + timedelta(minutes=expiry_minutes),
            resend_available_at=now + timedelta(seconds=cooldown_seconds),
        )

    def check_otp(self, otp):
        return check_password(str(otp or ""), self.otp_hash)

    def __str__(self):
        return f"Phone verification {self.phone_number} (used={self.is_used})"
