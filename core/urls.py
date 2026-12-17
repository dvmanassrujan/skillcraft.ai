from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('about/', views.about_view, name='about'),
    path('about-trainer/', views.about_trainer_view, name='about_trainer'),
    path('contact/', views.contact_view, name='contact'),
    path('blog/', views.blog_list_view, name='blog_list'),
    path('blog/<slug:slug>/', views.blog_detail_view, name='blog_detail'),
    path('faq/', views.faq_view, name='faq'),
    path('privacy-policy/', views.privacy_policy_view, name='privacy'),
    path('terms/', views.terms_view, name='terms'),
    path('dashboard/', views.dashboard_router_view, name='dashboard_router'),
    path('manage-site-config/', views.manage_site_config_view, name='manage_site_config'),
    path('manage-inquiries/<int:inquiry_id>/resolve/', views.resolve_inquiry_view, name='resolve_inquiry'),
    path('crm/enquiries/', views.enquiry_crm_view, name='enquiry_crm'),
    path('notifications/', views.notification_centre_view, name='notifications'),
    path('notifications/<int:notif_id>/read/', views.mark_notification_read_view, name='mark_notification_read'),
    path('manage-notifications/', views.manage_notifications_view, name='manage_notifications'),
    path('support/', views.support_ticket_list_view, name='support_list'),
    path('support/<str:ticket_id>/', views.support_ticket_detail_view, name='support_detail'),
    path('operations/', views.admin_operations_view, name='admin_operations'),
    path('gmail/authorize/', views.gmail_authorize_view, name='gmail_authorize'),
    path('gmail/oauth2callback/', views.gmail_oauth2callback_view, name='gmail_oauth2callback'),
]
