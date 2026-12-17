import json
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import CourseCategory, Course, Module
from enrollments.models import Enrollment
from .models import (
    Assignment,
    AssignmentSubmission,
    Quiz,
    QuizQuestion,
    QuizAttempt,
    PracticalProject,
    ProjectMilestone,
    StudentProjectSubmission,
    CodingAssessment,
    CodingProblem,
    CodingAssessmentAttempt,
)


class AssessmentsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='trainer_asm@example.com',
            username='trainer_asm',
            password='Password123!',
            role=CustomUser.Role.TRAINER
        )
        self.student = CustomUser.objects.create_user(
            email='student_asm@example.com',
            username='student_asm',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.category = CourseCategory.objects.create(name='Programming')
        self.course = Course.objects.create(
            title='Python Fundamentals',
            category=self.category,
            trainer=self.trainer,
            price=Decimal('5000.00'),
            is_published=True
        )
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)

    def test_assignment_submission_and_trainer_grading(self):
        assignment = Assignment.objects.create(
            course=self.course,
            title='Build a Concurrent Crawler',
            instructions='Use asyncio and aiohttp to fetch 10 URLs concurrently.',
            max_marks=100
        )

        # Student submits assignment
        self.client.force_login(self.student)
        resp = self.client.post(
            reverse('assessments:assignment_detail', kwargs={'assignment_id': assignment.id}),
            {'submission_text': 'https://github.com/student/crawler'}
        )
        self.assertEqual(resp.status_code, 302)
        sub = AssignmentSubmission.objects.get(assignment=assignment, student=self.student)
        self.assertEqual(sub.submission_text, 'https://github.com/student/crawler')
        self.assertFalse(sub.is_graded)

        # Trainer grades assignment
        self.client.force_login(self.trainer)
        resp_grade = self.client.post(
            reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}),
            {'marks_obtained': 95, 'trainer_feedback': 'Excellent error handling with asyncio semaphores!'}
        )
        self.assertEqual(resp_grade.status_code, 302)
        sub.refresh_from_db()
        self.assertTrue(sub.is_graded)
        self.assertEqual(sub.marks_obtained, 95)

    def test_quiz_attempt_scoring_and_passing(self):
        quiz = Quiz.objects.create(
            course=self.course,
            title='Python Concurrency Quiz',
            pass_percentage=60
        )
        q1 = QuizQuestion.objects.create(
            quiz=quiz,
            order=1,
            question_text='Which Python module is used for cooperative asynchronous I/O?',
            option_a='multiprocessing',
            option_b='threading',
            option_c='asyncio',
            option_d='socket',
            correct_option='C',
            marks=1,
            explanation='asyncio provides the foundation for asynchronous I/O in Python.'
        )
        q2 = QuizQuestion.objects.create(
            quiz=quiz,
            order=2,
            question_text='Does the Global Interpreter Lock (GIL) prevent multicore CPU threading in CPython?',
            option_a='Yes',
            option_b='No',
            option_c='Only in Linux',
            option_d='Only with numpy',
            correct_option='A',
            marks=1,
            explanation='The GIL allows only one native thread to execute Python bytecode at a time.'
        )

        self.client.force_login(self.student)
        # Attempt with 1 correct and 1 wrong answer (50% score -> fails pass mark of 60%)
        resp = self.client.post(
            reverse('assessments:quiz_attempt', kwargs={'quiz_id': quiz.id}),
            {f'question_{q1.id}': 'C', f'question_{q2.id}': 'B'}
        )
        self.assertEqual(resp.status_code, 302)

        attempt = QuizAttempt.objects.filter(quiz=quiz, student=self.student).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(attempt.score, 1)
        self.assertEqual(attempt.total_marks, 2)
        self.assertEqual(attempt.percentage, Decimal('50.00'))
        self.assertFalse(attempt.passed)

        # Attempt again with 2 correct answers (100% score -> passes)
        resp2 = self.client.post(
            reverse('assessments:quiz_attempt', kwargs={'quiz_id': quiz.id}),
            {f'question_{q1.id}': 'C', f'question_{q2.id}': 'A'}
        )
        self.assertEqual(resp2.status_code, 302)
        attempt2 = QuizAttempt.objects.filter(quiz=quiz, student=self.student).order_by('-attempted_at').first()
        self.assertEqual(attempt2.score, 2)
        self.assertEqual(attempt2.percentage, Decimal('100.00'))
        self.assertTrue(attempt2.passed)

    def test_trainer_create_assignment_github_submission_and_resubmission_workflow(self):
        self.client.force_login(self.trainer)
        resp_create = self.client.post(reverse('assessments:create_assignment'), {
            'course': self.course.id,
            'title': 'REST API with Rate Limiting',
            'instructions': 'Implement Django endpoint with clean error handling.',
            'evaluation_criteria': 'Clean architecture, tests, and README.',
            'max_marks': 100,
            'allow_resubmission': 'on',
        })
        self.assertEqual(resp_create.status_code, 302)
        assignment = Assignment.objects.get(title='REST API with Rate Limiting')

        # Student submits GitHub URL
        self.client.force_login(self.student)
        self.client.post(reverse('assessments:assignment_detail', kwargs={'assignment_id': assignment.id}), {
            'github_url': 'https://github.com/vishnu/rate-limiter-v1',
            'submission_text': 'Initial draft solution.',
        })
        sub = AssignmentSubmission.objects.get(assignment=assignment, student=self.student)
        self.assertEqual(sub.github_url, 'https://github.com/vishnu/rate-limiter-v1')
        self.assertEqual(sub.submission_count, 1)

        # Trainer requests resubmission
        self.client.force_login(self.trainer)
        self.client.post(reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}), {
            'marks_obtained': 55,
            'trainer_feedback': 'Please add unit tests for 429 status handling.',
            'resubmission_requested': 'on',
        })
        sub.refresh_from_db()
        self.assertTrue(sub.resubmission_requested)
        self.assertFalse(sub.is_graded)

        # Student resubmits & trainer grades
        self.client.force_login(self.student)
        self.client.post(reverse('assessments:assignment_detail', kwargs={'assignment_id': assignment.id}), {
            'github_url': 'https://github.com/vishnu/rate-limiter-v2',
            'submission_text': 'Added comprehensive unit tests.',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.submission_count, 2)
        self.assertFalse(sub.resubmission_requested)

        self.client.force_login(self.trainer)
        self.client.post(reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}), {
            'marks_obtained': 92,
            'trainer_feedback': 'All tests verified.',
        })
        sub.refresh_from_db()
        self.assertTrue(sub.is_graded)
        self.assertEqual(sub.marks_obtained, 92)

    def test_practical_project_milestones_and_completion_tracking(self):
        # Trainer creates PracticalProject with milestones
        self.client.force_login(self.trainer)
        create_resp = self.client.post(reverse('assessments:create_project'), {
            'course': self.course.id,
            'domain': PracticalProject.Domain.AGENTIC_AI,
            'title': 'Autonomous Research & RAG Agent',
            'description': 'Build multi-step ReAct agent with vector search.',
            'deliverables': 'GitHub repo + architecture doc',
            'milestones_text': 'Setup FastAPI/Django\nImplement Vector Store\nAdd Tool Error Recovery\nWrite Evaluation Tests',
            'max_marks': 100,
        })
        self.assertEqual(create_resp.status_code, 302)
        project = PracticalProject.objects.get(title='Autonomous Research & RAG Agent')
        milestones = list(project.milestones.all())
        self.assertEqual(len(milestones), 4)

        # Unenrolled student denied
        outsider = CustomUser.objects.create_user(
            email='outsider_proj@example.com', username='outsider_proj', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse('assessments:project_detail', kwargs={'project_id': project.id})).status_code, 302)

        # Enrolled student completes 2/4 milestones -> 50%, then 4/4 -> 100% SUBMITTED
        self.client.force_login(self.student)
        self.client.post(reverse('assessments:project_detail', kwargs={'project_id': project.id}), {
            'action': 'submit_student',
            'completed_milestones': [milestones[0].id, milestones[1].id],
            'github_url': 'https://github.com/student/rag-agent',
            'solution_notes': 'Milestones 1 and 2 done.',
            'mark_submitted': '0',
        })
        sub = StudentProjectSubmission.objects.get(project=project, student=self.student)
        self.assertEqual(sub.completion_pct, Decimal('50.00'))
        self.assertEqual(sub.status, StudentProjectSubmission.Status.IN_PROGRESS)

        self.client.post(reverse('assessments:project_detail', kwargs={'project_id': project.id}), {
            'action': 'submit_student',
            'completed_milestones': [m.id for m in milestones],
            'github_url': 'https://github.com/student/rag-agent',
            'solution_notes': 'Completed all 4 milestones.',
            'mark_submitted': '1',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.completion_pct, Decimal('100.00'))
        self.assertEqual(sub.status, StudentProjectSubmission.Status.SUBMITTED)

        # Trainer reviews & approves capstone project
        self.client.force_login(self.trainer)
        self.client.post(reverse('assessments:project_detail', kwargs={'project_id': project.id}), {
            'action': 'review_project',
            'submission_id': sub.id,
            'status': StudentProjectSubmission.Status.APPROVED,
            'marks_obtained': 96,
            'trainer_feedback': 'Great fault tolerance and test coverage.',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.status, StudentProjectSubmission.Status.APPROVED)
        self.assertEqual(sub.marks_obtained, 96)

    def test_timed_coding_assessment_isolated_execution_and_auto_submit(self):
        # Trainer creates timed assessment with Python, SQL, and Output Prediction problems
        self.client.force_login(self.trainer)
        resp_create = self.client.post(reverse('assessments:create_coding_assessment'), {
            'course_id': self.course.id,
            'title': 'Python & SQL Timed Challenge',
            'description': 'Isolated test-case validation',
            'time_limit_minutes': 15,
            'questions_to_serve': 3,
            'pass_percentage': 60,
            'randomize_questions': 'on',
        })
        self.assertEqual(resp_create.status_code, 302)
        assessment = CodingAssessment.objects.get(title='Python & SQL Timed Challenge')

        p_py = CodingProblem.objects.create(
            assessment=assessment,
            order=1,
            problem_type=CodingProblem.ProblemType.PYTHON_CODING,
            title='Square Function',
            prompt='Write sq(n)',
            test_cases=[{'label': 'sq(4)', 'assert': 'sq(4) == 16'}],
            marks=40,
        )
        p_sql = CodingProblem.objects.create(
            assessment=assessment,
            order=2,
            problem_type=CodingProblem.ProblemType.SQL_QUERY,
            title='Active Count',
            prompt='Select total active users',
            test_cases=[{
                'label': 'count active',
                'setup_sql': "CREATE TABLE users(id INT, active INT); INSERT INTO users VALUES (1,1),(2,0),(3,1);",
                'expected': [[2]],
            }],
            marks=40,
        )
        p_out = CodingProblem.objects.create(
            assessment=assessment,
            order=3,
            problem_type=CodingProblem.ProblemType.OUTPUT_PREDICTION,
            title='Slice Output',
            prompt="What is 'SkillCraft'[0:5]?",
            expected_output='Skill',
            marks=20,
        )

        # Student runs live test sandbox (safe code passes, unsafe `import os` blocked)
        self.client.force_login(self.student)
        ok_run = self.client.post(
            reverse('assessments:run_coding_test', kwargs={'problem_id': p_py.id}),
            data=json.dumps({'code': 'def sq(n):\n    return n * n'}),
            content_type='application/json',
        )
        self.assertEqual(json.loads(ok_run.content)['execution']['passed'], 1)

        bad_run = self.client.post(
            reverse('assessments:run_coding_test', kwargs={'problem_id': p_py.id}),
            data=json.dumps({'code': 'import os\nos.listdir(".")'}),
            content_type='application/json',
        )
        self.assertIn('SecurityPolicyError', json.loads(bad_run.content)['execution']['output'])

        # Student opens assessment (initializes attempt with randomized question_ids) & submits
        take_get = self.client.get(reverse('assessments:take_coding_assessment', kwargs={'assessment_id': assessment.id}))
        self.assertEqual(take_get.status_code, 200)
        attempt = CodingAssessmentAttempt.objects.get(assessment=assessment, student=self.student)
        self.assertEqual(len(attempt.question_ids), 3)

        sub_resp = self.client.post(reverse('assessments:take_coding_assessment', kwargs={'assessment_id': assessment.id}), {
            f'problem_{p_py.id}': 'def sq(n):\n    return n * n',
            f'problem_{p_sql.id}': 'SELECT COUNT(*) FROM users WHERE active = 1;',
            f'problem_{p_out.id}': 'Skill',
            'auto_submitted': '0',
        })
        self.assertEqual(sub_resp.status_code, 302)
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_submitted)
        self.assertTrue(attempt.passed)
        self.assertEqual(attempt.score, 100)
        self.assertEqual(attempt.percentage, Decimal('100.00'))

        # Another student cannot view this attempt result
        peer = CustomUser.objects.create_user(
            email='peer_code@example.com', username='peer_code', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.client.force_login(peer)
        self.assertEqual(
            self.client.get(reverse('assessments:coding_result', kwargs={'attempt_id': attempt.id})).status_code,
            403,
        )

    def test_assignment_evaluation_validates_max_marks_and_notifies_student(self):
        from django.core import mail
        from core.models import Notification

        asm = Assignment.objects.create(
            course=self.course,
            title='RAG Pipeline Evaluation',
            instructions='Build a chunked vector index and document recall metrics.',
            evaluation_criteria='1. Chunking accuracy (25)\n2. Evaluation script (25)',
            max_marks=50,
            allow_resubmission=True,
            created_by=self.trainer,
        )
        sub = AssignmentSubmission.objects.create(
            assignment=asm,
            student=self.student,
            submission_text='Initial draft submission',
        )

        self.client.force_login(self.trainer)
        # Marks > max_marks should fail form validation without saving
        bad_resp = self.client.post(reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}), {
            'marks_obtained': 75,
            'trainer_feedback': 'Above max marks test',
        })
        self.assertEqual(bad_resp.status_code, 200)
        sub.refresh_from_db()
        self.assertFalse(sub.is_graded)

        # Request resubmission requires feedback & triggers student notification
        mail.outbox = []
        resub_resp = self.client.post(reverse('assessments:grade_submission', kwargs={'submission_id': sub.id}), {
            'marks_obtained': 20,
            'trainer_feedback': 'Add precision/recall evaluation scripts and resubmit.',
            'resubmission_requested': 'on',
        })
        self.assertEqual(resub_resp.status_code, 302)
        sub.refresh_from_db()
        self.assertTrue(sub.resubmission_requested)
        self.assertFalse(sub.is_graded)
        self.assertTrue(
            Notification.objects.filter(
                user=self.student,
                category=Notification.Category.ASSIGNMENT,
                title__icontains='Resubmission Requested',
            ).exists()
        )
        self.assertTrue(len(mail.outbox) >= 1)

    def test_trainer_can_build_timed_exam_and_student_completes_attempt(self):
        from .models import Quiz, QuizQuestion, QuizAttempt

        # Student cannot create or manage quizzes
        self.client.force_login(self.student)
        self.assertNotEqual(self.client.get(reverse('assessments:create_quiz')).status_code, 200)

        # Trainer creates timed exam
        self.client.force_login(self.trainer)
        create_resp = self.client.post(reverse('assessments:create_quiz'), {
            'course': self.course.id,
            'title': 'Module 1 Timed Assessment',
            'description': 'Covers core workflows.',
            'pass_percentage': 60,
            'time_limit_minutes': 15,
        })
        self.assertEqual(create_resp.status_code, 302)
        quiz = Quiz.objects.get(title='Module 1 Timed Assessment')

        # Trainer adds two MCQ questions
        self.client.post(reverse('assessments:manage_quiz', kwargs={'quiz_id': quiz.id}), {
            'action': 'add_question',
            'question_text': 'Which protocol wraps LLM tool calls?',
            'option_a': 'JSON Schema',
            'option_b': 'FTP',
            'option_c': 'SMTP',
            'option_d': 'POP3',
            'correct_option': 'A',
            'explanation': 'Structured JSON schema validates tool inputs.',
            'topic_tag': 'Tool Calling',
            'marks': 5,
            'order': 1,
        })
        self.assertEqual(quiz.questions.count(), 1)
        q1 = quiz.questions.first()

        # Enrolled student opens timed exam & sees countdown timer + submits answer
        self.client.force_login(self.student)
        get_exam = self.client.get(reverse('assessments:quiz_attempt', kwargs={'quiz_id': quiz.id}))
        self.assertEqual(get_exam.status_code, 200)
        self.assertContains(get_exam, 'examCountdown')
        self.assertIn(f'quiz_start_{quiz.id}', self.client.session)

        post_exam = self.client.post(reverse('assessments:quiz_attempt', kwargs={'quiz_id': quiz.id}), {
            f'question_{q1.id}': 'A',
            'auto_submitted': '0',
        })
        self.assertEqual(post_exam.status_code, 302)
        attempt = QuizAttempt.objects.filter(quiz=quiz, student=self.student).first()
        self.assertIsNotNone(attempt)
        self.assertTrue(attempt.passed)
        self.assertEqual(attempt.score, 5)
