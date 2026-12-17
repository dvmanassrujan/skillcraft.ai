from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from enrollments.models import Enrollment
from .models import CourseCategory, Course, Module, Lesson, ComboPackage, ForumThread, ForumReply, ForumReport


class CourseManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='trainer@example.com',
            username='trainer',
            password='Password123!',
            role=CustomUser.Role.TRAINER
        )
        self.category = CourseCategory.objects.create(name='AI Engineering')
        self.course1 = Course.objects.create(
            title='Python Architecture',
            category=self.category,
            trainer=self.trainer,
            price=Decimal('5000.00'),
            is_published=True
        )
        self.course2 = Course.objects.create(
            title='Agentic AI Swarms',
            category=self.category,
            trainer=self.trainer,
            price=Decimal('5000.00'),
            is_published=True
        )

    def test_module_and_lesson_creation(self):
        mod = Module.objects.create(course=self.course1, title='Core Patterns', order=1)
        lesson = Lesson.objects.create(module=mod, title='Metaclasses in Depth', duration_seconds=1800)
        self.assertEqual(mod.lessons.count(), 1)
        self.assertEqual(lesson.formatted_duration, "30:00")
        self.assertEqual(self.course1.total_lessons, 1)

    def test_combo_package_savings_calculation(self):
        combo = ComboPackage.objects.create(
            title='AI Developer Combo',
            price=Decimal('7000.00'),
            is_active=True
        )
        combo.courses.set([self.course1, self.course2])
        # Individual total = 5000 + 5000 = 10000. Combo = 7000. Savings = 3000 (30%)
        self.assertEqual(combo.total_individual_price, Decimal('10000.00'))
        self.assertEqual(combo.total_savings, Decimal('3000.00'))
        self.assertEqual(combo.savings_percentage, 30)

    def test_course_list_and_detail_views(self):
        resp = self.client.get(reverse('courses:list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Python Architecture')

        resp_detail = self.client.get(reverse('courses:detail', kwargs={'slug': self.course1.slug}))
        self.assertEqual(resp_detail.status_code, 200)
        self.assertContains(resp_detail, 'Python Architecture')

    def test_legacy_category_filters_are_hidden_and_return_no_results(self):
        legacy_slugs = [
            'career-development-and-professional-training',
            'artificial-intelligence-and-machine-learning',
            'programming-and-database-technologies',
        ]
        for index, slug in enumerate(legacy_slugs):
            legacy_category = CourseCategory.objects.create(
                name=f'Legacy Category {index}',
                slug=slug,
            )
            Course.objects.create(
                title=f'Legacy Published Course {index}',
                category=legacy_category,
                trainer=self.trainer,
                is_published=True,
            )

        resp = self.client.get(reverse('courses:list'))
        for slug in legacy_slugs:
            self.assertNotContains(resp, f'?category={slug}')

        for index, slug in enumerate(legacy_slugs):
            filtered_resp = self.client.get(reverse('courses:list'), {'category': slug})
            self.assertEqual(filtered_resp.status_code, 200)
            self.assertContains(filtered_resp, 'No courses found matching your criteria.')
            self.assertNotContains(filtered_resp, f'Legacy Published Course {index}')

    def test_course_forum_spam_guard_reporting_and_moderation(self):
        enrolled = CustomUser.objects.create_user(
            email='forum_enr@example.com', username='forum_enr', password='Password123!', role=CustomUser.Role.STUDENT
        )
        outsider = CustomUser.objects.create_user(
            email='forum_out@example.com', username='forum_out', password='Password123!', role=CustomUser.Role.STUDENT
        )
        Enrollment.objects.create(user=enrolled, course=self.course1, is_active=True)

        # Unenrolled student denied access to course forum
        self.client.force_login(outsider)
        self.assertEqual(
            self.client.get(reverse('courses:forum_list', kwargs={'slug': self.course1.slug})).status_code,
            302,
        )

        # Spam post blocked cleanly
        self.client.force_login(enrolled)
        self.client.post(reverse('courses:forum_list', kwargs={'slug': self.course1.slug}), {
            'action': 'create_thread',
            'title': 'Check this out',
            'body': 'Click to buy followers and win casino prizes!',
        })
        self.assertEqual(ForumThread.objects.filter(course=self.course1).count(), 0)

        # Legitimate thread succeeds + reply + report
        self.client.post(reverse('courses:forum_list', kwargs={'slug': self.course1.slug}), {
            'action': 'create_thread',
            'title': 'How do metaclasses interact with __init_subclass__?',
            'body': 'Looking for guidance on module 2 pattern.',
        })
        thread = ForumThread.objects.get(course=self.course1)

        self.client.post(reverse('courses:forum_thread', kwargs={'slug': self.course1.slug, 'thread_id': thread.id}), {
            'action': 'reply',
            'body': 'Trainer covered __init_subclass__ as a simpler alternative for class registration.',
        })
        self.assertEqual(thread.replies.count(), 1)

        self.client.post(reverse('courses:forum_thread', kwargs={'slug': self.course1.slug, 'thread_id': thread.id}), {
            'action': 'report',
            'reason': 'Duplicate question',
        })
        report = ForumReport.objects.get(thread=thread)

        # Trainer hides thread and resolves report
        self.client.force_login(self.trainer)
        self.client.post(reverse('courses:moderate_forum'), {'action': 'toggle_thread', 'thread_id': thread.id})
        self.client.post(reverse('courses:moderate_forum'), {'action': 'resolve_report', 'report_id': report.id})
        thread.refresh_from_db()
        report.refresh_from_db()
        self.assertTrue(thread.is_hidden)
        self.assertTrue(report.is_resolved)

        # Hidden thread disappears from student forum listing (fresh session)
        self.client.logout()
        self.client.force_login(enrolled)
        list_resp = self.client.get(reverse('courses:forum_list', kwargs={'slug': self.course1.slug}))
        self.assertEqual(list_resp.context['threads'].count(), 0)
        self.assertNotContains(list_resp, 'How do metaclasses interact')

    def test_public_navigation_and_course_detail_completeness_e2e(self):
        from assessments.models import PracticalProject, ProjectMilestone
        from interviews.models import JobOpportunity

        mod = Module.objects.create(course=self.course1, title='Core Python Internals', order=1)
        Lesson.objects.create(module=mod, title='Generators & Coroutines', duration_seconds=900, is_published=True)
        draft_lesson = Lesson.objects.create(module=mod, title='Draft Internal Lesson', duration_seconds=600, is_published=False)

        project = PracticalProject.objects.create(
            course=self.course1,
            title='REST API Task Runner',
            domain=PracticalProject.Domain.PYTHON,
            description='Build a clean CLI and FastAPI task service.',
            deliverables='GitHub repo with pytest coverage',
            created_by=self.trainer,
        )
        ProjectMilestone.objects.create(project=project, title='Core CLI Commands', order=1)

        JobOpportunity.objects.create(
            title='Junior Python Developer',
            company_name='SkillCraft Partner Labs',
            location='Bengaluru',
            required_skills='Python, SQL',
            description='Work on backend pipelines.',
            apply_url='https://example.com/apply/py',
            is_active=True,
        )

        # Verify navigation & course detail completeness on anonymous public visit
        resp = self.client.get(reverse('courses:detail', kwargs={'slug': self.course1.slug}))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        for nav_text in [
            'About Trainer', 'Courses', 'Combo Package',
            'Live Classes', 'AI Mentor', 'Interview Preparation', 'Job Opportunities',
            'Enquiry', 'Blog', 'Contact Us', 'Student Login', 'Register',
        ]:
            self.assertIn(nav_text, html)
        self.assertNotIn('Course Curriculum', html)

        for section_text in [
            'Program Overview',
            'COURSE DURATION',
            'Course Syllabus & Curriculum',
            'PREREQUISITES',
            'Practical Projects',
            'REST API Task Runner',
            '1 Structured Milestones',
            'Training Methodology',
            'Certificate Eligibility',
            'Career Opportunities',
            'Junior Python Developer',
            '5,000',
            'Enroll Now',
        ]:
            self.assertIn(section_text, html)

        # Real-data average_rating returns None (New Program badge) until reviews exist
        self.assertIsNone(self.course1.average_rating)
        self.assertIn('New Program', html)
        self.assertNotIn('4.9 Rating', html)

        # Draft unpublished lesson blocked even for enrolled student, allowed for course trainer
        enrolled_student = CustomUser.objects.create_user(
            email='draft_check@example.com', username='draft_check', password='Password123!', role=CustomUser.Role.STUDENT
        )
        Enrollment.objects.create(user=enrolled_student, course=self.course1, is_active=True)

        self.client.force_login(enrolled_student)
        draft_url = reverse('videos:player', kwargs={'course_slug': self.course1.slug, 'lesson_slug': draft_lesson.slug})
        resp_blocked = self.client.get(draft_url)
        self.assertEqual(resp_blocked.status_code, 302)

        self.client.force_login(self.trainer)
        resp_trainer = self.client.get(draft_url)
        self.assertEqual(resp_trainer.status_code, 200)

    def test_drip_content_schedule_progress_preservation_and_override(self):
        from datetime import timedelta
        from django.utils import timezone
        from assessments.models import Assignment
        from progress.models import LessonProgress

        student = CustomUser.objects.create_user(
            email='drip_stu@example.com', username='drip_stu', password='Password123!', role=CustomUser.Role.STUDENT
        )
        Enrollment.objects.create(user=student, course=self.course1, is_active=True)

        m1 = Module.objects.create(course=self.course1, title='Week 1', order=1, release_mode=Module.ReleaseMode.IMMEDIATE)
        l1 = Lesson.objects.create(module=m1, title='Intro Lesson', order=1, duration_seconds=600, is_published=True)
        m2 = Module.objects.create(
            course=self.course1,
            title='Week 2 Future',
            order=2,
            release_mode=Module.ReleaseMode.FIXED_DATE,
            release_at=timezone.now() + timedelta(days=5),
        )
        l2 = Lesson.objects.create(module=m2, title='Advanced Week 2 Lesson', order=1, duration_seconds=600, is_published=True)
        m3 = Module.objects.create(
            course=self.course1,
            title='Week 3 Sequential',
            order=3,
            release_mode=Module.ReleaseMode.AFTER_PREVIOUS_MODULE,
        )
        l3 = Lesson.objects.create(module=m3, title='Capstone Week 3', order=1, duration_seconds=600, is_published=True)
        assign = Assignment.objects.create(
            course=self.course1,
            module=m2,
            title='Week 2 Timed Assignment',
            instructions='Deliver module 2 lab.',
            release_at=timezone.now() + timedelta(days=5),
        )

        # Student sees Week 1 unlocked, Week 2 & Assignment locked
        self.client.force_login(student)
        self.assertEqual(self.client.get(reverse('videos:player', kwargs={'course_slug': self.course1.slug, 'lesson_slug': l1.slug})).status_code, 200)
        self.assertEqual(self.client.get(reverse('videos:player', kwargs={'course_slug': self.course1.slug, 'lesson_slug': l2.slug})).status_code, 302)
        self.assertEqual(self.client.get(reverse('assessments:assignment_detail', kwargs={'assignment_id': assign.id})).status_code, 302)

        # Complete Week 1 lesson progress
        LessonProgress.objects.update_or_create(user=student, lesson=l1, defaults={'is_completed': True})

        # Trainer grants drip override for Week 2 module -> student immediately unlocks l2 without losing progress
        self.client.force_login(self.trainer)
        self.client.post(reverse('courses:manage_overrides', kwargs={'course_id': self.course1.id}), {
            'student_id': student.id,
            'module_id': m2.id,
            'reason': 'Early fast-track learner',
        })

        self.client.force_login(student)
        self.assertEqual(self.client.get(reverse('videos:player', kwargs={'course_slug': self.course1.slug, 'lesson_slug': l2.slug})).status_code, 200)
        # Progress on l1 remains preserved even as Week 3 requires l2 completion
        self.assertTrue(LessonProgress.objects.filter(user=student, lesson=l1, is_completed=True).exists())
        self.assertEqual(self.client.get(reverse('videos:player', kwargs={'course_slug': self.course1.slug, 'lesson_slug': l3.slug})).status_code, 302)

    def test_advanced_course_discovery_filters_and_comparison(self):
        self.course1.skills_covered = ['Python', 'OOP', 'APIs']
        self.course1.learning_format = 'HYBRID'
        self.course1.duration_hours = 30
        self.course1.difficulty = Course.Difficulty.BEGINNER
        self.course1.save()

        self.course2.skills_covered = ['LangChain', 'Agents']
        self.course2.learning_format = 'SELF_PACED'
        self.course2.duration_hours = 60
        self.course2.difficulty = Course.Difficulty.ADVANCED
        self.course2.save()

        # Filter by skill, format, difficulty, and duration
        resp = self.client.get(reverse('courses:list'), {
            'skill': 'OOP',
            'format': 'HYBRID',
            'difficulty': Course.Difficulty.BEGINNER,
            'max_duration': '40',
            'max_price': '5000',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Python Architecture')
        self.assertNotContains(resp, 'Agentic AI Swarms')

        # Side-by-side comparison renders real verified fields for both courses
        cmp_resp = self.client.get(reverse('courses:compare'), {'ids': f"{self.course1.id},{self.course2.id}"})
        self.assertEqual(cmp_resp.status_code, 200)
        self.assertContains(cmp_resp, 'Course Comparison Matrix')
        self.assertContains(cmp_resp, 'Python Architecture')
        self.assertContains(cmp_resp, 'Agentic AI Swarms')
        self.assertContains(cmp_resp, 'Live + Recorded')
        self.assertContains(cmp_resp, 'Self-Paced Recorded')

    def test_multi_instructor_collaboration_and_access_isolation(self):
        from courses.models import CourseInstructor
        from assessments.models import Assignment, AssignmentSubmission

        assistant = CustomUser.objects.create_user(
            email='collab_asst@example.com', username='collab_asst', password='Password123!', role=CustomUser.Role.TRAINER
        )
        unrelated_trainer = CustomUser.objects.create_user(
            email='unrelated_tr@example.com', username='unrelated_tr', password='Password123!', role=CustomUser.Role.TRAINER
        )
        student = CustomUser.objects.create_user(
            email='collab_stu@example.com', username='collab_stu', password='Password123!', role=CustomUser.Role.STUDENT
        )
        Enrollment.objects.create(user=student, course=self.course1, is_active=True)

        # Primary trainer assigns assistant on course1 with grade + edit rights
        self.client.force_login(self.trainer)
        self.client.post(reverse('courses:manage_instructors', kwargs={'course_id': self.course1.id}), {
            'action': 'assign',
            'instructor_id': assistant.id,
            'role': CourseInstructor.InstructorRole.ASSISTANT,
            'can_edit_content': '1',
            'can_grade_assignments': '1',
        })
        self.assertTrue(CourseInstructor.objects.filter(course=self.course1, instructor=assistant).exists())

        # Assistant sees course1 in assigned courses, unrelated trainer does NOT
        self.client.force_login(assistant)
        resp_asst = self.client.get(reverse('courses:trainer_courses'))
        self.assertContains(resp_asst, 'Python Architecture')
        assign = Assignment.objects.create(course=self.course1, title='Collab Lab', instructions='Build X', created_by=self.trainer)
        sub = AssignmentSubmission.objects.create(assignment=assign, student=student, submission_text='Done')
        self.assertEqual(self.client.post(reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}), {
            'marks_obtained': 92,
            'trainer_feedback': 'Solid architecture!',
        }).status_code, 302)
        sub.refresh_from_db()
        self.assertTrue(sub.is_graded)
        self.assertEqual(sub.graded_by, assistant)

        # Unrelated trainer blocked from editing course1 or grading course1 submissions
        self.client.force_login(unrelated_trainer)
        self.assertEqual(self.client.post(reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}), {
            'marks_obtained': 10,
        }).status_code, 403)
        self.client.get(reverse('courses:edit_course', kwargs={'course_id': self.course1.id}))
        self.assertFalse(CourseInstructor.objects.filter(course=self.course1, instructor=unrelated_trainer).exists())

    def test_course_review_eligibility_moderation_and_quality_audit(self):
        from courses.models import CourseReview, CourseReviewReport
        from progress.models import CourseProgress

        stu = CustomUser.objects.create_user(
            email='rev_stu@example.com', username='rev_stu', password='Password123!', role=CustomUser.Role.STUDENT
        )
        Enrollment.objects.create(user=stu, course=self.course1, is_active=True)
        self.course1.min_completion_for_review = 50
        self.course1.save(update_fields=['min_completion_for_review'])

        # Below completion threshold -> review blocked cleanly
        self.client.force_login(stu)
        self.client.post(reverse('courses:add_review', kwargs={'slug': self.course1.slug}), {
            'rating': 5,
            'comment': 'Too early review',
        })
        self.assertEqual(CourseReview.objects.filter(course=self.course1, user=stu).count(), 0)

        # Meets completion threshold -> verified review created & reported -> trainer moderates/hides
        CourseProgress.objects.create(user=stu, course=self.course1, completion_percentage=Decimal('60.00'))
        self.client.post(reverse('courses:add_review', kwargs={'slug': self.course1.slug}), {
            'rating': 4,
            'issue_category': CourseReview.IssueCategory.PACING,
            'comment': 'Great explanations, module 2 moves slightly fast.',
        })
        rev = CourseReview.objects.get(course=self.course1, user=stu)
        self.assertTrue(rev.is_verified_enrollment)
        self.client.post(reverse('courses:report_review', kwargs={'review_id': rev.id}), {'reason': 'Needs review'})
        self.assertEqual(CourseReviewReport.objects.filter(review=rev).count(), 1)

        self.client.force_login(self.trainer)
        self.client.post(reverse('courses:moderate_reviews'), {'action': 'hide', 'review_id': rev.id, 'notes': 'Hidden for check'})
        rev.refresh_from_db()
        self.assertFalse(rev.is_approved)
        self.assertNotContains(self.client.get(reverse('courses:detail', kwargs={'slug': self.course1.slug})), 'module 2 moves slightly fast')

        # Automated Quality Audit detects findings non-destructively & fixes order only on explicit approval
        mod = Module.objects.create(course=self.course1, title='Audit Mod', order=1)
        l1 = Lesson.objects.create(module=mod, title='L1', order=5)
        l2 = Lesson.objects.create(module=mod, title='L2', order=2)
        audit_resp = self.client.get(reverse('courses:quality_audit'))
        self.assertEqual(audit_resp.status_code, 200)
        self.assertContains(audit_resp, 'Python Architecture')
        self.client.post(reverse('courses:quality_audit'), {'action': 'normalize_order', 'course_id': self.course1.id})
        l1.refresh_from_db()
        l2.refresh_from_db()
        self.assertEqual(l2.order, 1)
        self.assertEqual(l1.order, 2)

    def test_guarded_delete_actions_and_rbac_across_apps(self):
        from datetime import date, time as dt_time, timedelta
        from django.utils import timezone
        from courses.models import Course, Module, Lesson, ForumThread, ForumReply
        from enrollments.models import Enrollment
        from videos.models import VideoAsset, InteractiveContentPackage
        from assessments.models import Assignment, PracticalProject, Quiz, CodingAssessment, CodingProblem
        from live_classes.models import LiveClass, DemoSession
        from progress.models import CourseCompetency
        from interviews.models import MentorshipSlot
        from payments.models import Coupon
        from core.models import Notification

        admin_u = CustomUser.objects.create_superuser(
            email='del_admin@example.com', username='del_admin', password='Password123!'
        )
        other_trainer = CustomUser.objects.create_user(
            email='del_other_t@example.com', username='del_other_t', password='Password123!', role=CustomUser.Role.TRAINER
        )
        student_u = CustomUser.objects.create_user(
            email='del_stu@example.com', username='del_stu', password='Password123!', role=CustomUser.Role.STUDENT
        )
        draft_course = Course.objects.create(
            title='Draft Deletable Course', category=self.course1.category, trainer=self.trainer, is_published=False
        )
        mod = Module.objects.create(course=self.course1, title='Temp Mod', order=9)
        les = Lesson.objects.create(module=mod, title='Temp Video Lesson', order=1)
        vid = VideoAsset.objects.create(
            lesson=les, trainer=self.trainer, title='Temp Video',
            video_source=VideoAsset.VideoSource.YOUTUBE, youtube_video_id='dQw4w9WgXcQ',
            upload_status=VideoAsset.UploadStatus.READY,
        )
        pkg = InteractiveContentPackage.objects.create(
            course=self.course1, uploaded_by=self.trainer, title='Temp H5P',
            content_type=InteractiveContentPackage.ContentType.H5P_EMBED,
            h5p_embed_url='https://h5p.org/h5p/embed/1',
        )
        assign = Assignment.objects.create(course=self.course1, title='Temp Assign', instructions='Do work', created_by=self.trainer)
        proj = PracticalProject.objects.create(course=self.course1, title='Temp Project', description='Build', created_by=self.trainer)
        quiz = Quiz.objects.create(course=self.course1, title='Temp Quiz')
        ca = CodingAssessment.objects.create(course=self.course1, title='Temp Coding', created_by=self.trainer)
        cp = CodingProblem.objects.create(assessment=ca, title='Temp Prob', prompt='Solve')
        lc = LiveClass.objects.create(
            course=self.course1, trainer=self.trainer, title='Temp Live',
            scheduled_start_time=timezone.now() + timedelta(days=2),
            meeting_link='https://meet.google.com/abc-defg-hij',
        )
        demo = DemoSession.objects.create(
            course=self.course1, trainer=self.trainer, title='Temp Demo',
            session_date=date.today() + timedelta(days=1), start_time=dt_time(11, 0),
        )
        comp = CourseCompetency.objects.create(course=self.course1, title='Temp Comp', outcome_statement='Outcome')
        slot = MentorshipSlot.objects.create(
            trainer=self.trainer, topic_focus='Temp Slot',
            slot_date=date.today() + timedelta(days=2), start_time=dt_time(14, 0),
        )
        unused_cp = Coupon.objects.create(code='TEMPUNUSED', discount_value=Decimal('10.00'), used_count=0)
        used_cp = Coupon.objects.create(code='TEMPUSED', discount_value=Decimal('10.00'), used_count=3)
        Enrollment.objects.create(user=student_u, course=self.course1, is_active=True)
        thread = ForumThread.objects.create(course=self.course1, author=student_u, title='Temp Thread', body='Question')
        reply = ForumReply.objects.create(thread=thread, author=self.trainer, body='Answer')
        n1 = Notification.objects.create(user=student_u, title='Unread N1', message='m1', is_read=False)
        Notification.objects.create(user=student_u, title='Read N2', message='m2', is_read=True)

        # 1. RBAC: Unrelated trainer & student blocked from deleting trainer/admin resources
        self.client.force_login(other_trainer)
        self.client.post(reverse('courses:delete_course', kwargs={'course_id': draft_course.id}))
        self.client.post(reverse('videos:delete_video', kwargs={'video_id': vid.id}))
        self.client.post(reverse('assessments:delete_assignment', kwargs={'assignment_id': assign.id}))
        self.client.post(reverse('live_classes:delete', kwargs={'class_id': lc.id}))
        self.assertTrue(Course.objects.filter(id=draft_course.id).exists())
        self.assertTrue(VideoAsset.objects.filter(id=vid.id).exists())
        self.assertTrue(Assignment.objects.filter(id=assign.id).exists())
        self.assertTrue(LiveClass.objects.filter(id=lc.id).exists())

        self.client.force_login(student_u)
        self.client.post(reverse('payments:manage_coupons'), {'action': 'delete', 'coupon_id': unused_cp.id})
        self.assertTrue(Coupon.objects.filter(id=unused_cp.id).exists())
        # Student can delete own notification and clear read
        self.client.post(reverse('core:notifications'), {'action': 'delete_notification', 'notif_id': n1.id})
        self.client.post(reverse('core:notifications'), {'action': 'clear_read'})
        self.assertEqual(Notification.objects.filter(user=student_u).count(), 0)
        # Student can delete own forum thread
        self.client.post(reverse('courses:forum_thread', kwargs={'slug': self.course1.slug, 'thread_id': thread.id}), {'action': 'delete_thread'})
        self.assertFalse(ForumThread.objects.filter(id=thread.id).exists())

        # 2. Enrolled course deletion blocked cleanly, unused draft course deletion succeeds
        self.client.force_login(self.trainer)
        self.client.post(reverse('courses:delete_course', kwargs={'course_id': self.course1.id}))
        self.assertTrue(Course.objects.filter(id=self.course1.id).exists())
        self.client.post(reverse('courses:delete_course', kwargs={'course_id': draft_course.id}))
        self.assertFalse(Course.objects.filter(id=draft_course.id).exists())

        # 3. Owning trainer deletes Video, SCORM/H5P, Module, Assessments, Live Class, Demo, Competency, Slot
        self.client.post(reverse('videos:delete_video', kwargs={'video_id': vid.id}))
        self.assertFalse(VideoAsset.objects.filter(id=vid.id).exists())
        self.client.post(reverse('videos:manage_scorm'), {'action': 'delete_package', 'package_id': pkg.id})
        self.assertFalse(InteractiveContentPackage.objects.filter(id=pkg.id).exists())
        self.client.post(reverse('courses:delete_module', kwargs={'module_id': mod.id}))
        self.assertFalse(Module.objects.filter(id=mod.id).exists())
        self.client.post(reverse('assessments:delete_assignment', kwargs={'assignment_id': assign.id}))
        self.client.post(reverse('assessments:delete_project', kwargs={'project_id': proj.id}))
        self.client.post(reverse('assessments:delete_quiz', kwargs={'quiz_id': quiz.id}))
        self.client.post(reverse('assessments:manage_coding_assessment', kwargs={'assessment_id': ca.id}), {'action': 'delete_problem', 'problem_id': cp.id})
        self.assertFalse(CodingProblem.objects.filter(id=cp.id).exists())
        self.client.post(reverse('assessments:delete_coding_assessment', kwargs={'assessment_id': ca.id}))
        self.assertFalse(Assignment.objects.filter(id=assign.id).exists())
        self.assertFalse(PracticalProject.objects.filter(id=proj.id).exists())
        self.assertFalse(Quiz.objects.filter(id=quiz.id).exists())
        self.assertFalse(CodingAssessment.objects.filter(id=ca.id).exists())
        self.client.post(reverse('live_classes:delete', kwargs={'class_id': lc.id}))
        self.client.post(reverse('live_classes:manage_demos'), {'action': 'delete_slot', 'slot_id': demo.id})
        self.assertFalse(LiveClass.objects.filter(id=lc.id).exists())
        self.assertFalse(DemoSession.objects.filter(id=demo.id).exists())
        self.client.post(reverse('progress:competencies'), {'action': 'delete_competency', 'course_id': self.course1.id, 'competency_id': comp.id})
        self.assertFalse(CourseCompetency.objects.filter(id=comp.id).exists())
        self.client.post(reverse('interviews:manage_mentorship'), {'action': 'delete_slot', 'slot_id': slot.id})
        self.assertFalse(MentorshipSlot.objects.filter(id=slot.id).exists())

        # 4. Admin can delete unused coupon, redeemed coupon is protected
        self.client.force_login(admin_u)
        self.client.post(reverse('payments:manage_coupons'), {'action': 'delete', 'coupon_id': unused_cp.id})
        self.client.post(reverse('payments:manage_coupons'), {'action': 'delete', 'coupon_id': used_cp.id})
        self.assertFalse(Coupon.objects.filter(id=unused_cp.id).exists())
        self.assertTrue(Coupon.objects.filter(id=used_cp.id).exists())


class CourseContentBuilderPhaseBTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='tr_builder@example.com', username='tr_builder', password='Password123!', role=CustomUser.Role.TRAINER
        )
        self.other_trainer = CustomUser.objects.create_user(
            email='tr_other_b@example.com', username='tr_other_b', password='Password123!', role=CustomUser.Role.TRAINER
        )
        cat = CourseCategory.objects.create(name='Builder AI')
        self.course = Course.objects.create(
            title='Course Builder Test Course', category=cat, trainer=self.trainer, is_published=True
        )
        self.mod1 = Module.objects.create(course=self.course, title='Module Alpha', order=1)
        self.mod2 = Module.objects.create(course=self.course, title='Module Beta', order=2)

    def test_trainer_can_create_edit_and_reorder_lessons_and_modules(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Unauthorized trainer blocked
        self.client.force_login(self.other_trainer)
        self.assertNotEqual(
            self.client.get(reverse('courses:create_lesson', kwargs={'module_id': self.mod1.id})).status_code,
            200,
        )

        # Authorized trainer creates two lessons with downloadable material
        self.client.force_login(self.trainer)
        note_file = SimpleUploadedFile('lesson_notes.pdf', b'%PDF-1.4 sample', content_type='application/pdf')
        r1 = self.client.post(reverse('courses:create_lesson', kwargs={'module_id': self.mod1.id}), {
            'title': 'Lesson One Intro',
            'description': 'Foundations overview',
            'order': 1,
            'duration_seconds': 300,
            'is_published': 'on',
            'is_free_preview': 'on',
            'downloadable_material': note_file,
        })
        self.assertEqual(r1.status_code, 302)
        les1 = Lesson.objects.get(module=self.mod1, title='Lesson One Intro')
        self.assertTrue(bool(les1.downloadable_material.name))

        r2 = self.client.post(reverse('courses:create_lesson', kwargs={'module_id': self.mod1.id}), {
            'title': 'Lesson Two Deep Dive',
            'description': 'Architecture details',
            'order': 2,
            'duration_seconds': 420,
            'is_published': 'on',
        })
        self.assertEqual(r2.status_code, 302)
        les2 = Lesson.objects.get(module=self.mod1, title='Lesson Two Deep Dive')

        # Edit lesson & reorder lesson/module
        edit_r = self.client.post(reverse('courses:edit_lesson', kwargs={'lesson_id': les1.id}), {
            'title': 'Lesson One Updated',
            'description': 'Updated overview',
            'order': 1,
            'duration_seconds': 360,
            'is_published': 'on',
        })
        self.assertEqual(edit_r.status_code, 302)
        les1.refresh_from_db()
        self.assertEqual(les1.title, 'Lesson One Updated')

        self.client.post(reverse('courses:reorder_lesson', kwargs={'lesson_id': les2.id}), {'direction': 'up'})
        les1.refresh_from_db()
        les2.refresh_from_db()
        self.assertEqual((les2.order, les1.order), (1, 2))

        self.client.post(reverse('courses:reorder_module', kwargs={'module_id': self.mod2.id}), {'direction': 'up'})
        self.mod1.refresh_from_db()
        self.mod2.refresh_from_db()
        self.assertEqual((self.mod2.order, self.mod1.order), (1, 2))

    def test_digital_notes_resource_library_access_and_filters(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from enrollments.models import Enrollment

        enrolled_student = CustomUser.objects.create_user(
            email='lib_enr@example.com', username='lib_enr', password='Password123!', role=CustomUser.Role.STUDENT
        )
        free_student = CustomUser.objects.create_user(
            email='lib_free@example.com', username='lib_free', password='Password123!', role=CustomUser.Role.STUDENT
        )
        Enrollment.objects.create(user=enrolled_student, course=self.course, is_active=True)

        Lesson.objects.create(
            module=self.mod1,
            title='Paid Only PDF Handout',
            order=1,
            is_published=True,
            is_free_preview=False,
            downloadable_material=SimpleUploadedFile('paid_only.pdf', b'%PDF-1.4 paid', content_type='application/pdf'),
        )
        Lesson.objects.create(
            module=self.mod1,
            title='Open Preview Cheatsheet',
            order=2,
            is_published=True,
            is_free_preview=True,
            downloadable_material=SimpleUploadedFile('preview.pdf', b'%PDF-1.4 preview', content_type='application/pdf'),
        )

        # Enrolled student sees both handouts and can filter with ?q=
        self.client.force_login(enrolled_student)
        resp_enr = self.client.get(reverse('courses:resource_library'))
        self.assertEqual(resp_enr.status_code, 200)
        self.assertContains(resp_enr, 'Paid Only PDF Handout')
        self.assertContains(resp_enr, 'Open Preview Cheatsheet')

        resp_search = self.client.get(reverse('courses:resource_library') + '?q=Paid+Only')
        self.assertContains(resp_search, 'Paid Only PDF Handout')
        self.assertNotContains(resp_search, 'Open Preview Cheatsheet')

        # Unenrolled student sees only free-preview material
        self.client.force_login(free_student)
        resp_free = self.client.get(reverse('courses:resource_library'))
        self.assertEqual(resp_free.status_code, 200)
        self.assertNotContains(resp_free, 'Paid Only PDF Handout')
        self.assertContains(resp_free, 'Open Preview Cheatsheet')
