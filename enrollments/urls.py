from django.urls import path
from . import views

app_name = 'enrollments'

urlpatterns = [
    path('my-courses/', views.my_courses_view, name='my_courses'),
    path('waitlist/<slug:slug>/join/', views.join_waitlist_view, name='join_waitlist'),
    path('waitlist/<int:entry_id>/accept/', views.accept_waitlist_offer_view, name='accept_waitlist_offer'),
    path('waitlist/<int:entry_id>/decline/', views.decline_waitlist_offer_view, name='decline_waitlist_offer'),
    path('admin/complimentary/', views.complimentary_enrollment_view, name='complimentary_enrollment'),
    path('admin/waitlists/', views.manage_waitlists_view, name='manage_waitlists'),
]
