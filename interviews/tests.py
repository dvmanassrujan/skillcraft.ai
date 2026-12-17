import json
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import CourseCategory, Course
from enrollments.models import Enrollment
from progress.models import CourseProgress
from assessments.models import Assignment, AssignmentSubmission, Quiz, QuizAttempt
from .models import (
    InterviewSession,
    InterviewQuestion,
    InterviewAnswer,
    EvaluationConfig,
    JobReadinessCriteria,
    StudentJobReadiness,
    StudentResumeProfile,
    JobOpportunity,
    JobApplication,
    CareerNotification,
    MentorshipSlot,
    MentorshipBooking,
)
from .services import InterviewService, CodeExecutionService
from .career_services import JobReadinessService, JobMatchingService, CareerPrepService


class InterviewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student = CustomUser.objects.create_user(
            email='student_int@example.com',
            username='student_int',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.client.force_login(self.student)

    def test_start_interview_creates_session_and_questions(self):
        resp = self.client.post(reverse('interviews:start'), {
            'subject': InterviewSession.Subject.PYTHON,
            'difficulty': InterviewSession.Difficulty.INTERMEDIATE,
            'mode': InterviewSession.InterviewMode.TECHNICAL_THEORY
        })
        self.assertEqual(resp.status_code, 302)
        session = InterviewSession.objects.filter(user=self.student).first()
        self.assertIsNotNone(session)
        self.assertEqual(session.questions.count(), 3)

    def test_submit_answer_evaluates_and_scores(self):
        session = InterviewSession.objects.create(
            user=self.student,
            subject=InterviewSession.Subject.PYTHON
        )
        q = InterviewQuestion.objects.create(
            session=session,
            order=1,
            question_text="Explain Python decorators and closures.",
            ideal_concept="Closures capture enclosing scope variables. Decorators wrap functions with new behavior."
        )

        resp = self.client.post(
            reverse('interviews:submit_answer', kwargs={'question_id': q.id}),
            data=json.dumps({
                'answer': 'A decorator is a function that accepts another function as an argument and returns a modified wrapper. Closures retain variables in enclosing scopes.'
            }),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data['status'], 'success')
        self.assertTrue(data['evaluation']['score'] > 0)
        q.refresh_from_db()
        self.assertTrue(q.is_answered)

    def test_job_opportunities_require_passing_mock_interview(self):
        JobOpportunity.objects.create(
            title='Junior AI Developer',
            company_name='TechCorp',
            required_skills='Python, Django, RAG',
            description='Build AI backends.',
            apply_url='https://example.com/apply',
        )
        resp_locked = self.client.get(reverse('interviews:jobs'))
        self.assertEqual(resp_locked.status_code, 200)
        self.assertFalse(resp_locked.context['is_eligible'])
        self.assertNotContains(resp_locked, 'Junior AI Developer')

        InterviewSession.objects.create(
            user=self.student,
            subject=InterviewSession.Subject.PYTHON,
            status=InterviewSession.Status.COMPLETED,
            overall_score=Decimal('75.00'),
        )
        resp_open = self.client.get(reverse('interviews:jobs'))
        self.assertEqual(resp_open.status_code, 200)
        self.assertTrue(resp_open.context['is_eligible'])
        self.assertContains(resp_open, 'Junior AI Developer')
        self.assertContains(resp_open, 'do not guarantee employment or placement')


class ExtendedInterviewAndCareerTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student = CustomUser.objects.create_user(
            email='career_student@example.com',
            username='career_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            is_verified=True,
        )
        self.other_student = CustomUser.objects.create_user(
            email='other_student@example.com',
            username='other_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            is_verified=True,
        )
        self.trainer = CustomUser.objects.create_user(
            email='trainer_career@example.com',
            username='trainer_career',
            password='Password123!',
            role=CustomUser.Role.TRAINER,
            is_verified=True,
        )
        self.admin = CustomUser.objects.create_user(
            email='admin_career@example.com',
            username='admin_career',
            password='Password123!',
            role=CustomUser.Role.ADMIN,
            is_verified=True,
        )

    def test_coding_execution_sandbox_python_and_sqlite_and_security_block(self):
        # Safe Python solution passes tests
        res_ok = CodeExecutionService.run_tests(
            "def add(a, b):\n    return a + b",
            [{'label': 'Add', 'assert': 'add(2, 3) == 5'}],
            language='python',
        )
        self.assertEqual(res_ok['passed'], 1)
        self.assertEqual(res_ok['total'], 1)

        # Unsafe import blocked
        res_bad = CodeExecutionService.run_tests(
            "import os\nos.listdir('.')",
            [{'label': 'Blocked', 'assert': 'True'}],
            language='python',
        )
        self.assertEqual(res_bad['passed'], 0)
        self.assertIn('SecurityPolicyError', res_bad['output'])

        # SQLite test execution
        res_sql = CodeExecutionService.run_tests(
            "SELECT name FROM users WHERE score >= 80 ORDER BY score DESC;",
            [{
                'label': 'Top scorer',
                'setup_sql': "CREATE TABLE users(name TEXT, score INT); INSERT INTO users VALUES ('Asha', 90), ('Ravi', 60);",
                'expected': [['Asha']],
            }],
            language='sqlite',
        )
        self.assertEqual(res_sql['passed'], 1)

    def test_coding_sandbox_timeout_and_sqlite_isolation(self):
        # Infinite CPU loop aborted by resource-limited subprocess
        res_timeout = CodeExecutionService.run_tests(
            "def spin():\n    while True:\n        pass\nspin()",
            [],
            language='python',
        )
        self.assertEqual(res_timeout['passed'], 0)
        self.assertNotEqual(res_timeout['error'], '')

        # Blocked reflection call caught cleanly
        res_attr = CodeExecutionService.run_tests(
            "getattr([], 'append')(1)",
            [{'label': 'Reflect', 'assert': 'True'}],
            language='python',
        )
        self.assertEqual(res_attr['passed'], 0)
        self.assertIn('SecurityPolicyError', res_attr['output'])

        # Blocked SQLite ATTACH statement
        res_attach = CodeExecutionService.run_tests(
            "ATTACH DATABASE ':memory:' AS aux;",
            [],
            language='sqlite',
        )
        self.assertEqual(res_attach['passed'], 0)
        self.assertEqual(res_attach['error'], 'Forbidden SQL')

    def test_retake_limit_from_configurable_policy(self):
        cfg = EvaluationConfig.get_active()
        cfg.max_retakes = 1
        cfg.save()

        InterviewSession.objects.create(
            user=self.student,
            subject=InterviewSession.Subject.GENAI,
            difficulty=InterviewSession.Difficulty.ADVANCED,
            status=InterviewSession.Status.COMPLETED,
            overall_score=Decimal('72.00'),
        )
        self.client.force_login(self.student)
        resp = self.client.post(reverse('interviews:start'), {
            'subject': InterviewSession.Subject.GENAI,
            'difficulty': InterviewSession.Difficulty.ADVANCED,
            'mode': InterviewSession.InterviewMode.TECHNICAL_THEORY,
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(
            InterviewSession.objects.filter(
                user=self.student,
                subject=InterviewSession.Subject.GENAI,
                difficulty=InterviewSession.Difficulty.ADVANCED,
            ).count(),
            1,
        )

    def test_student_isolation_and_rbac_permissions(self):
        sess = InterviewSession.objects.create(
            user=self.student,
            subject=InterviewSession.Subject.AGENTIC_AI,
        )
        q = InterviewQuestion.objects.create(
            session=sess,
            order=1,
            question_text='Explain tool validation.',
        )
        job = JobOpportunity.objects.create(
            title='Agentic Engineer',
            company_name='SkillCraft Partner',
            required_skills='Python, Agentic AI',
            description='Build reliable AI agents.',
            apply_url='https://example.com/jobs/1',
            created_by=self.trainer,
        )
        app = JobApplication.objects.create(
            student=self.student,
            job=job,
            status=JobApplication.Status.APPLIED,
        )

        # Other student cannot inspect room, run code, submit answer, or mutate application
        self.client.force_login(self.other_student)
        self.assertEqual(self.client.get(reverse('interviews:room', kwargs={'session_id': sess.id})).status_code, 404)
        self.assertEqual(
            self.client.post(
                reverse('interviews:submit_answer', kwargs={'question_id': q.id}),
                data=json.dumps({'answer': 'Hijack'}),
                content_type='application/json',
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse('interviews:update_application_status', kwargs={'application_id': app.id}),
                {'status': JobApplication.Status.SELECTED},
            ).status_code,
            404,
        )

        # Student cannot access trainer/admin readiness management or job publishing/editing
        self.assertNotEqual(self.client.get(reverse('interviews:manage_readiness')).status_code, 200)
        self.assertNotEqual(self.client.get(reverse('interviews:create_job')).status_code, 200)
        self.assertNotEqual(self.client.post(reverse('interviews:delete_job', kwargs={'job_id': job.id})).status_code, 200)

    def test_end_to_end_lms_to_job_application_workflow(self):
        # 1. Setup course, assignment, quiz for configurable eligibility
        cat = CourseCategory.objects.create(name='Generative & Agentic AI', slug='genai-test')
        course = Course.objects.create(
            title='Python & Agentic AI Bootcamp',
            slug='python-agentic-ai-bootcamp',
            category=cat,
            trainer=self.trainer,
            description='Covers Python, MySQL, RAG, Agentic AI.',
            is_published=True,
        )
        Enrollment.objects.create(user=self.student, course=course, is_active=True)

        # Configure non-hardcoded readiness criteria (Course >= 80%, Interview >= 65%, Assignment >= 1, Quiz >= 60%, Pending Review enabled)
        criteria = JobReadinessCriteria.get_active()
        criteria.min_course_completion_pct = Decimal('80.00')
        criteria.min_mock_interview_score = Decimal('65.00')
        criteria.min_assignments_completed = 1
        criteria.min_quiz_score_pct = Decimal('60.00')
        criteria.require_resume = True
        criteria.require_technical_clearance = True
        criteria.auto_mark_pending_review = True
        criteria.save()

        # Before progress -> IN_PROGRESS (since enrolled)
        readiness = JobReadinessService.evaluate_student(self.student)
        self.assertEqual(readiness.status, StudentJobReadiness.Status.IN_PROGRESS)

        # Complete course (100%), assignment, quiz, and resume profile
        CourseProgress.objects.create(
            user=self.student, course=course, completion_percentage=Decimal('100.00'), is_completed=True
        )
        assign = Assignment.objects.create(course=course, title='Build RAG Tool', instructions='Submit RAG pipeline notes.')
        AssignmentSubmission.objects.create(assignment=assign, student=self.student, submission_text='Done')
        quiz = Quiz.objects.create(course=course, title='Python Check')
        QuizAttempt.objects.create(quiz=quiz, student=self.student, score=8, total_marks=10, percentage=Decimal('80.00'), passed=True)

        # Student updates resume & compares JD via Career Prep
        self.client.force_login(self.student)
        prep_resp = self.client.post(reverse('interviews:career_prep'), {
            'action': 'analyze',
            'target_role': 'Agentic AI Engineer',
            'skills': 'Python, Django, MySQL',
            'education': 'B.Tech CSE',
            'experience_years': '1',
            'experience_summary': 'Built Django LMS backend and SQL pipelines.',
            'resume_text': 'Summary: Python Developer. Technical Skills: Python, Django, MySQL. Projects: Built RAG chatbot reducing latency by 30%. Education: B.Tech.',
            'jd_text': 'Looking for Python, Django, Generative AI, Agentic AI engineer.',
        })
        self.assertEqual(prep_resp.status_code, 200)
        profile = StudentResumeProfile.objects.get(student=self.student)
        self.assertGreater(profile.ai_analysis_report.get('resume_score', 0), 50)
        self.assertIn('generative ai', profile.ai_analysis_report.get('jd_matched_skills', []))
        self.assertIn('agentic ai', profile.ai_analysis_report.get('jd_missing_skills', []))

        # Student runs Mock Interview (coding + theory) and submits real working solutions
        start_resp = self.client.post(reverse('interviews:start'), {
            'subject': InterviewSession.Subject.PYTHON,
            'difficulty': InterviewSession.Difficulty.BEGINNER,
            'mode': InterviewSession.InterviewMode.PRACTICAL_CODING,
        })
        self.assertEqual(start_resp.status_code, 302)
        session = InterviewSession.objects.get(user=self.student)
        code_solutions = {
            'second_largest': (
                "def second_largest(nums):\n"
                "    unique = sorted(set(nums))\n"
                "    return unique[-2] if len(unique) >= 2 else None\n"
            ),
            'word_freq': (
                "def word_freq(text):\n"
                "    counts = {}\n"
                "    for raw in text.lower().split():\n"
                "        w = raw.strip('.,!?')\n"
                "        if w:\n"
                "            counts[w] = counts.get(w, 0) + 1\n"
                "    return counts\n"
            ),
        }
        detailed_explanation = (
            "We normalize and deduplicate inputs cleanly using set() and dictionary accumulation in O(n) or O(n log n) time, "
            "while checking edge cases like empty lists, duplicate values, closures, decorator metadata preservation with functools.wraps, "
            "and AsyncIO event-loop concurrency versus Multiprocessing for CPU-bound workloads beyond the Global Interpreter Lock."
        )
        for q in session.questions.all():
            code = ''
            if q.is_coding:
                for fn_name, sol in code_solutions.items():
                    if fn_name in q.question_text:
                        code = sol
                        break
                if code:
                    run_resp = self.client.post(
                        reverse('interviews:run_code', kwargs={'question_id': q.id}),
                        data=json.dumps({'code': code}),
                        content_type='application/json',
                    )
                    self.assertEqual(run_resp.status_code, 200)
                    run_data = json.loads(run_resp.content)
                    self.assertEqual(run_data['execution']['passed'], run_data['execution']['total'])
            sub_resp = self.client.post(
                reverse('interviews:submit_answer', kwargs={'question_id': q.id}),
                data=json.dumps({'answer': detailed_explanation, 'code': code}),
                content_type='application/json',
            )
            self.assertEqual(sub_resp.status_code, 200)

        session.refresh_from_db()
        self.assertEqual(session.status, InterviewSession.Status.COMPLETED)
        self.assertGreaterEqual(session.overall_score, Decimal('65.00'))

        # Since all thresholds pass & auto_mark_pending_review=True -> PENDING_REVIEW
        readiness = JobReadinessService.evaluate_student(self.student)
        self.assertEqual(readiness.status, StudentJobReadiness.Status.PENDING_REVIEW)

        # Trainer publishes verified job + approves readiness
        self.client.force_login(self.trainer)
        create_job_resp = self.client.post(reverse('interviews:create_job'), {
            'title': 'Associate Agentic AI Engineer',
            'company_name': 'NeuralWorks India',
            'location': 'Bengaluru',
            'experience_required': '0-2 Years',
            'educational_qualifications': 'B.Tech / MCA',
            'required_skills': 'Python, Django, MySQL, Agentic AI',
            'salary_info': '6 LPA',
            'description': 'Build autonomous backend workflows.',
            'apply_url': 'https://neuralworks.example.com/apply',
            'min_interview_score': '65',
            'is_active': 'on',
        })
        self.assertEqual(create_job_resp.status_code, 302)
        job = JobOpportunity.objects.get(title='Associate Agentic AI Engineer')
        self.assertTrue(CareerNotification.objects.filter(user=self.student).exists())

        self.client.post(reverse('interviews:manage_readiness'), {
            'form_type': 'review_student',
            'student_id': self.student.id,
            'review_action': 'APPROVE',
            'review_notes': 'Strong Python and project portfolio.',
        })
        readiness.refresh_from_db()
        self.assertEqual(readiness.status, StudentJobReadiness.Status.ELIGIBLE)

        # Student sees job match breakdown, missing skills & applies + tracks status
        self.client.force_login(self.student)
        jobs_resp = self.client.get(reverse('interviews:jobs'))
        self.assertEqual(jobs_resp.status_code, 200)
        self.assertContains(jobs_resp, 'Associate Agentic AI Engineer')

        apply_resp = self.client.post(reverse('interviews:apply_job', kwargs={'job_id': job.id}), {
            'notes': 'Submitted resume on company career portal.',
        })
        self.assertEqual(apply_resp.status_code, 302)
        app = JobApplication.objects.get(student=self.student, job=job)
        self.assertEqual(app.status, JobApplication.Status.APPLIED)

        self.client.post(reverse('interviews:update_application_status', kwargs={'application_id': app.id}), {
            'status': JobApplication.Status.INTERVIEW_SCHEDULED,
            'notes': 'Round 1 scheduled on Friday.',
        })
        app.refresh_from_db()
        self.assertEqual(app.status, JobApplication.Status.INTERVIEW_SCHEDULED)

        # Admin views updated analytics dashboard with live DB stats
        self.client.force_login(self.admin)
        analytics_resp = self.client.get(reverse('analytics:admin_analytics'))
        self.assertEqual(analytics_resp.status_code, 200)
        self.assertEqual(analytics_resp.context['completed_mock_interviews'], 1)
        self.assertEqual(analytics_resp.context['total_applications_count'], 1)
        self.assertEqual(analytics_resp.context['readiness_counts']['eligible'], 1)

        # Trainer edits and unpublishes job
        self.client.force_login(self.trainer)
        self.client.post(reverse('interviews:toggle_job', kwargs={'job_id': job.id}))
        job.refresh_from_db()
        self.assertFalse(job.is_active)

    def test_structured_resume_builder_ats_pdf_export_and_trainer_review(self):
        # Student fills structured resume builder and submits for trainer review
        self.client.force_login(self.student)
        resp = self.client.post(reverse('interviews:career_prep'), {
            'action': 'save_builder',
            'full_name': 'Asha Rao',
            'target_role': 'AI & Python Developer',
            'phone': '+91 9876543210',
            'location': 'Bengaluru',
            'experience_years': '1.0',
            'linkedin_url': 'https://linkedin.com/in/asharao',
            'github_url': 'https://github.com/asharao',
            'summary': 'Built Python and Agentic AI backend services.',
            'skills': 'Python, Django, MySQL, Generative AI',
            'education_entries_text': 'B.Tech CSE | MS Ramaiah University | 2019-2023 | 8.4 CGPA',
            'projects_text': 'Multi-Agent LMS | Python, LangGraph | Automated study planner saving 30% time | https://github.com/asharao/lms',
            'experience_entries_text': 'Python Intern | DataWorks | Jan-Jun 2024 | Implemented REST APIs and automated pytest checks',
            'certifications_text': 'Agentic AI Mastery | SkillCraft.AI | 2026',
            'jd_text': 'Looking for Python, MySQL, Deep Learning engineer.',
            'submit_for_review': '1',
        })
        self.assertEqual(resp.status_code, 200)
        prof = StudentResumeProfile.objects.get(student=self.student)
        self.assertEqual(prof.review_status, StudentResumeProfile.ReviewStatus.SUBMITTED_FOR_REVIEW)
        self.assertEqual(len(prof.projects), 1)
        self.assertEqual(len(prof.certifications), 1)
        self.assertIn('deep learning', prof.ai_analysis_report.get('jd_missing_skills', []))

        # Download ATS PDF as owner -> valid PDF bytes
        pdf_resp = self.client.get(reverse('interviews:download_resume_pdf'))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_resp.content.startswith(b'%PDF-'))

        # Another student blocked from downloading Asha's PDF or opening trainer review queue
        self.client.force_login(self.other_student)
        self.assertEqual(
            self.client.get(reverse('interviews:download_student_resume_pdf', kwargs={'student_id': self.student.id})).status_code,
            403,
        )
        self.assertNotEqual(self.client.get(reverse('interviews:resume_reviews')).status_code, 200)

        # Trainer reviews & approves resume
        self.client.force_login(self.trainer)
        rev_resp = self.client.post(reverse('interviews:resume_reviews'), {
            'profile_id': prof.id,
            'review_status': StudentResumeProfile.ReviewStatus.APPROVED,
            'trainer_feedback': 'Great quantified metrics and clean GitHub links!',
        })
        self.assertEqual(rev_resp.status_code, 302)
        prof.refresh_from_db()
        self.assertEqual(prof.review_status, StudentResumeProfile.ReviewStatus.APPROVED)
        self.assertEqual(prof.trainer_feedback, 'Great quantified metrics and clean GitHub links!')

    def test_mentorship_availability_booking_conflict_and_feedback(self):
        from datetime import timedelta
        from django.utils import timezone

        # Trainer publishes slot
        self.client.force_login(self.trainer)
        slot_date = (timezone.localdate() + timedelta(days=2)).isoformat()
        self.client.post(reverse('interviews:manage_mentorship'), {
            'action': 'create_slot',
            'topic_focus': 'Resume & Agentic AI Review',
            'slot_date': slot_date,
            'start_time': '17:00',
            'duration_minutes': 30,
            'meeting_link': 'https://meet.google.com/mentor-101',
        })
        slot = MentorshipSlot.objects.get(topic_focus='Resume & Agentic AI Review')

        # Student books slot
        self.client.force_login(self.student)
        self.client.post(reverse('interviews:mentorship_hub'), {
            'slot_id': slot.id,
            'topic': MentorshipBooking.Topic.RESUME_REVIEW,
            'student_notes': 'Please review my LangGraph project bullets.',
        })
        slot.refresh_from_db()
        self.assertTrue(slot.is_booked)
        booking = MentorshipBooking.objects.get(student=self.student, slot=slot)

        # Second student cannot book already taken slot
        self.client.force_login(self.other_student)
        self.client.post(reverse('interviews:mentorship_hub'), {
            'slot_id': slot.id,
            'topic': MentorshipBooking.Topic.TECHNICAL_PREP,
        })
        self.assertFalse(MentorshipBooking.objects.filter(student=self.other_student).exists())

        # Student blocked from trainer mentorship management
        self.assertNotEqual(self.client.get(reverse('interviews:manage_mentorship')).status_code, 200)

        # Trainer approves & provides feedback
        self.client.force_login(self.trainer)
        self.client.post(reverse('interviews:manage_mentorship'), {
            'action': 'update_booking',
            'booking_id': booking.id,
            'status': MentorshipBooking.Status.APPROVED,
            'trainer_feedback': 'Approved! Bring your GitHub architecture diagram.',
        })
        booking.refresh_from_db()
        self.assertEqual(booking.status, MentorshipBooking.Status.APPROVED)
        self.assertIn('architecture diagram', booking.trainer_feedback)
