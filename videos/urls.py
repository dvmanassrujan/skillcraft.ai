from django.urls import path
from . import views

app_name = 'videos'

urlpatterns = [
    path('upload/', views.upload_lesson_video_view, name='upload'),
    path('library/', views.trainer_video_library_view, name='library'),
    path('delete/<uuid:video_id>/', views.delete_video_view, name='delete_video'),
    path('api/course-modules/<int:course_id>/', views.get_course_modules_api, name='course_modules_api'),
    path('api/initiate-upload/', views.api_initiate_upload, name='initiate_upload'),
    path('api/complete-upload/', views.api_complete_upload, name='complete_upload'),
    path('api/youtube-preview/', views.api_youtube_preview, name='youtube_preview'),
    path('api/attach-youtube/', views.api_attach_youtube, name='attach_youtube'),
    path('api/youtube-key/', views.api_youtube_key, name='youtube_key'),
    path('api/progress/', views.api_update_playback_progress, name='update_progress'),
    path('player/<slug:course_slug>/<slug:lesson_slug>/', views.lesson_player_view, name='player'),
    path('scorm/manage/', views.manage_scorm_view, name='manage_scorm'),
    path('scorm/<uuid:package_id>/play/', views.scorm_player_view, name='scorm_player'),
    path('scorm/<uuid:package_id>/content/<path:asset_path>', views.scorm_serve_asset_view, name='scorm_asset'),
    path('scorm/<uuid:package_id>/api/track/', views.api_scorm_track, name='scorm_track'),
]
