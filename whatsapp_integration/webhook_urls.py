from django.urls import path

from .views import whatsapp_webhook_view

urlpatterns = [
    path("", whatsapp_webhook_view, name="whatsapp_webhook"),
]
