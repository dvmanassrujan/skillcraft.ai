from analytics.observability import redact_sensitive_text
from core.models import SecurityAuditLog


class AuditService:
    """Centralized, secret-redacted security and governance audit trail."""

    @staticmethod
    def _extract_ip(request) -> str:
        if not request:
            return ''
        fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if fwd:
            return fwd.split(',')[0].strip()[:64]
        return str(request.META.get('REMOTE_ADDR', '') or '')[:64]

    @classmethod
    def log(
        cls,
        action: str,
        actor=None,
        actor_email: str = '',
        request=None,
        target_type: str = '',
        target_id: str = '',
        metadata: dict = None,
        status: str = SecurityAuditLog.Status.SUCCESS,
    ):
        user_obj = actor if (actor and getattr(actor, 'is_authenticated', False)) else None
        resolved_email = (
            getattr(user_obj, 'email', '')
            or actor_email
            or (getattr(request.user, 'email', '') if request and getattr(request.user, 'is_authenticated', False) else '')
        )
        safe_meta = {}
        for k, v in (metadata or {}).items():
            if any(s in str(k).lower() for s in ('password', 'secret', 'token', 'signature')):
                safe_meta[k] = '[REDACTED]'
            elif isinstance(v, (int, float, bool)) or v is None:
                safe_meta[k] = v
            else:
                safe_meta[k] = redact_sensitive_text(str(v))[:400]

        return SecurityAuditLog.objects.create(
            actor=user_obj,
            actor_email=redact_sensitive_text(resolved_email)[:255],
            action=action[:100],
            target_type=target_type[:80],
            target_id=str(target_id)[:100],
            ip_address=cls._extract_ip(request),
            metadata=safe_meta,
            status=status,
        )
