import json
from decimal import Decimal
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import CourseCategory, Course, Module, Lesson
from enrollments.models import Enrollment
from progress.models import CourseProgress, LessonProgress
from .models import VideoAsset, VideoUploadSession


class VideoManagementAndPlaybackTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='trainer_vid@example.com',
            username='trainer_vid',
            password='Password123!',
            role=CustomUser.Role.TRAINER
        )
        self.student = CustomUser.objects.create_user(
            email='student_vid@example.com',
            username='student_vid',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.category = CourseCategory.objects.create(name='AI Engineering')
        self.course = Course.objects.create(
            title='Autonomous Agents',
            category=self.category,
            trainer=self.trainer,
            price=Decimal('5000.00'),
            is_published=True
        )
        self.module = Module.objects.create(course=self.course, title='Module 1', order=1)
        self.lesson = Lesson.objects.create(module=self.module, title='Lesson 1', duration_seconds=1800, is_published=True)

    def test_unauthorized_student_cannot_access_private_video(self):
        self.client.force_login(self.student)
        # Student not enrolled in course
        resp = self.client.get(reverse('videos:player', kwargs={'course_slug': self.course.slug, 'lesson_slug': self.lesson.slug}))
        self.assertEqual(resp.status_code, 302)  # Redirects with permission error

    def test_enrolled_student_can_access_video_player(self):
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        self.client.force_login(self.student)
        resp = self.client.get(reverse('videos:player', kwargs={'course_slug': self.course.slug, 'lesson_slug': self.lesson.slug}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Autonomous Agents')
        self.assertContains(resp, 'No video uploaded')
        self.assertNotContains(resp, 'kqtD5dpn9C8')

    def test_playback_progress_saving_and_completion_trigger(self):
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        self.client.force_login(self.student)

        # Ping progress at 50%
        resp = self.client.post(
            reverse('videos:update_progress'),
            data=json.dumps({'lesson_id': self.lesson.id, 'current_time': 900, 'duration': 1800}),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        lp = LessonProgress.objects.get(user=self.student, lesson=self.lesson)
        self.assertEqual(lp.last_playback_position, 900)
        self.assertFalse(lp.is_completed)

        # Ping progress at 95% (triggers completion)
        resp2 = self.client.post(
            reverse('videos:update_progress'),
            data=json.dumps({'lesson_id': self.lesson.id, 'current_time': 1750, 'duration': 1800}),
            content_type='application/json'
        )
        self.assertEqual(resp2.status_code, 200)
        lp.refresh_from_db()
        self.assertTrue(lp.is_completed)

        # Course progress dynamically recalculated to 100%
        cp = CourseProgress.objects.get(user=self.student, course=self.course)
        self.assertEqual(cp.completion_percentage, Decimal('100.00'))
        self.assertTrue(cp.is_completed)

    def test_trainer_upload_workflow_initiate_and_complete(self):
        self.client.force_login(self.trainer)

        # 1. Initiate upload
        init_resp = self.client.post(
            reverse('videos:initiate_upload'),
            data=json.dumps({
                'course_id': self.course.id,
                'module_id': self.module.id,
                'lesson_title': 'New Agent Swarm Lecture',
                'description': 'Building LangGraph multi-agent teams',
                'filename': 'lecture.mp4',
                'file_size': 50000000,
                'mime_type': 'video/mp4'
            }),
            content_type='application/json'
        )
        self.assertEqual(init_resp.status_code, 200)
        init_data = json.loads(init_resp.content)
        session_id = init_data['session_id']

        # 2. Complete upload
        comp_resp = self.client.post(
            reverse('videos:complete_upload'),
            data=json.dumps({
                'session_id': session_id,
                'duration_seconds': 2400,
                'publish_immediately': True
            }),
            content_type='application/json'
        )
        self.assertEqual(comp_resp.status_code, 200)
        comp_data = json.loads(comp_resp.content)
        self.assertEqual(comp_data['status'], 'success')

        # Verify video asset created and lesson published
        asset = VideoAsset.objects.get(id=comp_data['video_id'])
        self.assertEqual(asset.upload_status, VideoAsset.UploadStatus.READY)
        self.assertEqual(asset.lesson.duration_seconds, 2400)
        self.assertTrue(asset.lesson.is_published)

    def test_youtube_id_extractor(self):
        from .youtube_service import extract_youtube_id
        self.assertEqual(extract_youtube_id('https://www.youtube.com/watch?v=dQw4w9WgXcQ'), 'dQw4w9WgXcQ')
        self.assertEqual(extract_youtube_id('https://youtu.be/dQw4w9WgXcQ'), 'dQw4w9WgXcQ')
        self.assertEqual(extract_youtube_id('https://www.youtube.com/shorts/dQw4w9WgXcQ'), 'dQw4w9WgXcQ')
        self.assertEqual(extract_youtube_id('https://www.youtube.com/embed/dQw4w9WgXcQ'), 'dQw4w9WgXcQ')
        self.assertEqual(extract_youtube_id('dQw4w9WgXcQ'), 'dQw4w9WgXcQ')

    def test_trainer_attach_youtube_masterclass_workflow(self):
        self.client.force_login(self.trainer)
        resp = self.client.post(
            reverse('videos:attach_youtube'),
            data=json.dumps({
                'course_id': self.course.id,
                'module_id': self.module.id,
                'lesson_title': 'Deep Learning with PyTorch',
                'youtube_url': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
                'description': 'Master neural networks and tensors.',
                'publish_immediately': True
            }),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data['status'], 'success')
        self.assertEqual(data['youtube_video_id'], 'dQw4w9WgXcQ')

        # Verify database entities
        asset = VideoAsset.objects.get(id=data['video_id'])
        self.assertEqual(asset.video_source, VideoAsset.VideoSource.YOUTUBE)
        self.assertEqual(asset.youtube_video_id, 'dQw4w9WgXcQ')
        self.assertTrue(asset.is_youtube)
        self.assertEqual(asset.lesson.title, 'Deep Learning with PyTorch')
        self.assertTrue(asset.lesson.is_published)

    @override_settings(YOUTUBE_API_KEY='test-yt-api-key-001')
    def test_student_youtube_player_and_api_key_access(self):
        # Create a lesson with YouTube masterclass
        yt_lesson = Lesson.objects.create(
            module=self.module,
            title='AI Swarms Masterclass',
            duration_seconds=1800,
            is_published=True
        )
        VideoAsset.objects.create(
            lesson=yt_lesson,
            trainer=self.trainer,
            title=yt_lesson.title,
            video_source=VideoAsset.VideoSource.YOUTUBE,
            youtube_video_id='sal78ACtGTc',
            youtube_url='https://www.youtube.com/watch?v=sal78ACtGTc',
            upload_status=VideoAsset.UploadStatus.READY,
            publication_status=VideoAsset.PublicationStatus.PUBLISHED
        )

        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        self.client.force_login(self.student)

        resp = self.client.get(reverse('videos:player', kwargs={'course_slug': self.course.slug, 'lesson_slug': yt_lesson.slug}))
        self.assertEqual(resp.status_code, 200)

        content = resp.content.decode('utf-8')
        # Check YouTube iframe embed
        self.assertIn('https://www.youtube.com/embed/sal78ACtGTc', content)
        # Check configured YouTube Data API Key is visible for student consumption
        self.assertIn('test-yt-api-key-001', content)
        self.assertIn('YouTube Data API v3 Credentials', content)

    @override_settings(YOUTUBE_API_KEY='test-yt-api-key-001')
    def test_api_youtube_key_endpoint(self):
        self.client.force_login(self.student)
        resp = self.client.get(reverse('videos:youtube_key'))
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data['status'], 'success')
        self.assertEqual(data['api_key'], 'test-yt-api-key-001')
        self.assertEqual(data['provider'], 'Google YouTube Data API v3')

    def test_scorm_zip_validation_path_traversal_isolation_and_progress_tracking(self):
        import io
        import zipfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from videos.models import InteractiveContentPackage, InteractiveAttemptTracking

        # 1. Path traversal ZIP must be rejected
        bad_buf = io.BytesIO()
        with zipfile.ZipFile(bad_buf, 'w') as zf:
            zf.writestr('../escape.html', '<h1>bad</h1>')
            zf.writestr('imsmanifest.xml', '<manifest><resources><resource href="../escape.html"/></resources></manifest>')
        bad_zip = SimpleUploadedFile('bad.zip', bad_buf.getvalue(), content_type='application/zip')

        self.client.force_login(self.trainer)
        self.client.post(reverse('videos:manage_scorm'), {
            'course_id': self.course.id,
            'title': 'Malicious Pkg',
            'content_type': InteractiveContentPackage.ContentType.SCORM_12,
            'package_zip': bad_zip,
        })
        self.assertFalse(InteractiveContentPackage.objects.filter(title='Malicious Pkg').exists())

        # 2. Unsafe server script inside ZIP rejected
        script_buf = io.BytesIO()
        with zipfile.ZipFile(script_buf, 'w') as zf:
            zf.writestr('imsmanifest.xml', '<manifest><resources><resource href="index.html"/></resources></manifest>')
            zf.writestr('index.html', '<html><body>SCORM OK</body></html>')
            zf.writestr('shell.py', 'import os')
        script_zip = SimpleUploadedFile('script.zip', script_buf.getvalue(), content_type='application/zip')
        self.client.post(reverse('videos:manage_scorm'), {
            'course_id': self.course.id,
            'title': 'Script Pkg',
            'content_type': InteractiveContentPackage.ContentType.SCORM_12,
            'package_zip': script_zip,
        })
        self.assertFalse(InteractiveContentPackage.objects.filter(title='Script Pkg').exists())

        # 3. Valid SCORM 1.2 ZIP extracts cleanly, blocks non-enrolled student, tracks enrolled completion
        ok_buf = io.BytesIO()
        with zipfile.ZipFile(ok_buf, 'w') as zf:
            zf.writestr('imsmanifest.xml', '<manifest><metadata><schemaversion>1.2</schemaversion></metadata><resources><resource href="story.html"/></resources></manifest>')
            zf.writestr('story.html', '<!DOCTYPE html><html><body>Interactive Python Quiz</body></html>')
        ok_zip = SimpleUploadedFile('valid_scorm.zip', ok_buf.getvalue(), content_type='application/zip')

        self.client.post(reverse('videos:manage_scorm'), {
            'course_id': self.course.id,
            'module_id': self.module.id,
            'lesson_id': self.lesson.id,
            'title': 'Python Memory Interactive Lab',
            'content_type': InteractiveContentPackage.ContentType.SCORM_12,
            'package_zip': ok_zip,
        })
        pkg = InteractiveContentPackage.objects.get(title='Python Memory Interactive Lab')

        # Unenrolled student blocked
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('videos:scorm_player', kwargs={'package_id': pkg.id})).status_code, 302)
        self.assertEqual(self.client.get(reverse('videos:scorm_asset', kwargs={'package_id': pkg.id, 'asset_path': 'story.html'})).status_code, 403)

        # Enrolled student launches, loads isolated HTML content, and commits completion + score + suspend_data
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        self.assertEqual(self.client.get(reverse('videos:scorm_player', kwargs={'package_id': pkg.id})).status_code, 200)
        asset_resp = self.client.get(reverse('videos:scorm_asset', kwargs={'package_id': pkg.id, 'asset_path': 'story.html'}))
        self.assertEqual(asset_resp.status_code, 200)
        self.assertIn("default-src 'self'", asset_resp['Content-Security-Policy'])

        track_resp = self.client.post(
            reverse('videos:scorm_track', kwargs={'package_id': pkg.id}),
            data=json.dumps({
                'attempt_number': 1,
                'cmi_status': 'passed',
                'score_raw': 95,
                'suspend_data': 'slide=4',
                'add_seconds': 120,
            }),
            content_type='application/json',
        )
        self.assertEqual(track_resp.status_code, 200)
        att = InteractiveAttemptTracking.objects.get(package=pkg, student=self.student, attempt_number=1)
        self.assertEqual(att.cmi_status, 'passed')
        self.assertEqual(att.suspend_data, 'slide=4')
        self.assertTrue(LessonProgress.objects.filter(user=self.student, lesson=self.lesson, is_completed=True).exists())
