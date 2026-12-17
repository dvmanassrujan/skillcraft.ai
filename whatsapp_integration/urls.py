from django.urls import path

from .views import send_whatsapp_otp_view, verify_whatsapp_otp_view

app_name = "whatsapp_integration"

urlpatterns = [
    path("send-otp/", send_whatsapp_otp_view, name="send_otp"),
    path("verify-otp/", verify_whatsapp_otp_view, name="verify_otp"),
]
