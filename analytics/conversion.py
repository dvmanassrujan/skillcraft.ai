from urllib.parse import urlparse
from analytics.models import LandingConversionEvent


def record_conversion_event(request, event_type: str, page_path: str = '', cta_label: str = ''):
    """Safely logs a lightweight, anonymous-friendly conversion funnel event without blocking requests."""
    try:
        resolved_path = (page_path or getattr(request, 'path', '/') or '/')[:255]
        utm_source = (
            request.GET.get('utm_source')
            or request.POST.get('utm_source')
            or ''
        ).strip()[:120]
        referer = request.META.get('HTTP_REFERER', '')
        referrer_host = (urlparse(referer).netloc or '')[:160]
        return LandingConversionEvent.objects.create(
            page_path=resolved_path,
            event_type=event_type,
            cta_label=(cta_label or '')[:120],
            utm_source=utm_source,
            referrer_host=referrer_host,
        )
    except Exception:
        return None
