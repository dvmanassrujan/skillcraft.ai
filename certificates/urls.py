from django.urls import path
from . import views

app_name = 'certificates'

urlpatterns = [
    path('my-certificates/', views.my_certificates_view, name='list'),
    path('issue/<uuid:course_id>/', views.issue_certificate_view, name='issue'),
    path('verify/<str:code>/', views.verify_certificate_view, name='verify'),
    path('download/<str:code>/', views.download_certificate_pdf_view, name='download'),
    path('manage/', views.manage_certificates_view, name='manage'),
]
