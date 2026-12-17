from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('checkout/course/<slug:slug>/', views.checkout_course_view, name='checkout_course'),
    path('checkout/combo/', views.checkout_combo_view, name='checkout_combo'),
    path('api/verify/', views.verify_payment_api, name='verify_payment_api'),
    path('api/webhook/', views.razorpay_webhook_api, name='razorpay_webhook'),
    path('history/', views.payment_history_view, name='history'),
    path('resend-receipt/<uuid:order_id>/', views.resend_receipt_view, name='resend_receipt'),
    path('receipt/<uuid:order_id>/pdf/', views.download_receipt_pdf_view, name='download_receipt'),
    path('referrals/', views.referrals_view, name='referrals'),
    path('manage-coupons/', views.manage_coupons_view, name='manage_coupons'),
]
