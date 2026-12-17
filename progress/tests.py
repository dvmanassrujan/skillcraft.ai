from datetime import date, timedelta
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from accounts.models import CustomUser
from courses.models import CourseCategory, Course, Module, Lesson
from enrollments.models import Enrollment
from assessments.models import Assignment
from progress.models import (
    CourseProgress,
    LessonProgress,
    StudyGoal,
    StudySchedulePreference,
    GamificationConfig,
    AchievementBadge,
    PointTransaction,
    StudentBadge,
)
from progress.gamification import GamificationService


class ProgressTests(TestCase):
    def setUp(self):
        self.student = CustomUser.objects.create_user(
            email='prog_student@example.com',
            username='prog_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.category = CourseCategory.objects.create(name='Computer Science')
        self.course = Course.objects.create(
            title='Python Fundamentals',
            category=self.category,
            price=Decimal('5000.00'),
            is_published=True
        )

    def test_recalculate_zero_lessons(self):
        """A course with 0 lessons must have 0% progress and not be marked completed."""
        progress = CourseProgress.objects.create(user=self.student, course=self.course)
        progress.recalculate()
        self.assertEqual(progress.completion_percentage, 0.0)
        self.assertFalse(progress.is_completed)

    def test_recalculate_with_completed_lessons(self):
        module = Module.objects.create(course=self.course, title='Intro', order=1)
        l1 = Lesson.objects.create(module=module, title='Lesson 1', order=1)
        l2 = Lesson.objects.create(module=module, title='Lesson 2', order=2)

        progress = CourseProgress.objects.create(user=self.student, course=self.course)
        
        # Complete lesson 1
        LessonProgress.objects.create(
            user=self.student,
            lesson=l1,
            is_completed=True
        )
        progress.recalculate()
        self.assertEqual(progress.completion_percentage, 50.0)
        self.assertFalse(progress.is_completed)

        # Complete lesson 2
        LessonProgress.objects.create(
            user=self.student,
            lesson=l2,
            is_completed=True
        )
        progress.recalculate()
        self.assertEqual(progress.completion_percentage, 100.0)
        self.assertTrue(progress.is_completed)
        self.assertIsNotNone(progress.completed_at)

    def test_learning_planner_goals_schedule_and_isolation(self):
        client = Client()
        module = Module.objects.create(course=self.course, title='Module 1', order=1)
        l1 = Lesson.objects.create(module=module, title='Intro Lesson', order=1)
        l2 = Lesson.objects.create(module=module, title='Functions Deep Dive', order=2)
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        LessonProgress.objects.create(user=self.student, lesson=l1, is_completed=True)
        Assignment.objects.create(
            course=self.course,
            title='Functions Lab',
            instructions='Solve coding exercises.',
            due_date=timezone.now() + timedelta(days=3),
        )

        client.force_login(self.student)
        resp = client.get(reverse('progress:planner'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Functions Deep Dive')
        self.assertContains(resp, 'Functions Lab')

        # Add study goal
        client.post(reverse('progress:planner'), {
            'action': 'add_goal',
            'title': 'Finish Functions Deep Dive',
            'target_date': (date.today() + timedelta(days=2)).isoformat(),
            'priority': StudyGoal.Priority.HIGH,
            'estimated_minutes': 90,
            'course_id': self.course.id,
        })
        goal = StudyGoal.objects.get(user=self.student, title='Finish Functions Deep Dive')
        self.assertEqual(goal.status, StudyGoal.Status.PLANNED)

        # Toggle complete
        client.post(reverse('progress:planner'), {'action': 'toggle_goal', 'goal_id': goal.id})
        goal.refresh_from_db()
        self.assertEqual(goal.status, StudyGoal.Status.COMPLETED)
        self.assertIsNotNone(goal.completed_at)

        # Save schedule preferences
        client.post(reverse('progress:planner'), {
            'action': 'update_schedule',
            'weekly_hours_target': 15,
            'preferred_days': 'Mon-Sat',
            'daily_study_slot': '06:00 AM - 08:00 AM',
            'reminder_enabled': 'on',
        })
        pref = StudySchedulePreference.get_for_user(self.student)
        self.assertEqual(pref.weekly_hours_target, 15)

        # Another student cannot mutate student's goal
        other = CustomUser.objects.create_user(
            email='other_plan@example.com', username='other_plan', password='Password123!', role=CustomUser.Role.STUDENT
        )
        client.force_login(other)
        self.assertEqual(
            client.post(reverse('progress:planner'), {'action': 'delete_goal', 'goal_id': goal.id}).status_code,
            404,
        )

    def test_gamification_points_badges_and_leaderboard(self):
        admin = CustomUser.objects.create_superuser(email='gam_admin@example.com', username='gam_admin', password='Password123!')
        peer = CustomUser.objects.create_user(
            email='gam_peer@example.com', username='gam_peer', password='Password123!', role=CustomUser.Role.STUDENT
        )
        client = Client()

        # Student blocked from admin rewards config
        client.force_login(self.student)
        self.assertNotEqual(client.get(reverse('progress:manage_gamification')).status_code, 200)

        # Admin configures custom point rules
        client.force_login(admin)
        client.post(reverse('progress:manage_gamification'), {
            'action': 'update_config',
            'lesson_completed_points': 20,
            'assignment_submitted_points': 30,
            'quiz_passed_points': 40,
            'project_approved_points': 120,
            'mock_interview_cleared_points': 60,
            'course_completed_points': 200,
            'referral_bonus_points': 50,
        })
        cfg = GamificationConfig.get_active()
        self.assertEqual(cfg.lesson_completed_points, 20)

        # Completing lesson & course awards points and unlocks badges automatically via signals
        mod = Module.objects.create(course=self.course, title='Module G', order=1)
        les = Lesson.objects.create(module=mod, title='Lesson G1', order=1)
        LessonProgress.objects.create(user=self.student, lesson=les, is_completed=True)
        cp = CourseProgress.objects.create(user=self.student, course=self.course)
        cp.recalculate()

        pts = GamificationService.get_student_total_points(self.student)
        # 20 (lesson) + 200 (course) + badge bonuses (20 + 150) = 390
        self.assertGreaterEqual(pts, 220)
        self.assertTrue(StudentBadge.objects.filter(student=self.student, badge__slug='first-lesson').exists())
        self.assertTrue(StudentBadge.objects.filter(student=self.student, badge__slug='course-graduate').exists())

        # Peer earns fewer points; student ranks #1 on leaderboard
        GamificationService.award_points(peer, 'manual_test', 10, 'Test point')
        client.force_login(self.student)
        lb_resp = client.get(reverse('progress:leaderboard'))
        self.assertEqual(lb_resp.status_code, 200)
        self.assertEqual(lb_resp.context['my_rank'], 1)

    def test_learning_streak_and_weekly_activity(self):
        module = Module.objects.create(course=self.course, title='Streak Module', order=1)
        reference_date = timezone.localdate()
        activity_dates = [
            reference_date,
            reference_date - timedelta(days=1),
            reference_date - timedelta(days=2),
            reference_date - timedelta(days=4),
        ]

        for index, activity_date in enumerate(activity_dates):
            lesson = Lesson.objects.create(module=module, title=f'Streak Lesson {index}', order=index + 1)
            progress = LessonProgress.objects.create(user=self.student, lesson=lesson)
            activity_timestamp = timezone.make_aware(
                timezone.datetime.combine(activity_date, timezone.datetime.min.time()),
                timezone.get_current_timezone(),
            )
            LessonProgress.objects.filter(pk=progress.pk).update(updated_at=activity_timestamp)

        streak = GamificationService.get_learning_streak(self.student, reference_date)
        self.assertEqual(streak['current'], 3)
        self.assertEqual(streak['longest'], 3)
        self.assertEqual(len(streak['weekly_activity']), 7)
        self.assertEqual(
            sum(1 for day in streak['weekly_activity'] if day['active']),
            4,
        )

        client = Client()
        client.force_login(self.student)
        dashboard_response = client.get(reverse('accounts:student_dashboard'))
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertContains(dashboard_response, 'LEARNING STREAK')
        self.assertContains(dashboard_response, '3 days')

    def test_competency_requires_assessment_evidence_not_just_videos(self):
        from decimal import Decimal
        from django.test import Client
        from django.urls import reverse
        from assessments.models import Assignment, AssignmentSubmission
        from progress.models import CourseCompetency, StudentCompetencyRecord
        from progress.competencies import CompetencyService

        mod = Module.objects.create(course=self.course, title='OOP Module', order=1)
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        les = Lesson.objects.create(module=mod, title='Classes & Objects', order=1, is_published=True)
        LessonProgress.objects.create(user=self.student, lesson=les, is_completed=True)

        assign = Assignment.objects.create(
            course=self.course,
            module=mod,
            title='Build BankAccount OOP',
            instructions='Implement encapsulation & methods.',
            max_marks=100,
        )
        comp = CourseCompetency.objects.create(
            course=self.course,
            module=mod,
            title='Object-Oriented Programming',
            outcome_statement='Design modular classes cleanly.',
            minimum_pass_score=60,
        )
        comp.assignments.add(assign)

        # Completing only video lesson must NEVER mark competency DEMONSTRATED
        CompetencyService.recalculate_for_student_course(self.student, self.course)
        rec = StudentCompetencyRecord.objects.get(student=self.student, competency=comp)
        self.assertEqual(rec.proficiency_status, StudentCompetencyRecord.ProficiencyStatus.NOT_STARTED)

        # Low graded score -> DEVELOPING
        sub = AssignmentSubmission.objects.create(
            assignment=assign,
            student=self.student,
            marks_obtained=40,
            is_graded=True,
        )
        CompetencyService.recalculate_for_student_course(self.student, self.course)
        rec.refresh_from_db()
        self.assertEqual(rec.proficiency_status, StudentCompetencyRecord.ProficiencyStatus.DEVELOPING)
        self.assertEqual(rec.evidence_score, Decimal('40.00'))

        # Passing graded score -> DEMONSTRATED
        sub.marks_obtained = 85
        sub.save(update_fields=['marks_obtained'])
        CompetencyService.recalculate_for_student_course(self.student, self.course)
        rec.refresh_from_db()
        self.assertEqual(rec.proficiency_status, StudentCompetencyRecord.ProficiencyStatus.DEMONSTRATED)
        self.assertEqual(rec.evidence_score, Decimal('85.00'))

        c = Client()
        c.force_login(self.student)
        resp = c.get(reverse('progress:competencies'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Object-Oriented Programming')
        self.assertContains(resp, 'Demonstrated')

    def test_smart_learning_calendar_unified_timeline_and_ics_export(self):
        from datetime import timedelta
        from django.utils import timezone
        from assessments.models import Assignment, Quiz
        from live_classes.models import LiveClass

        now = timezone.now()
        Enrollment.objects.get_or_create(user=self.student, course=self.course, defaults={'is_active': True})
        trainer_user = CustomUser.objects.create_user(
            email='cal_trainer@example.com',
            username='cal_trainer',
            password='Password123!',
            role=CustomUser.Role.TRAINER,
        )
        LiveClass.objects.create(
            course=self.course,
            trainer=trainer_user,
            title='Unified Calendar Live Session',
            scheduled_start_time=now + timedelta(days=2),
            meeting_link='https://meet.google.com/cal-test-room',
        )
        Assignment.objects.create(
            course=self.course,
            title='Calendar Deadline Lab',
            instructions='Submit lab',
            due_date=now + timedelta(days=3),
            created_by=trainer_user,
        )
        Quiz.objects.create(
            course=self.course,
            title='Calendar Timed Exam',
            time_limit_minutes=25,
            release_at=now + timedelta(days=1),
        )

        c = Client()
        c.force_login(self.student)
        planner_resp = c.get(reverse('progress:planner'))
        self.assertEqual(planner_resp.status_code, 200)
        self.assertContains(planner_resp, 'Smart Learning Calendar Timeline')
        self.assertContains(planner_resp, 'Unified Calendar Live Session')
        self.assertContains(planner_resp, 'Calendar Deadline Lab')
        self.assertContains(planner_resp, 'Calendar Timed Exam')
        self.assertContains(planner_resp, 'Export Calendar (.ics)')

        ics_resp = c.get(reverse('live_classes:ics_feed'))
        self.assertEqual(ics_resp.status_code, 200)
        self.assertIn('BEGIN:VCALENDAR', ics_resp.content.decode('utf-8'))
