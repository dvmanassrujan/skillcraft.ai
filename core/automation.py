import hashlib
import hmac
import json
import logging
import os
import requests
from django.conf import settings
from django.utils import timezone
from analytics.observability import redact_sensitive_text
from core.models import AutomationEventLog

logger = logging.getLogger(__name__)


def _sanitize_payload(data: dict) -> dict:
    """Recursively strips secret/credential-looking values before persisting or transmitting."""
    sanitized = {}
    blocked_keys = ('password', 'secret', 'token', 'signature', 'api_key', 'apikey', 'database_url')
    for k, v in (data or {}).items():
        key_lower = str(k).lower()
        if any(b in key_lower for b in blocked_keys):
            sanitized[k] = '[REDACTED]'
        elif isinstance(v, dict):
            sanitized[k] = _sanitize_payload(v)
        elif isinstance(v, list):
            sanitized[k] = [
                _sanitize_payload(item)
                if isinstance(item, dict)
                else (item if (isinstance(item, (int, float, bool)) or item is None) else redact_sensitive_text(str(item)))
                for item in v
            ]
        elif isinstance(v, (int, float, bool)) or v is None:
            sanitized[k] = v
        else:
            sanitized[k] = redact_sensitive_text(str(v))[:1000]
    return sanitized


class N8nAutomationService:
    """
    Non-blocking, idempotent event emitter from Django (source of truth) to n8n workflows
    for automated WhatsApp Business notifications, email follow-ups, and admin alerts.
    """

    @classmethod
    def get_config(cls) -> dict:
        enabled = str(os.getenv('N8N_ENABLED', str(getattr(settings, 'N8N_ENABLED', False)))).lower() in ('true', '1', 'yes')
        webhook_url = (os.getenv('N8N_WEBHOOK_URL', '') or getattr(settings, 'N8N_WEBHOOK_URL', '')).strip()
        webhook_secret = (os.getenv('N8N_WEBHOOK_SECRET', '') or getattr(settings, 'N8N_WEBHOOK_SECRET', '')).strip()
        return {
            'enabled': enabled and bool(webhook_url),
            'configured': bool(webhook_url),
            'webhook_url': webhook_url,
            'has_secret': bool(webhook_secret),
            'webhook_secret': webhook_secret,
        }

    @classmethod
    def _deliver(cls, log_entry: AutomationEventLog, cfg: dict) -> AutomationEventLog:
        body_bytes = json.dumps({
            'event_type': log_entry.event_type,
            'idempotency_key': log_entry.idempotency_key,
            'timestamp': timezone.now().isoformat(),
            'source': 'SkillCraftAIHub',
            'data': log_entry.payload,
        }).encode('utf-8')

        headers = {
            'Content-Type': 'application/json',
            'X-SkillCraft-Event': log_entry.event_type,
            'X-SkillCraft-Idempotency-Key': log_entry.idempotency_key,
        }
        if cfg['webhook_secret']:
            sig = hmac.new(cfg['webhook_secret'].encode('utf-8'), body_bytes, hashlib.sha256).hexdigest()
            headers['X-SkillCraft-Signature'] = sig

        log_entry.attempts += 1
        log_entry.target_url = cfg['webhook_url'][:255]
        try:
            resp = requests.post(cfg['webhook_url'], data=body_bytes, headers=headers, timeout=3)
            log_entry.response_code = resp.status_code
            if 200 <= resp.status_code < 300:
                log_entry.status = AutomationEventLog.Status.SENT
                log_entry.last_error = ''
            else:
                log_entry.status = AutomationEventLog.Status.FAILED
                log_entry.last_error = redact_sensitive_text(resp.text)[:500]
        except Exception as exc:
            log_entry.status = AutomationEventLog.Status.FAILED
            log_entry.last_error = redact_sensitive_text(str(exc))[:500]
            logger.warning("n8n automation dispatch failed for %s: %s", log_entry.event_type, log_entry.last_error)

        log_entry.save(update_fields=['target_url', 'status', 'attempts', 'response_code', 'last_error', 'updated_at'])
        return log_entry

    @classmethod
    def emit(cls, event_type: str, idempotency_key: str, payload: dict) -> AutomationEventLog | None:
        """
        Records and optionally dispatches an idempotent n8n event.
        Never raises or interrupts essential LMS transactions.
        """
        try:
            clean_payload = _sanitize_payload(payload)
            cfg = cls.get_config()
            existing = AutomationEventLog.objects.filter(idempotency_key=idempotency_key[:120]).first()
            if existing and existing.status == AutomationEventLog.Status.SENT:
                return existing

            log_entry, _ = AutomationEventLog.objects.get_or_create(
                idempotency_key=idempotency_key[:120],
                defaults={
                    'event_type': event_type[:80],
                    'payload': clean_payload,
                    'target_url': cfg['webhook_url'][:255] if cfg['webhook_url'] else '',
                    'status': AutomationEventLog.Status.SKIPPED,
                },
            )
            if not cfg['enabled']:
                return log_entry
            return cls._deliver(log_entry, cfg)
        except Exception as exc:
            logger.warning("n8n emit skipped safely due to internal error: %s", redact_sensitive_text(str(exc)))
            return None

    @classmethod
    def retry_event(cls, event_id) -> tuple[bool, str]:
        entry = AutomationEventLog.objects.filter(id=event_id).first()
        if not entry:
            return False, "Automation event log not found."
        cfg = cls.get_config()
        if not cfg['enabled']:
            return False, "n8n webhook dispatch is not enabled (set N8N_ENABLED=True and N8N_WEBHOOK_URL)."
        cls._deliver(entry, cfg)
        if entry.status == AutomationEventLog.Status.SENT:
            return True, f"Re-dispatched '{entry.event_type}' (HTTP {entry.response_code})."
        return False, f"Retry failed: {entry.last_error or entry.response_code}"
