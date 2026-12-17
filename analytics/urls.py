from django.urls import path
from . import views

app_name = 'analytics'

urlpatterns = [
    path('trainer/', views.trainer_analytics_view, name='trainer_analytics'),
    path('admin/', views.admin_analytics_view, name='admin_analytics'),
    path('health/', views.public_health_check_view, name='public_health'),
    path('system-health/', views.system_health_view, name='system_health'),
    path('track-cta/', views.track_landing_cta_api, name='track_cta'),
]
