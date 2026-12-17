from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from analytics.views import public_health_check_view
from django.conf import settings
from django.conf.urls.static import static
from accounts.api_views import (
    api_signup_view,
    api_phone_signup_view,
    api_verify_complete_view,
    api_candidate_signup_view,
    api_verify_email_otp_view,
    api_resend_email_otp_view,
)
from core.views import (
    finish_signup_view,
    n8n_inbound_webhook_api,
    pwa_manifest_view,
    pwa_offline_view,
    pwa_service_worker_view,
    robots_txt_view,
    sitemap_xml_view,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    # Custom Firebase & Email OTP Signup & Verification Routes
    path('api/signup', api_signup_view, name='api_signup'),
    path('api/signup/', api_signup_view),
    path('api/phone-signup', api_phone_signup_view, name='api_phone_signup'),
    path('api/phone-signup/', api_phone_signup_view),
    path('api/verify-complete', api_verify_complete_view, name='api_verify_complete'),
    path('api/candidate-signup', api_candidate_signup_view, name='api_candidate_signup'),
    path('api/candidate-signup/', api_candidate_signup_view),
    path('api/verify-email-otp', api_verify_email_otp_view, name='api_verify_email_otp'),
    path('api/verify-email-otp/', api_verify_email_otp_view),
    path('api/resend-email-otp', api_resend_email_otp_view, name='api_resend_email_otp'),
    path('api/resend-email-otp/', api_resend_email_otp_view),
    path('finish-signup', finish_signup_view, name='finish_signup'),
    path('finish-signup/', finish_signup_view),

    path('', include('core.urls')),
    path('accounts/', include('accounts.urls')),
    path('courses/', include('courses.urls')),
    path('enrollments/', include('enrollments.urls')),
    path('payments/', include('payments.urls')),
    path('videos/', include('videos.urls')),
    path('live-classes/', include('live_classes.urls')),
    path('progress/', include('progress.urls')),
    path('assessments/', include('assessments.urls')),
    path('certificates/', include('certificates.urls')),
    path('chatbot/', include('chatbot.urls')),
    path('interviews/', include('interviews.urls')),
    path('analytics/', include('analytics.urls')),
    path('api/whatsapp/', include('whatsapp_integration.urls')),
    path('webhooks/whatsapp/', include('whatsapp_integration.webhook_urls')),
    path('i18n/', include('django.conf.urls.i18n')),
    path('health/', public_health_check_view, name='health'),
    path('manifest.json', pwa_manifest_view, name='pwa_manifest'),
    path('sw.js', pwa_service_worker_view, name='pwa_service_worker'),
    path('offline/', pwa_offline_view, name='pwa_offline'),
    path('robots.txt', robots_txt_view, name='robots_txt'),
    path('sitemap.xml', sitemap_xml_view, name='sitemap_xml'),
    path('api/automation/n8n-webhook/', n8n_inbound_webhook_api, name='n8n_inbound_webhook'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [
        re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    ]

handler404 = 'core.views.custom_404_view'

