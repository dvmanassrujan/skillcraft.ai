import os
import json
import uuid
import urllib.parse
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseForbidden, Http404, FileResponse
from django.contrib import messages
from django.utils import timezone
from django.conf import settings

from .models import VideoAsset, VideoUploadSession, VideoThumbnail, InteractiveContentPackage, InteractiveAttemptTracking
from .services import CloudStorageService
from .scorm import ScormSecurityService, ScormSecurityError
from .youtube_service import fetch_youtube_video_details, extract_youtube_id
from courses.models import Course, Module, Lesson, ContentStatus
from courses.services import InstructorAccessService, DripContentService
from enrollments.models import Enrollment
from progress.models import LessonProgress, CourseProgress
from accounts.permissions import trainer_required, student_required


@trainer_required
def upload_lesson_video_view(request):
    """
    Dedicated Trainer Video Upload interface supporting YouTube Masterclasses and Cloud Storage.
    """
    if request.user.is_administrator:
        courses = Course.objects.all()
    else:
        courses = Course.objects.filter(trainer=request.user)

    is_cloud_ready = bool(getattr(settings, 'CLOUDFLARE_R2_ACCESS_KEY_ID', ''))
    context = {
        'courses': courses,
        'is_cloud_ready': is_cloud_ready,
    }
    return render(request, 'videos/upload.html', context)


@trainer_required
def get_course_modules_api(request, course_id):
    """AJAX endpoint to dynamically fetch modules for a selected course."""
    if request.user.is_administrator:
        course = get_object_or_404(Course, id=course_id)
    else:
        course = get_object_or_404(Course, id=course_id, trainer=request.user)

    modules = course.modules.values('id', 'title', 'order')
    return JsonResponse({'modules': list(modules)})


