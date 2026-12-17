from django.contrib import admin
from .models import VideoAsset, InteractiveContentPackage, InteractiveAttemptTracking


@admin.register(VideoAsset)
class VideoAssetAdmin(admin.ModelAdmin):
    list_display = ('title', 'lesson', 'video_source', 'upload_status', 'publication_status', 'created_at')
    list_filter = ('video_source', 'upload_status', 'publication_status')


@admin.register(InteractiveContentPackage)
class InteractiveContentPackageAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'content_type', 'version', 'is_published', 'created_at')
    list_filter = ('content_type', 'is_published', 'course')


@admin.register(InteractiveAttemptTracking)
class InteractiveAttemptTrackingAdmin(admin.ModelAdmin):
    list_display = ('package', 'student', 'attempt_number', 'cmi_status', 'score_raw', 'total_time_seconds', 'last_accessed_at')
    list_filter = ('cmi_status',)
