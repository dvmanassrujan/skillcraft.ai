import logging
import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .client import (
    WhatsAppAPIError,
    WhatsAppCloudClient,
    WhatsAppConfigurationError,
    WhatsAppIntegrationError,
)
from .models import WhatsAppMessage, WhatsAppPhoneVerification, WhatsAppTemplate
from .validators import normalize_phone_number, validate_template_parameters

logger = logging.getLogger(__name__)


def _is_cloud_api_enabled() -> bool:
    from .client import is_cloud_api_enabled
    return is_cloud_api_enabled()


def _disabled_result(error="WhatsApp integration is disabled."):
    return {"sent": False, "message_id": "", "error": error, "message": None}


def _safe_template_record(template_name):
    template = WhatsAppTemplate.objects.filter(name=template_name).first()
    if template and (
        template.approval_status != WhatsAppTemplate.ApprovalStatus.APPROVED
        or not template.is_active
    ):
        return template
    return None


def send_template_message(
    *,
    recipient,
    template_name,
    parameters=None,
    language=None,
    idempotency_key=None,
    user=None,
):
    if not _is_cloud_api_enabled():
        return _disabled_result()

    normalized = normalize_phone_number(
        recipient,
        getattr(settings, "WHATSAPP_DEFAULT_COUNTRY_CODE", "91"),
    )
    if not normalized:
        return {"sent": False, "message_id": "", "error": "Invalid recipient phone number.", "message": None}

    template = _safe_template_record(template_name)
    if template:
        return {
            "sent": False,
            "message_id": "",
            "error": f"Template '{template_name}' is not approved or is inactive.",
            "message": None,
        }

    try:
        params = validate_template_parameters(parameters)
    except ValueError as exc:
        return {"sent": False, "message_id": "", "error": str(exc), "message": None}

    if idempotency_key:
        existing = WhatsAppMessage.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return {
                "sent": existing.status in {
                    WhatsAppMessage.Status.ACCEPTED,
                    WhatsAppMessage.Status.SENT,
                    WhatsAppMessage.Status.DELIVERED,
                    WhatsAppMessage.Status.READ,
                },
                "message_id": existing.meta_message_id,
                "error": existing.error_message,
                "message": existing,
            }

    message = WhatsAppMessage.objects.create(
        user=user,
        recipient_phone=normalized,
        template_name=template_name,
        template_parameters=params,
        idempotency_key=idempotency_key,
        status=WhatsAppMessage.Status.QUEUED,
    )

    try:
        client = WhatsAppCloudClient()
        response = client.send_template(
            normalized,
            template_name,
            params,
            language or getattr(settings, "WHATSAPP_DEFAULT_LANGUAGE", "en"),
        )
        meta_message_id = response["messages"][0]["id"]
        message.meta_message_id = meta_message_id
        message.status = WhatsAppMessage.Status.ACCEPTED
        message.payload = response
        message.save(update_fields=["meta_message_id", "status", "payload", "updated_at"])
        return {
            "sent": True,
            "message_id": meta_message_id,
            "error": "",
            "message": message,
        }
    except (WhatsAppConfigurationError, WhatsAppAPIError, WhatsAppIntegrationError) as exc:
        message.status = WhatsAppMessage.Status.FAILED
        message.error_code = getattr(exc, "error_code", "")
        message.error_message = str(exc)[:2000]
        message.save(update_fields=["status", "error_code", "error_message", "updated_at"])
        logger.error("WhatsApp template send failed for %s: %s", normalized, exc)
        return {
            "sent": False,
            "message_id": "",
            "error": str(exc),
            "message": message,
        }


def send_otp(*, user=None, phone_number=None):
    if not getattr(settings, "WHATSAPP_ENABLED", False):
        return {"sent": False, "error": "WhatsApp integration is disabled.", "verification": None}

    normalized = normalize_phone_number(
        phone_number,
        getattr(settings, "WHATSAPP_DEFAULT_COUNTRY_CODE", "91"),
    )
    if not normalized:
        return {"sent": False, "error": "Invalid phone number.", "verification": None}

    now = timezone.now()
    active = (
        WhatsAppPhoneVerification.objects.filter(
            phone_number=normalized,
            is_used=False,
        )
        .order_by("-created_at")
        .first()
    )
    if active and active.resend_available_at > now:
        return {
            "sent": False,
            "error": "Please wait before requesting another OTP.",
            "verification": active,
            "retry_after": int((active.resend_available_at - now).total_seconds()),
        }

    otp = f"{secrets.randbelow(900000) + 100000:06d}"
    with transaction.atomic():
        verification = WhatsAppPhoneVerification.create_challenge(
            normalized,
            otp,
            user=user,
        )

    result = send_template_message(
        recipient=normalized,
        template_name=getattr(settings, "WHATSAPP_OTP_TEMPLATE", "skillcraft_otp"),
        parameters=[otp],
        idempotency_key=f"otp:{verification.id}",
        user=user,
    )
    if not result["sent"]:
        verification.is_used = True
        verification.save(update_fields=["is_used"])
        return {
            "sent": False,
            "error": result["error"],
            "verification": None,
        }
    return {
        "sent": True,
        "error": "",
        "verification": verification,
        "message_id": result["message_id"],
    }


