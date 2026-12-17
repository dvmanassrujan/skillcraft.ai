import json
import hmac

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .services import send_otp, verify_otp
from .validators import validate_webhook_signature
from .webhooks import process_webhook_payload

User = get_user_model()


def _request_data(request):
    if request.content_type == "application/json":
        return json.loads(request.body.decode("utf-8"))
    return request.POST.dict()


@csrf_exempt
@require_POST
def send_whatsapp_otp_view(request):
    from .client import is_cloud_api_enabled
    if not is_cloud_api_enabled():
        return JsonResponse({"status": "error", "message": "WhatsApp Cloud API OTP is disabled."}, status=503)
    try:
        data = _request_data(request)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"status": "error", "message": "Invalid request payload."}, status=400)

    email = (data.get("email") or "").strip().lower()
    phone_number = data.get("phone_number") or data.get("phoneNumber") or ""
    user = request.user if request.user.is_authenticated else User.objects.filter(email__iexact=email).first()
    if not user:
        return JsonResponse(
            {"status": "error", "message": "A registered student account is required."},
            status=400,
        )

    result = send_otp(user=user, phone_number=phone_number)
    if not result["sent"]:
        message = result["error"]
        if result.get("retry_after"):
            message = "Please wait before requesting another OTP."
        else:
            message = "Unable to send WhatsApp OTP."
        return JsonResponse(
            {
                "status": "error",
                "message": message,
                "retryAfter": result.get("retry_after", 0),
            },
            status=429 if result.get("retry_after") else 400,
        )
    return JsonResponse({"status": "success", "message": "OTP sent successfully."})


@csrf_exempt
@require_POST
def verify_whatsapp_otp_view(request):
    from .client import is_cloud_api_enabled
    if not is_cloud_api_enabled():
        return JsonResponse({"status": "error", "message": "WhatsApp Cloud API OTP is disabled."}, status=503)
    try:
        data = _request_data(request)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"status": "error", "message": "Invalid request payload."}, status=400)

    email = (data.get("email") or "").strip().lower()
    phone_number = data.get("phone_number") or data.get("phoneNumber") or ""
    otp = data.get("otp") or data.get("otp_code") or ""
    user = request.user if request.user.is_authenticated else User.objects.filter(email__iexact=email).first()
    if not user:
        return JsonResponse(
            {"status": "error", "message": "A registered student account is required."},
            status=400,
        )

    result = verify_otp(phone_number=phone_number, otp=otp, user=user)
    if not result["verified"]:
        return JsonResponse({"status": "error", "message": result["error"]}, status=400)
    return JsonResponse({"status": "success", "message": "Phone number verified."})


@csrf_exempt
def whatsapp_webhook_view(request):
    from .client import is_cloud_api_enabled
    if not is_cloud_api_enabled():
        return JsonResponse({"status": "error", "message": "WhatsApp Cloud API webhook is disabled."}, status=503)
    if request.method == "GET":
        mode = request.GET.get("hub.mode", "")
        verify_token = request.GET.get("hub.verify_token", "")
        challenge = request.GET.get("hub.challenge", "")
        configured_token = getattr(settings, "WHATSAPP_VERIFY_TOKEN", "")
        if (
            mode == "subscribe"
            and configured_token
            and hmac.compare_digest(verify_token, configured_token)
        ):
            return HttpResponse(challenge)
        return HttpResponseBadRequest("Webhook verification failed.")

    if request.method != "POST":
        return HttpResponseBadRequest("POST required.")

    signature = request.headers.get("X-Hub-Signature-256", "")
    app_secret = getattr(settings, "WHATSAPP_APP_SECRET", "")
    if not validate_webhook_signature(request.body, signature, app_secret):
        return HttpResponse(status=403)
    try:
        payload = json.loads(request.body.decode("utf-8"))
        process_webhook_payload(payload)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        return HttpResponse(status=400)
    return HttpResponse(status=200)
