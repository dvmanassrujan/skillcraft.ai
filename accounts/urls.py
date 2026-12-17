from django.urls import path, reverse_lazy
from django.contrib.auth import views as auth_views
from . import views
from . import dashboard_views
from . import api_views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.register_student_view, name='register'),
    path('login/', views.login_student_view, name='login'),
    path('trainer-login/', views.login_trainer_view, name='trainer_login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),

    # Password Reset & Change (Delivered via Gmail API)
    path(
        'password-reset/',
        views.SafePasswordResetView.as_view(
            template_name='accounts/password_reset_form.html',
            email_template_name='accounts/password_reset_email.txt',
            subject_template_name='accounts/password_reset_subject.txt',
            success_url=reverse_lazy('accounts:password_reset_done'),
        ),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='accounts/password_reset_done.html',
        ),
        name='password_reset_done',
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='accounts/password_reset_confirm.html',
            success_url=reverse_lazy('accounts:password_reset_complete'),
        ),
        name='password_reset_confirm',
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='accounts/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),
    path(
        'password-change/',
        auth_views.PasswordChangeView.as_view(
            template_name='accounts/password_change.html',
            success_url=reverse_lazy('accounts:password_change_done'),
        ),
        name='password_change',
    ),
    path(
        'password-change/done/',
        auth_views.PasswordChangeDoneView.as_view(
            template_name='accounts/password_change_done.html',
        ),
        name='password_change_done',
    ),

    # API endpoints
    path('api/candidate-signup/', api_views.api_candidate_signup_view, name='api_candidate_signup'),
    path('api/verify-email-otp/', api_views.api_verify_email_otp_view, name='api_verify_email_otp'),
    path('api/resend-email-otp/', api_views.api_resend_email_otp_view, name='api_resend_email_otp'),
    path('api/send-login-otp/', api_views.api_send_login_otp_view, name='api_send_login_otp'),
    path('api/verify-login-otp/', api_views.api_verify_login_otp_view, name='api_verify_login_otp'),

    # Dashboards
    path('student/dashboard/', dashboard_views.student_dashboard_view, name='student_dashboard'),
    path('trainer/dashboard/', dashboard_views.trainer_dashboard_view, name='trainer_dashboard'),
    path('admin/dashboard/', dashboard_views.admin_dashboard_view, name='admin_dashboard'),

    # Student Portfolio Builder & Public Shareable URL
    path('portfolio/builder/', views.portfolio_builder_view, name='portfolio_builder'),
    path('portfolio/<slug:slug>/', views.public_portfolio_view, name='public_portfolio'),

    # Student Learning Data Export & Admin Export Audit
    path('export-data/', views.export_learning_data_view, name='export_data'),
    path('export-data/download/<str:token>/', views.download_learning_data_view, name='download_learning_data'),
    path('admin/export-audit/', views.admin_export_audit_view, name='admin_export_audit'),
]
