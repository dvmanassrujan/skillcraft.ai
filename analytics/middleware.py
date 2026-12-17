import time
import traceback
from analytics.models import ApplicationErrorLog, ObservabilityAlertConfig
from analytics.observability import ObservabilityService


class ObservabilityMiddleware:
    """Measures request duration and logs sanitized slow requests and unhandled exceptions."""

    SKIP_PREFIXES = ('/static/', '/media/', '/health/', '/analytics/health/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        t0 = time.monotonic()
        response = self.get_response(request)
        duration_ms = int((time.monotonic() - t0) * 1000)

        path = getattr(request, 'path', '') or ''
        if not path.startswith(self.SKIP_PREFIXES):
            try:
                cfg = ObservabilityAlertConfig.get_active()
                if cfg.slow_request_threshold_ms > 0 and duration_ms >= cfg.slow_request_threshold_ms:
                    ObservabilityService.record_event(
                        level=ApplicationErrorLog.Level.SLOW_REQUEST,
                        source='django.request.latency',
                        path=path,
                        message=f"Slow request ({request.method} {path}): {duration_ms} ms",
                        duration_ms=duration_ms,
                    )
            except Exception:
                pass
        return response

    def process_exception(self, request, exception):
        try:
            cfg = ObservabilityAlertConfig.get_active()
            if cfg.enable_exception_capture:
                ObservabilityService.record_event(
                    level=ApplicationErrorLog.Level.ERROR,
                    source='django.request.exception',
                    path=getattr(request, 'path', '') or '',
                    message=f"{type(exception).__name__}: {exception}",
                    details=traceback.format_exc(),
                )
        except Exception:
            pass
        return None
