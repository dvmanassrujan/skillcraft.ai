import os
import re
import time
from datetime import timedelta
from django.conf import settings
from django.db import connection
from django.utils import timezone
from analytics.models import ApplicationErrorLog, ObservabilityAlertConfig
from core.models import Notification
from core.notifications import NotificationService
from payments.models import Payment, Order
from payments.services import PaymentService
from videos.models import VideoAsset, InteractiveContentPackage
from videos.services import CloudStorageService


_REDACT_PATTERNS = [
    (re.compile(r'(?i)(authorization|bearer|token|secret|password|apikey|api_key|signature)\s*[:=]\s*[^\s,;]+'), r'\1=[REDACTED]'),
    (re.compile(r'(postgres(?:ql)?://[^:\s]+:)([^@\s]+)(@)'), r'\1[REDACTED]\3'),
    (re.compile(r'\b(AIza[0-9A-Za-z\-_]{10,}|rzp_(?:live|test)_[0-9A-Za-z]{6,}|sk-[0-9A-Za-z\-_]{10,})\b'), '[REDACTED_KEY]'),
    (re.compile(r'([?&](?:token|key|secret|password|sig|signature)=)[^&\s]+', re.I), r'\1[REDACTED]'),
]


def redact_sensitive_text(text: str) -> str:
    """Scrubs tokens, credentials, DB passwords, and secret query parameters from logs."""
    cleaned = str(text or '')
    for pattern, repl in _REDACT_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned[:4000]


