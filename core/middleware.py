from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from django.utils import timezone


class TimezoneMiddleware:
    """Activates the authenticated user's configured timezone per request (default Asia/Kolkata)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tz_name = 'Asia/Kolkata'
        if getattr(request, 'user', None) and request.user.is_authenticated:
            user_tz = (getattr(request.user, 'timezone', '') or '').strip()
            if user_tz:
                tz_name = user_tz
        try:
            timezone.activate(ZoneInfo(tz_name))
        except (ZoneInfoNotFoundError, ValueError):
            timezone.activate(ZoneInfo('Asia/Kolkata'))
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
