import logging
from datetime import datetime

from django.db.models import Q
from django.utils import timezone

from accounts.models import CustomUser
from .models import WhatsAppDeliveryLog, WhatsAppMessage, WhatsAppWebhookEvent
from .validators import normalize_phone_number

logger = logging.getLogger(__name__)

STATUS_MAP = {
    "sent": WhatsAppMessage.Status.SENT,
    "delivered": WhatsAppMessage.Status.DELIVERED,
    "read": WhatsAppMessage.Status.READ,
    "failed": WhatsAppMessage.Status.FAILED,
}


def _event_id(prefix, value):
    return f"{prefix}:{value}"


def _process_status(status):
    message_id = status.get("id", "")
    status_name = status.get("status", "")
    timestamp = status.get("timestamp", "")
    event_id = _event_id(message_id, f"{status_name}:{timestamp}")
    event, created = WhatsAppWebhookEvent.objects.get_or_create(
        event_id=event_id,
        defaults={
            "event_type": "message_status",
            "payload": status,
        },
    )
    if not created:
        return

    message = WhatsAppMessage.objects.filter(meta_message_id=message_id).first()
    if message:
        mapped_status = STATUS_MAP.get(status_name)
        if mapped_status:
            message.status = mapped_status
        errors = status.get("errors") or []
        if errors:
            error = errors[0]
            message.error_code = str(error.get("code", ""))
            message.error_message = str(error.get("title") or error.get("message") or "")
        message.save(
            update_fields=[
                "status",
                "error_code",
                "error_message",
                "updated_at",
            ]
        )
        WhatsAppDeliveryLog.objects.create(
            message=message,
            status=status_name,
            timestamp=datetime.fromtimestamp(
                int(timestamp),
                tz=timezone.get_current_timezone(),
            )
            if timestamp.isdigit()
            else None,
            raw_data=status,
        )
    event.mark_processed()


def _apply_opt_out(phone_number, body):
    command = (body or "").strip().lower()
    if command not in {"stop", "unsubscribe", "opt out", "opt-out"}:
        return
    normalized = normalize_phone_number(phone_number)
    if not normalized:
        return
    suffix = normalized[-10:]
    CustomUser.objects.filter(
        Q(phone_number__endswith=suffix) | Q(whatsapp_number__endswith=suffix)
    ).update(whatsapp_opt_in=False)


def _process_incoming(message):
    message_id = message.get("id", "")
    event, created = WhatsAppWebhookEvent.objects.get_or_create(
        event_id=_event_id("incoming", message_id),
        defaults={
            "event_type": "incoming_message",
            "payload": message,
        },
    )
    if not created:
        return

    sender = message.get("from", "")
    text = message.get("text", {}).get("body", "")
    WhatsAppMessage.objects.create(
        direction=WhatsAppMessage.Direction.INBOUND,
        recipient_phone=sender,
        status=WhatsAppMessage.Status.RECEIVED,
        meta_message_id=message_id,
        payload=message,
    )
    _apply_opt_out(sender, text)
    event.mark_processed()


def process_webhook_payload(payload):
    if not isinstance(payload, dict):
        raise ValueError("Webhook payload must be a JSON object.")
    entries = payload.get("entry")
    if not isinstance(entries, list):
        raise ValueError("Webhook payload has no entry list.")

    processed_statuses = 0
    processed_messages = 0
    for entry in entries:
        changes = entry.get("changes", []) if isinstance(entry, dict) else []
        for change in changes:
            value = change.get("value", {}) if isinstance(change, dict) else {}
            statuses = value.get("statuses", [])
            messages = value.get("messages", [])
            if isinstance(statuses, list):
                for status in statuses:
                    _process_status(status)
                    processed_statuses += 1
            if isinstance(messages, list):
                for message in messages:
                    _process_incoming(message)
                    processed_messages += 1
    return {
        "processed_statuses": processed_statuses,
        "processed_messages": processed_messages,
    }