class ObservabilityService:
    """Centralized system health checks, sanitized error aggregation, and safe retry actions."""

    @classmethod
    def record_event(
        cls,
        level: str,
        source: str,
        message: str,
        path: str = '',
        details: str = '',
        duration_ms: int = None,
    ):
        safe_msg = redact_sensitive_text(message)[:1000]
        safe_details = redact_sensitive_text(details)
        safe_path = redact_sensitive_text(path)[:300]
        cutoff = timezone.now() - timedelta(hours=24)
        existing = ApplicationErrorLog.objects.filter(
            level=level,
            source=source[:120],
            path=safe_path,
            message=safe_msg,
            is_resolved=False,
            last_seen_at__gte=cutoff,
        ).first()
        if existing:
            existing.occurrence_count += 1
            if duration_ms is not None:
                existing.duration_ms = max(existing.duration_ms or 0, int(duration_ms))
            if safe_details:
                existing.details = safe_details
            existing.save(update_fields=['occurrence_count', 'duration_ms', 'details', 'last_seen_at'])
            return existing
        return ApplicationErrorLog.objects.create(
            level=level,
            source=source[:120],
            path=safe_path,
            message=safe_msg,
            details=safe_details,
            duration_ms=duration_ms,
        )

    @classmethod
    def check_database_health(cls) -> dict:
        t0 = time.monotonic()
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
            latency_ms = round((time.monotonic() - t0) * 1000, 2)
            return {
                'ok': True,
                'engine': connection.vendor,
                'latency_ms': latency_ms,
                'error': '',
            }
        except Exception as exc:
            return {
                'ok': False,
                'engine': connection.vendor,
                'latency_ms': None,
                'error': redact_sensitive_text(str(exc)),
            }

    @classmethod
    def scan_broken_media(cls) -> list:
        broken = []
        for va in VideoAsset.objects.select_related('lesson', 'lesson__module__course').all()[:200]:
            if va.upload_status == VideoAsset.UploadStatus.FAILED:
                broken.append({'type': 'Video Upload Failed', 'title': va.title, 'course': va.lesson.module.course.title})
            elif va.video_source == VideoAsset.VideoSource.YOUTUBE and not va.youtube_video_id:
                broken.append({'type': 'Missing YouTube ID', 'title': va.title, 'course': va.lesson.module.course.title})
            elif va.video_source == VideoAsset.VideoSource.LOCAL and va.local_file:
                try:
                    full = va.local_file.path
                    if not os.path.exists(full):
                        broken.append({'type': 'Missing Local Video File', 'title': va.title, 'course': va.lesson.module.course.title})
                except Exception:
                    pass

        for pkg in InteractiveContentPackage.objects.select_related('course').all()[:100]:
            if pkg.content_type in (InteractiveContentPackage.ContentType.SCORM_12, InteractiveContentPackage.ContentType.SCORM_2004):
                base_dir = os.path.join(str(settings.MEDIA_ROOT), pkg.extracted_storage_prefix or '')
                if not pkg.extracted_storage_prefix or not os.path.isdir(base_dir):
                    broken.append({'type': 'Missing SCORM Directory', 'title': pkg.title, 'course': pkg.course.title})
        return broken

    @classmethod
    def get_system_snapshot(cls) -> dict:
        db = cls.check_database_health()
        broken_media = cls.scan_broken_media()

        failed_notifications = list(
            Notification.objects.filter(email_sent=False)
            .exclude(email_error='')
            .select_related('user')
            .order_by('-created_at')[:25]
        )
        failed_receipts = list(
            Payment.objects.filter(status=Payment.Status.SUCCESS, receipt_sent=False)
            .exclude(receipt_error='')
            .select_related('order', 'user')
            .order_by('-created_at')[:25]
        )
        failed_orders_count = Order.objects.filter(status=Order.Status.FAILED).count()
        unresolved_errors = list(ApplicationErrorLog.objects.filter(is_resolved=False)[:40])
        resolved_errors = list(ApplicationErrorLog.objects.filter(is_resolved=True)[:15])

        r2_configured = bool(CloudStorageService.get_s3_client())
        razorpay_live = bool(
            getattr(settings, 'RAZORPAY_KEY_ID', '')
            and not str(getattr(settings, 'RAZORPAY_KEY_ID', '')).startswith('rzp_test_placeholder')
        )
        ai_configured = bool(getattr(settings, 'GEMINI_API_KEY', ''))
        email_backend = getattr(settings, 'EMAIL_BACKEND', '')

        integrations = {
            'database': db['ok'],
            'r2_storage_configured': r2_configured,
            'razorpay_live_configured': razorpay_live,
            'ai_provider_configured': ai_configured,
            'email_backend_name': email_backend.split('.')[-1] if email_backend else 'Not configured',
            'youtube_api_configured': bool(getattr(settings, 'YOUTUBE_API_KEY', '')),
        }

        is_degraded = (not db['ok']) or bool(failed_receipts) or any(
            e.level in (ApplicationErrorLog.Level.ERROR, ApplicationErrorLog.Level.WEBHOOK_FAILURE)
            for e in unresolved_errors
        )

        return {
            'overall_status': 'degraded' if is_degraded else 'healthy',
            'db': db,
            'integrations': integrations,
            'broken_media': broken_media,
            'failed_notifications': failed_notifications,
            'failed_receipts': failed_receipts,
            'failed_orders_count': failed_orders_count,
            'unresolved_errors': unresolved_errors,
            'resolved_errors': resolved_errors,
            'cfg': ObservabilityAlertConfig.get_active(),
        }

    @classmethod
    def retry_failed_receipt(cls, payment_id) -> tuple[bool, str]:
        payment = Payment.objects.select_related('order').filter(id=payment_id, status=Payment.Status.SUCCESS).first()
        if not payment:
            return False, "Payment record not found."
        res = PaymentService.send_payment_receipt(payment.order, payment)
        if res.get('sent'):
            return True, f"Receipt re-dispatched for order {payment.order.order_number}."
        return False, f"Retry failed: {redact_sensitive_text(res.get('error', 'Unknown error'))}"

    @classmethod
    def retry_failed_notification(cls, notif_id) -> tuple[bool, str]:
        from accounts.email_utils import send_email_detailed
        notif = Notification.objects.select_related('user').filter(id=notif_id).first()
        if not notif or not notif.user.email:
            return False, "Notification or user email not found."
        res = send_email_detailed(
            subject=f"{notif.title} | SkillCraft.AI",
            text_content=notif.message,
            html_content=f"<p>{notif.message}</p>",
            to_email=notif.user.email,
        )
        if res.get('sent'):
            notif.email_sent = True
            notif.email_error = ''
            notif.save(update_fields=['email_sent', 'email_error'])
            return True, f"Email reminder re-sent to {notif.user.email}."
        notif.email_error = redact_sensitive_text(res.get('error', 'Failed'))[:500]
        notif.save(update_fields=['email_error'])
        return False, f"Retry failed: {notif.email_error}"