@trainer_required
def api_initiate_upload(request):
    """
    Initiates direct browser-to-cloud upload or local fallback.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    try:
        data = json.loads(request.body)
        course_id = data.get('course_id')
        module_id = data.get('module_id')
        lesson_title = data.get('lesson_title', '').strip()
        description = data.get('description', '').strip()
        filename = data.get('filename', 'video.mp4')
        file_size = int(data.get('file_size', 0))
        mime_type = data.get('mime_type', 'video/mp4')

        # Security check: Trainer must own the course
        if request.user.is_administrator:
            course = get_object_or_404(Course, id=course_id)
        else:
            course = get_object_or_404(Course, id=course_id, trainer=request.user)

        module = get_object_or_404(Module, id=module_id, course=course)

        # Unique storage key: courses/{course_id}/modules/{module_id}/{uuid}_{filename}
        storage_key = f"courses/{course.id}/modules/{module.id}/{uuid.uuid4().hex}_{filename}"

        # Create or update lesson
        order = module.lessons.count() + 1
        lesson = Lesson.objects.create(
            module=module,
            title=lesson_title,
            description=description,
            order=order,
            is_published=False  # starts as draft until video ready
        )

        # Initiate S3/R2 Multipart
        upload_id = CloudStorageService.initiate_multipart_upload(storage_key, mime_type)

        session = VideoUploadSession.objects.create(
            trainer=request.user,
            lesson=lesson,
            upload_id=upload_id,
            storage_key=storage_key,
            file_name=filename,
            file_size=file_size,
            mime_type=mime_type
        )

        # Generate presigned URL for direct single PUT or multipart parts
        presigned_upload_url = CloudStorageService.generate_presigned_upload_url(storage_key, mime_type)

        return JsonResponse({
            'status': 'success',
            'session_id': str(session.id),
            'lesson_id': lesson.id,
            'storage_key': storage_key,
            'upload_id': upload_id,
            'presigned_upload_url': presigned_upload_url,
            'is_cloud_direct': bool(presigned_upload_url),
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@trainer_required
def api_complete_upload(request):
    """
    Verifies completion of multipart upload and transitions VideoAsset to READY.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    try:
        data = json.loads(request.body)
        session_id = data.get('session_id')
        parts = data.get('parts', [])
        duration_seconds = int(data.get('duration_seconds', 1800))
        publish_immediately = data.get('publish_immediately', True)

        session = get_object_or_404(VideoUploadSession, id=session_id, trainer=request.user)

        # Complete multipart on S3/R2 if applicable
        if parts and not session.upload_id.startswith('mock_'):
            CloudStorageService.complete_multipart_upload(session.storage_key, session.upload_id, parts)

        session.is_completed = True
        session.save()

        # Create or update VideoAsset
        video_asset, _ = VideoAsset.objects.update_or_create(
            lesson=session.lesson,
            defaults={
                'trainer': request.user,
                'title': session.lesson.title,
                'description': session.lesson.description,
                'storage_object_key': session.storage_key,
                'duration_seconds': duration_seconds,
                'file_size_bytes': session.file_size,
                'mime_type': session.mime_type,
                'upload_status': VideoAsset.UploadStatus.READY,
                'publication_status': VideoAsset.PublicationStatus.PUBLISHED if publish_immediately else VideoAsset.PublicationStatus.DRAFT
            }
        )

        session.lesson.duration_seconds = duration_seconds
        session.lesson.is_published = publish_immediately
        session.lesson.save()

        return JsonResponse({
            'status': 'success',
            'message': 'Video successfully verified and attached to lesson!',
            'video_id': str(video_asset.id),
            'lesson_url': f"/videos/player/{session.lesson.module.course.slug}/{session.lesson.slug}/"
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@trainer_required
def api_youtube_preview(request):
    """
    GET /videos/api/youtube-preview/?url=...
    Fetches real-time video details and thumbnail via YouTube Data API v3 for trainer preview.
    """
    url = request.GET.get('url', '').strip()
    if not url:
        return JsonResponse({'status': 'error', 'message': 'YouTube URL or Video ID is required.'}, status=400)

    details = fetch_youtube_video_details(url)
    request_origin = f"{request.scheme}://{request.get_host()}"
    if details.get('video_id'):
        details['embed_url'] = f"https://www.youtube.com/embed/{details['video_id']}?enablejsapi=1&origin={urllib.parse.quote(request_origin, safe='')}&rel=0&modestbranding=1"
    return JsonResponse(details)


@trainer_required
def api_attach_youtube(request):
    """
    POST /videos/api/attach-youtube/
    Attaches a YouTube video as a course masterclass lesson.
    Automatically queries YouTube Data API v3 using the configured API key
    to populate video duration, high-res thumbnail, title, and description.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    try:
        data = json.loads(request.body)
        course_id = data.get('course_id')
        module_id = data.get('module_id')
        youtube_url = (data.get('youtube_url') or data.get('url') or '').strip()
        lesson_title = data.get('lesson_title', '').strip()
        description = data.get('description', '').strip()
        publish_immediately = data.get('publish_immediately', True)

        if not youtube_url:
            return JsonResponse({'status': 'error', 'message': 'Please provide a valid YouTube URL or Video ID.'}, status=400)

        # Trainer permission check
        if request.user.is_administrator:
            course = get_object_or_404(Course, id=course_id)
        else:
            course = get_object_or_404(Course, id=course_id, trainer=request.user)

        module = get_object_or_404(Module, id=module_id, course=course)

        # Query YouTube Data API v3
        yt_details = fetch_youtube_video_details(youtube_url)
        video_id = yt_details.get('video_id')
        if not video_id:
            return JsonResponse({'status': 'error', 'message': 'Could not parse a valid YouTube Video ID.'}, status=400)

        final_title = lesson_title or yt_details.get('title') or f"YouTube Masterclass: {video_id}"
        final_desc = description or yt_details.get('description') or ''
        duration_sec = int(data.get('duration_seconds') or yt_details.get('duration_seconds', 1800))

        order = module.lessons.count() + 1
        lesson = Lesson.objects.create(
            module=module,
            title=final_title,
            description=final_desc,
            order=order,
            duration_seconds=duration_sec,
            is_published=publish_immediately
        )

        video_asset, _ = VideoAsset.objects.update_or_create(
            lesson=lesson,
            defaults={
                'trainer': request.user,
                'title': final_title,
                'description': final_desc,
                'video_source': VideoAsset.VideoSource.YOUTUBE,
                'youtube_video_id': video_id,
                'youtube_url': f"https://www.youtube.com/watch?v={video_id}",
                'storage_object_key': f"youtube:{video_id}",
                'thumbnail_object_key': yt_details.get('thumbnail_url', ''),
                'duration_seconds': duration_sec,
                'upload_status': VideoAsset.UploadStatus.READY,
                'publication_status': VideoAsset.PublicationStatus.PUBLISHED if publish_immediately else VideoAsset.PublicationStatus.DRAFT
            }
        )

        return JsonResponse({
            'status': 'success',
            'message': f'YouTube video "{final_title}" successfully attached to module!',
            'video_id': str(video_asset.id),
            'youtube_video_id': video_id,
            'lesson_url': f"/videos/player/{course.slug}/{lesson.slug}/"
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@login_required
def api_youtube_key(request):
    """
    GET /videos/api/youtube-key/
    Returns the configured Google YouTube Data API key so students and client components can consume it.
    """
    key = getattr(settings, 'YOUTUBE_API_KEY', '')
    return JsonResponse({
        'status': 'success',
        'api_key': key,
        'provider': 'Google YouTube Data API v3',
        'endpoint': 'https://www.googleapis.com/youtube/v3/'
    })


@login_required
def lesson_player_view(request, course_slug, lesson_slug):
    """
    Secure student video player supporting YouTube embeds, YouTube Data API key access,
    and server-side authorization checks.
    """
    course = get_object_or_404(Course, slug=course_slug)
    lesson = get_object_or_404(Lesson, slug=lesson_slug, module__course=course)

    # Authorization & published status verification
    is_course_staff = request.user.is_administrator or (request.user.is_trainer and course.trainer == request.user)
    if (
        (not course.is_published or course.content_status != ContentStatus.PUBLISHED)
        and not is_course_staff
    ):
        messages.error(request, "This course is not currently published.")
        return redirect('courses:list')
    if (
        (not lesson.is_published or lesson.content_status != ContentStatus.PUBLISHED)
        and not is_course_staff
    ):
        messages.error(request, "This lesson is currently saved as a draft by the trainer.")
        return redirect('courses:detail', slug=course.slug)

    if (
        (not lesson.module.is_published or lesson.module.content_status != ContentStatus.PUBLISHED)
        and not is_course_staff
    ):
        messages.error(request, "This module is not currently published.")
        return redirect('courses:detail', slug=course.slug)

    has_access = False
    if is_course_staff:
        has_access = True
    elif lesson.is_free_preview:
        has_access = True
    else:
        has_access = Enrollment.objects.filter(user=request.user, course=course, is_active=True).exists()

    if not has_access:
        messages.error(request, "Enrollment required to access this recorded masterclass.")
        return redirect('courses:detail', slug=course.slug)

    from courses.services import DripContentService
    unlocked, unlock_at, lock_reason = DripContentService.is_lesson_unlocked(request.user, lesson)
    if not unlocked:
        messages.warning(request, f"Lesson locked: {lock_reason}")
        return redirect('courses:detail', slug=course.slug)

    # Retrieve or create student playback progress
    progress, _ = LessonProgress.objects.get_or_create(user=request.user, lesson=lesson)

    # Navigation: previous and next lessons
    all_lessons = list(
        Lesson.objects.filter(
            module__course=course,
            is_published=True,
            content_status=ContentStatus.PUBLISHED,
        ).order_by('module__order', 'order')
    )
    current_index = -1
    for idx, l in enumerate(all_lessons):
        if l.id == lesson.id:
            current_index = idx
            break

    prev_lesson = all_lessons[current_index - 1] if current_index > 0 else None
    next_lesson = all_lessons[current_index + 1] if current_index >= 0 and current_index < len(all_lessons) - 1 else None

    # Video Asset & Playback resolution
    video_asset = getattr(lesson, 'video_asset', None)
    is_youtube = False
    youtube_video_id = None
    youtube_embed_url = None
    playback_url = None
    youtube_api_key = getattr(settings, 'YOUTUBE_API_KEY', '')
    request_origin = f"{request.scheme}://{request.get_host()}"

    if video_asset and video_asset.upload_status == VideoAsset.UploadStatus.READY:
        if video_asset.is_youtube and video_asset.youtube_video_id:
            is_youtube = True
            youtube_video_id = video_asset.youtube_video_id
            youtube_embed_url = f"https://www.youtube.com/embed/{youtube_video_id}?enablejsapi=1&origin={urllib.parse.quote(request_origin, safe='')}&rel=0&modestbranding=1"
        else:
            playback_url = CloudStorageService.generate_signed_playback_url(video_asset.storage_object_key)
            if not playback_url and video_asset.local_file:
                playback_url = video_asset.local_file.url



    modules = course.modules.filter(
        is_published=True,
        content_status=ContentStatus.PUBLISHED,
    ).prefetch_related('lessons').all()

    context = {
        'course': course,
        'lesson': lesson,
        'video_asset': video_asset,
        'is_youtube': is_youtube,
        'youtube_video_id': youtube_video_id,
        'youtube_embed_url': youtube_embed_url,
        'youtube_api_key': youtube_api_key,
        'playback_url': playback_url,
        'progress': progress,
        'prev_lesson': prev_lesson,
        'next_lesson': next_lesson,
        'modules': modules,
    }
    return render(request, 'videos/player.html', context)


@login_required
def api_update_playback_progress(request):
    """
    Periodically called by the video player JavaScript to record playback progress.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    try:
        data = json.loads(request.body)
        lesson_id = data.get('lesson_id')
        current_time = int(data.get('current_time', 0))
        duration = int(data.get('duration', 0))

        lesson = get_object_or_404(Lesson, id=lesson_id)
        progress, _ = LessonProgress.objects.get_or_create(user=request.user, lesson=lesson)

        progress.last_playback_position = current_time
        if current_time > progress.watched_duration_seconds:
            progress.watched_duration_seconds = current_time

        is_completed_requested = data.get('is_completed', False)

        # If explicitly marked complete or watched >= 85% of duration, mark lesson complete
        if is_completed_requested or (duration > 0 and (current_time / duration) >= 0.85):
            if not progress.is_completed:
                progress.is_completed = True
                progress.completed_at = timezone.now()

        progress.save()

        # Recalculate overall course progress
        course_prog, _ = CourseProgress.objects.get_or_create(user=request.user, course=lesson.module.course)
        course_percentage = course_prog.recalculate()

        # Check if course certificate should be generated
        if course_prog.is_completed:
            from certificates.models import Certificate
            from accounts.email_utils import send_certificate_email
            cert_code = f"SC-{lesson.module.course.id}-{request.user.id}-{uuid.uuid4().hex[:6].upper()}"
            cert, created = Certificate.objects.get_or_create(
                user=request.user,
                course=lesson.module.course,
                defaults={'certificate_code': cert_code}
            )
            if created:
                send_certificate_email(request.user, lesson.module.course, cert)
                from core.automation import N8nAutomationService
                N8nAutomationService.emit(
                    'certificate.issued',
                    f'certificate_issued:{cert.certificate_code}',
                    {
                        'certificate_code': cert.certificate_code,
                        'course_id': lesson.module.course.id,
                        'course_title': lesson.module.course.title,
                        'student_email': request.user.email,
                        'student_name': request.user.get_full_name() or request.user.username,
                        'whatsapp_number': request.user.effective_whatsapp_number,
                    },
                )

        return JsonResponse({
            'status': 'success',
            'is_completed': progress.is_completed,
            'course_percentage': float(course_percentage)
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@trainer_required
def trainer_video_library_view(request):
    """
    Trainer video asset library view with analytics and management.
    """
    if request.user.is_administrator:
        videos = VideoAsset.objects.all().select_related('lesson', 'lesson__module', 'lesson__module__course', 'trainer')
    else:
        videos = VideoAsset.objects.filter(trainer=request.user).select_related('lesson', 'lesson__module', 'lesson__module__course')

    return render(request, 'videos/video_library.html', {'videos': videos})


@trainer_required
def delete_video_view(request, video_id):
    if request.method != 'POST':
        return redirect('videos:library')
    video = get_object_or_404(VideoAsset.objects.select_related('lesson__module__course'), id=video_id)
    course = video.lesson.module.course
    if not (
        request.user.is_administrator
        or video.trainer == request.user
        or InstructorAccessService.has_course_permission(request.user, course, permission='edit_content')
    ):
        messages.error(request, "You are not authorized to delete this video asset.")
        return redirect('videos:library')

    title = video.title
    if video.local_file:
        try:
            video.local_file.delete(save=False)
        except Exception:
            pass
    video.delete()
    messages.success(request, f"Video asset '{title}' deleted.")
    return redirect('videos:library')


@trainer_required
def manage_scorm_view(request):
    """Upload & validate SCORM 1.2/2004 ZIPs or H5P activities, toggle publish, and view learner analytics."""
    accessible = InstructorAccessService.accessible_courses_queryset(request.user).order_by('title')
    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'toggle_publish':
            pkg = get_object_or_404(InteractiveContentPackage, id=request.POST.get('package_id'))
            if InstructorAccessService.has_course_permission(request.user, pkg.course, permission='edit_content'):
                pkg.is_published = not pkg.is_published
                pkg.save(update_fields=['is_published'])
                messages.success(request, f"Updated '{pkg.title}' publication status.")
            return redirect('videos:manage_scorm')
        if action == 'delete_package':
            import shutil
            pkg = get_object_or_404(InteractiveContentPackage, id=request.POST.get('package_id'))
            if not InstructorAccessService.has_course_permission(request.user, pkg.course, permission='edit_content'):
                messages.error(request, "You are not authorized to delete this interactive package.")
                return redirect('videos:manage_scorm')
            if pkg.extracted_storage_prefix:
                media_root = os.path.realpath(str(settings.MEDIA_ROOT))
                target_dir = os.path.realpath(os.path.join(media_root, pkg.extracted_storage_prefix))
                if target_dir.startswith(media_root + os.sep):
                    shutil.rmtree(target_dir, ignore_errors=True)
            title = pkg.title
            pkg.delete()
            messages.success(request, f"Interactive package '{title}' deleted.")
            return redirect('videos:manage_scorm')

        course = get_object_or_404(Course, id=request.POST.get('course_id'))
        if not InstructorAccessService.has_course_permission(request.user, course, permission='edit_content'):
            messages.error(request, "You are not authorized to add interactive content to this course.")
            return redirect('videos:manage_scorm')

        title = request.POST.get('title', '').strip()[:220]
        content_type = request.POST.get('content_type', InteractiveContentPackage.ContentType.SCORM_12)
        module_id = request.POST.get('module_id') or None
        lesson_id = request.POST.get('lesson_id') or None
        max_attempts = int(request.POST.get('max_attempts', '0') or '0')
        mod = Module.objects.filter(id=module_id, course=course).first() if module_id else None
        les = Lesson.objects.filter(id=lesson_id, module__course=course).first() if lesson_id else None

        pkg_id = uuid.uuid4()
        try:
            if content_type == InteractiveContentPackage.ContentType.H5P_EMBED:
                h5p_url = ScormSecurityService.validate_h5p_url(request.POST.get('h5p_embed_url', ''))
                if not h5p_url:
                    raise ScormSecurityError("Provide a valid H5P embed URL.")
                pkg = InteractiveContentPackage.objects.create(
                    id=pkg_id,
                    course=course,
                    module=mod,
                    lesson=les,
                    uploaded_by=request.user,
                    title=title or 'H5P Interactive Activity',
                    content_type=content_type,
                    version='H5P',
                    h5p_embed_url=h5p_url,
                    max_attempts=max(0, max_attempts),
                    is_published=True,
                )
            else:
                zip_file = request.FILES.get('package_zip')
                if not zip_file:
                    raise ScormSecurityError("Please attach a valid SCORM .zip package.")
                extract_prefix = f"scorm_packages/{pkg_id}"
                target_dir = os.path.join(str(settings.MEDIA_ROOT), extract_prefix)
                meta = ScormSecurityService.validate_and_extract_zip(zip_file, target_dir)
                pkg = InteractiveContentPackage.objects.create(
                    id=pkg_id,
                    course=course,
                    module=mod,
                    lesson=les,
                    uploaded_by=request.user,
                    title=title or meta.get('title') or 'SCORM Interactive Module',
                    content_type=content_type,
                    version=meta.get('version', '1.2'),
                    extracted_storage_prefix=extract_prefix,
                    launch_file=meta.get('launch_file', 'index.html'),
                    manifest_metadata=meta,
                    max_attempts=max(0, max_attempts),
                    is_published=True,
                )
            messages.success(request, f"Interactive package '{pkg.title}' uploaded and validated!")
        except ScormSecurityError as exc:
            messages.error(request, f"Package rejected: {exc}")
        return redirect('videos:manage_scorm')

    packages = list(
        InteractiveContentPackage.objects.filter(course__in=accessible)
        .select_related('course', 'module', 'lesson')
        .prefetch_related('attempts')
    )
    package_rows = []
    for p in packages:
        attempts = list(p.attempts.all())
        scored = [float(a.score_raw) for a in attempts if a.score_raw is not None]
        completed = sum(1 for a in attempts if a.cmi_status in ('completed', 'passed'))
        package_rows.append({
            'package': p,
            'attempts_count': len(attempts),
            'completed_count': completed,
            'avg_score': round(sum(scored) / len(scored), 1) if scored else None,
            'total_minutes': round(sum(a.total_time_seconds for a in attempts) / 60, 1),
        })

    return render(request, 'videos/manage_scorm.html', {
        'courses': accessible,
        'package_rows': package_rows,
        'content_types': InteractiveContentPackage.ContentType.choices,
    })


def _can_access_interactive_package(request, pkg: InteractiveContentPackage) -> tuple[bool, str]:
    is_staff = InstructorAccessService.has_course_permission(request.user, pkg.course, permission='any')
    if is_staff:
        return True, ''
    if not pkg.is_published:
        return False, "This interactive activity is currently unpublished."
    enr = Enrollment.objects.filter(user=request.user, course=pkg.course, is_active=True).first()
    if not enr:
        return False, "Active course enrollment is required."
    if pkg.lesson:
        ok, _, reason = DripContentService.is_lesson_unlocked(request.user, pkg.lesson, enrollment=enr)
        if not ok:
            return False, reason
    elif pkg.module:
        ok, _, reason = DripContentService.is_module_unlocked(request.user, pkg.module, enrollment=enr)
        if not ok:
            return False, reason
    return True, ''


@login_required
def scorm_player_view(request, package_id):
    pkg = get_object_or_404(InteractiveContentPackage.objects.select_related('course', 'module', 'lesson'), id=package_id)
    allowed, reason = _can_access_interactive_package(request, pkg)
    if not allowed:
        messages.warning(request, reason)
        return redirect('courses:detail', slug=pkg.course.slug)

    latest_attempt = InteractiveAttemptTracking.objects.filter(package=pkg, student=request.user).order_by('-attempt_number').first()
    start_new = request.GET.get('new_attempt') == '1'
    if latest_attempt is None:
        attempt = InteractiveAttemptTracking.objects.create(package=pkg, student=request.user, attempt_number=1)
    elif start_new and (pkg.max_attempts == 0 or latest_attempt.attempt_number < pkg.max_attempts):
        attempt = InteractiveAttemptTracking.objects.create(
            package=pkg, student=request.user, attempt_number=latest_attempt.attempt_number + 1
        )
    else:
        attempt = latest_attempt

    launch_url = (
        pkg.h5p_embed_url
        if pkg.content_type == InteractiveContentPackage.ContentType.H5P_EMBED
        else f"/videos/scorm/{pkg.id}/content/{pkg.launch_file}"
    )

    return render(request, 'videos/scorm_player.html', {
        'package': pkg,
        'attempt': attempt,
        'launch_url': launch_url,
    })


@login_required
@xframe_options_sameorigin
def scorm_serve_asset_view(request, package_id, asset_path):
    """Serves extracted SCORM HTML/JS/CSS only to authorized users with strict path & CSP isolation."""
    import mimetypes
    pkg = get_object_or_404(InteractiveContentPackage.objects.select_related('course', 'module', 'lesson'), id=package_id)
    allowed, reason = _can_access_interactive_package(request, pkg)
    if not allowed:
        return HttpResponseForbidden(reason)

    try:
        clean_rel = ScormSecurityService.sanitize_relative_path(asset_path)
    except ScormSecurityError:
        raise Http404("Invalid asset path")

    base_dir = os.path.realpath(os.path.join(str(settings.MEDIA_ROOT), pkg.extracted_storage_prefix))
    full_path = os.path.realpath(os.path.join(base_dir, clean_rel))
    if not (full_path.startswith(base_dir + os.sep) and os.path.isfile(full_path)):
        raise Http404("SCORM asset not found")

    ctype, _ = mimetypes.guess_type(full_path)
    resp = FileResponse(open(full_path, 'rb'), content_type=ctype or 'application/octet-stream')
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Content-Security-Policy'] = "default-src 'self' 'unsafe-inline' data: blob:; object-src 'none';"
    return resp


@login_required
def api_scorm_track(request, package_id):
    """Receives SCORM 1.2 / 2004 or H5P runtime state commits (completion, score, suspend_data, time)."""
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    pkg = get_object_or_404(InteractiveContentPackage.objects.select_related('course', 'lesson'), id=package_id)
    allowed, reason = _can_access_interactive_package(request, pkg)
    if not allowed:
        return JsonResponse({'status': 'error', 'message': reason}, status=403)

    try:
        data = json.loads(request.body)
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    attempt_num = int(data.get('attempt_number') or 1)
    attempt, _ = InteractiveAttemptTracking.objects.get_or_create(
        package=pkg, student=request.user, attempt_number=attempt_num
    )

    cmi_status = str(data.get('cmi_status', attempt.cmi_status)).strip().lower()
    valid_statuses = {c[0] for c in InteractiveAttemptTracking.CmiStatus.choices}
    if cmi_status in valid_statuses:
        attempt.cmi_status = cmi_status
        if cmi_status in ('completed', 'passed') and not attempt.completed_at:
            attempt.completed_at = timezone.now()

    if data.get('score_raw') is not None and str(data.get('score_raw')).strip() != '':
        try:
            attempt.score_raw = Decimal(str(data['score_raw']))
        except Exception:
            pass
    if data.get('score_max') is not None and str(data.get('score_max')).strip() != '':
        try:
            attempt.score_max = Decimal(str(data['score_max']))
        except Exception:
            pass
    if 'suspend_data' in data:
        attempt.suspend_data = str(data['suspend_data'])[:16000]
    if 'add_seconds' in data:
        attempt.total_time_seconds += max(0, int(data.get('add_seconds') or 0))
    if isinstance(data.get('cmi_data'), dict):
        merged = dict(attempt.cmi_data or {})
        merged.update(data['cmi_data'])
        attempt.cmi_data = merged

    attempt.save()

    # Auto-sync completion to linked LessonProgress / CourseProgress cleanly
    if attempt.cmi_status in ('completed', 'passed') and pkg.lesson:
        lp, _ = LessonProgress.objects.get_or_create(user=request.user, lesson=pkg.lesson)
        if not lp.is_completed:
            lp.is_completed = True
            lp.completed_at = timezone.now()
            lp.save()
        cp, _ = CourseProgress.objects.get_or_create(user=request.user, course=pkg.course)
        cp.recalculate()

    return JsonResponse({
        'status': 'success',
        'cmi_status': attempt.cmi_status,
        'score_raw': float(attempt.score_raw) if attempt.score_raw is not None else None,
        'total_time_seconds': attempt.total_time_seconds,
    })
