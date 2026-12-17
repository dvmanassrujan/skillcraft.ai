import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings


class VideoAsset(models.Model):
    class VideoSource(models.TextChoices):
        YOUTUBE = 'YOUTUBE', 'YouTube'
        CLOUD_STORAGE = 'CLOUD_STORAGE', 'Cloud Storage (R2/S3)'
        LOCAL = 'LOCAL', 'Local File'

    class UploadStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        UPLOADING = 'UPLOADING', 'Uploading'
        PROCESSING = 'PROCESSING', 'Processing'
        READY = 'READY', 'Ready for Playback'
        FAILED = 'FAILED', 'Failed'

    class PublicationStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        PUBLISHED = 'PUBLISHED', 'Published'
        ARCHIVED = 'ARCHIVED', 'Archived'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lesson = models.OneToOneField('courses.Lesson', on_delete=models.CASCADE, related_name='video_asset')
    trainer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='uploaded_videos'
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    video_source = models.CharField(
        max_length=20,
        choices=VideoSource.choices,
        default=VideoSource.YOUTUBE
    )
    youtube_video_id = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="YouTube Video ID (e.g. dQw4w9WgXcQ)"
    )
    youtube_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
        help_text="Full YouTube video URL"
    )
    storage_object_key = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text="Key in Cloudflare R2 / S3, or relative media storage path"
    )
    thumbnail_object_key = models.CharField(max_length=500, blank=True, null=True)
    local_file = models.FileField(
        upload_to='video_vault/',
        blank=True,
        null=True,
        help_text="Fallback storage when cloud S3/R2 is not connected"
    )
    duration_seconds = models.PositiveIntegerField(default=0)
    file_size_bytes = models.BigIntegerField(default=0)
    mime_type = models.CharField(max_length=100, default='video/mp4')
    upload_status = models.CharField(
        max_length=20,
        choices=UploadStatus.choices,
        default=UploadStatus.PENDING
    )
    publication_status = models.CharField(
        max_length=20,
        choices=PublicationStatus.choices,
        default=PublicationStatus.PUBLISHED
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['storage_object_key']),
            models.Index(fields=['upload_status', 'publication_status']),
        ]

    def __str__(self):
        return f"Video: {self.title} ({self.get_upload_status_display()})"

    @property
    def is_youtube(self):
        return self.video_source == self.VideoSource.YOUTUBE or bool(self.youtube_video_id)

    @property
    def youtube_embed_url(self):
        if self.youtube_video_id:
            return f"https://www.youtube.com/embed/{self.youtube_video_id}?enablejsapi=1&rel=0&modestbranding=1"
        return ""

    @property
    def file_size_mb(self):
        return round(self.file_size_bytes / (1024 * 1024), 2)


class VideoUploadSession(models.Model):
    """
    Tracks browser-direct multipart uploads to Cloudflare R2 / S3.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    lesson = models.ForeignKey('courses.Lesson', on_delete=models.CASCADE, null=True, blank=True)
    upload_id = models.CharField(max_length=255, help_text="S3 Multipart UploadId")
    storage_key = models.CharField(max_length=500)
    file_name = models.CharField(max_length=255)
    file_size = models.BigIntegerField()
    mime_type = models.CharField(max_length=100, default='video/mp4')
    parts_count = models.PositiveIntegerField(default=1)
    is_completed = models.BooleanField(default=False)
    is_aborted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Session {self.id}: {self.file_name} by {self.trainer.email}"


class VideoThumbnail(models.Model):
    video = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='thumbnails')
    storage_key = models.CharField(max_length=500)
    image_file = models.ImageField(upload_to='video_thumbnails/', blank=True, null=True)
    is_primary = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Thumbnail for {self.video.title}"


class InteractiveContentPackage(models.Model):
    """SCORM 1.2 / SCORM 2004 ZIP packages and H5P-compatible interactive activities."""
    class ContentType(models.TextChoices):
        SCORM_12 = 'SCORM_12', 'SCORM 1.2 Package'
        SCORM_2004 = 'SCORM_2004', 'SCORM 2004 Package'
        H5P_EMBED = 'H5P_EMBED', 'H5P Interactive Activity'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='interactive_packages')
    module = models.ForeignKey('courses.Module', on_delete=models.SET_NULL, null=True, blank=True, related_name='interactive_packages')
    lesson = models.ForeignKey('courses.Lesson', on_delete=models.SET_NULL, null=True, blank=True, related_name='interactive_packages')
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='uploaded_interactive_packages'
    )
    title = models.CharField(max_length=220)
    description = models.TextField(blank=True)
    content_type = models.CharField(max_length=20, choices=ContentType.choices, default=ContentType.SCORM_12)
    version = models.CharField(max_length=40, blank=True, default='1.2')
    package_zip = models.FileField(upload_to='scorm_zips/', blank=True, null=True)
    extracted_storage_prefix = models.CharField(max_length=300, blank=True, default='')
    launch_file = models.CharField(max_length=300, blank=True, default='index.html')
    h5p_embed_url = models.URLField(max_length=500, blank=True, default='')
    manifest_metadata = models.JSONField(default=dict, blank=True)
    max_attempts = models.PositiveIntegerField(default=0, help_text="0 means unlimited learner attempts")
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.get_content_type_display()})"


class InteractiveAttemptTracking(models.Model):
    """SCORM CMI / H5P learner attempt state, score, suspend_data resume, and time tracking."""
    class CmiStatus(models.TextChoices):
        NOT_ATTEMPTED = 'not attempted', 'Not Attempted'
        INCOMPLETE = 'incomplete', 'Incomplete'
        COMPLETED = 'completed', 'Completed'
        PASSED = 'passed', 'Passed'
        FAILED = 'failed', 'Failed'

    package = models.ForeignKey(InteractiveContentPackage, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='interactive_attempts')
    attempt_number = models.PositiveIntegerField(default=1)
    cmi_status = models.CharField(max_length=25, choices=CmiStatus.choices, default=CmiStatus.NOT_ATTEMPTED)
    score_raw = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    score_max = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('100.00'))
    total_time_seconds = models.PositiveIntegerField(default=0)
    suspend_data = models.TextField(blank=True, default='')
    cmi_data = models.JSONField(default=dict, blank=True)
    last_accessed_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('package', 'student', 'attempt_number')
        ordering = ['-last_accessed_at']

    def __str__(self):
        return f"{self.student.email} -> {self.package.title} #{self.attempt_number} ({self.cmi_status})"