def verify_otp(*, phone_number, otp, user=None):
    normalized = normalize_phone_number(
        phone_number,
        getattr(settings, "WHATSAPP_DEFAULT_COUNTRY_CODE", "91"),
    )
    if not normalized or not otp:
        return {"verified": False, "error": "Phone number and OTP are required."}

    verification = (
        WhatsAppPhoneVerification.objects.filter(
            phone_number=normalized,
            is_used=False,
        )
        .order_by("-created_at")
        .first()
    )
    if not verification:
        return {"verified": False, "error": "No active OTP found. Please request a new code."}
    if verification.expires_at < timezone.now():
        if user and verification.user_id and verification.user_id != user.id:
            return {"verified": False, "error": "No active OTP found. Please request a new code."}

        verification.is_used = True
        verification.save(update_fields=["is_used"])
        return {"verified": False, "error": "OTP has expired. Please request a new code."}
    if verification.attempts >= 5:
        verification.is_used = True
        verification.save(update_fields=["is_used"])
        return {"verified": False, "error": "Too many invalid attempts. Please request a new code."}
    if not verification.check_otp(otp):
        verification.attempts += 1
        if verification.attempts >= 5:
            verification.is_used = True
        verification.save(update_fields=["attempts", "is_used"])
        return {"verified": False, "error": "Invalid OTP code."}

    verification.is_used = True
    verification.save(update_fields=["is_used"])
    target_user = user or verification.user
    if target_user:
        target_user.phone_verified_at = timezone.now()
        target_user.phone_number = normalized
        if not target_user.whatsapp_number:
            target_user.whatsapp_number = normalized
        target_user.save(
            update_fields=["phone_verified_at", "phone_number", "whatsapp_number"]
        )
    return {"verified": True, "error": "", "user": target_user}


def send_payment_confirmation(order, payment):
    if not _is_cloud_api_enabled():
        return _disabled_result()
    if order.status != order.Status.COMPLETED or payment.status != payment.Status.SUCCESS:
        return {"sent": False, "message_id": "", "error": "Payment is not verified.", "message": None}

    user = order.user or payment.user
    if not user.whatsapp_opt_in:
        return {"sent": False, "message_id": "", "error": "Student opted out.", "message": None}
    recipient = user.effective_whatsapp_number
    if not recipient:
        return {"sent": False, "message_id": "", "error": "No WhatsApp number is available.", "message": None}

    item = order.course.title if order.item_type == order.ItemType.COURSE and order.course else ""
    if order.item_type == order.ItemType.COMBO and order.combo_package:
        item = order.combo_package.title
    name = user.get_full_name() or user.first_name or user.username
    parameters = [
        name,
        item,
        f"{payment.currency} {payment.amount}",
        payment.razorpay_payment_id or str(payment.id),
    ]
    return send_template_message(
        recipient=recipient,
        template_name=getattr(settings, "WHATSAPP_PAYMENT_TEMPLATE", "skillcraft_payment"),
        parameters=parameters,
        idempotency_key=f"payment:{payment.id}",
        user=user,
    )


def send_job_notification(user, job):
    if not _is_cloud_api_enabled():
        return _disabled_result()
    if not user.whatsapp_opt_in:
        return {"sent": False, "message_id": "", "error": "Student opted out.", "message": None}
    recipient = user.effective_whatsapp_number
    if not recipient:
        return {"sent": False, "message_id": "", "error": "No WhatsApp number is available.", "message": None}
    if not job.is_active:
        return {"sent": False, "message_id": "", "error": "Job is not active.", "message": None}

    name = user.get_full_name() or user.first_name or user.username
    return send_template_message(
        recipient=recipient,
        template_name=getattr(settings, "WHATSAPP_JOB_TEMPLATE", "skillcraft_job"),
        parameters=[
            name,
            job.title,
            job.company_name,
            job.location,
            job.apply_url,
        ],
        idempotency_key=f"job:{job.id}:{user.id}",
        user=user,
    )


def get_phone_number_details():
    try:
        return {"success": True, "data": WhatsAppCloudClient().get_phone_number_details(), "error": ""}
    except (WhatsAppConfigurationError, WhatsAppAPIError) as exc:
        return {"success": False, "data": {}, "error": str(exc)}


def get_business_phone_numbers():
    try:
        return {"success": True, "data": WhatsAppCloudClient().get_business_phone_numbers(), "error": ""}
    except (WhatsAppConfigurationError, WhatsAppAPIError) as exc:
        return {"success": False, "data": {}, "error": str(exc)}
