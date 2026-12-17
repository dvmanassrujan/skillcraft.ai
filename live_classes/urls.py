from django.urls import path
from . import views

app_name = 'live_classes'

urlpatterns = [
    path('', views.live_classes_list_view, name='list'),
    path('schedule/', views.schedule_live_class_view, name='schedule'),
    path('reschedule/<int:class_id>/', views.reschedule_live_class_view, name='reschedule'),
    path('join/<int:class_id>/', views.join_live_class_view, name='join'),
    path('cancel/<int:class_id>/', views.cancel_live_class_view, name='cancel'),
    path('delete/<int:class_id>/', views.delete_live_class_view, name='delete'),
    path('remind/<int:class_id>/', views.send_class_reminder_view, name='remind'),
    path('recording/<int:class_id>/', views.update_live_class_recording_view, name='update_recording'),
    path('attendance/<int:class_id>/', views.mark_attendance_view, name='mark_attendance'),
    path('attendance-report/', views.attendance_report_view, name='attendance_report'),
    path('demo/', views.book_demo_view, name='book_demo'),
    path('manage-demos/', views.manage_demos_view, name='manage_demos'),
    path('admin/integrations/', views.manage_meeting_integrations_view, name='manage_integrations'),
    path('calendar.ics', views.live_classes_ics_feed_view, name='ics_feed'),
    path('api/webhook/<str:provider>/', views.meeting_provider_webhook_api, name='provider_webhook'),
]
