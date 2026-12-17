import json
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import Course, CourseCategory, ComboPackage, Module, Lesson
from enrollments.models import Enrollment
from assessments.models import Quiz, QuizAttempt, Assignment, AssignmentSubmission
from .services import ChatbotService
from .models import KnowledgeDocument


class ChatbotRAGTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student = CustomUser.objects.create_user(
            email='student_rag@example.com',
            username='student_rag',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            first_name='Aria'
        )
        self.category = CourseCategory.objects.create(name='AI Engineering')
        self.course = Course.objects.create(
            title='Agentic AI',
            category=self.category,
            price=Decimal('5000.00'),
            is_published=True
        )
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)

    def test_chatbot_answers_pricing_accurately(self):
        answer, sources = ChatbotService.answer_query(None, "What is the price of your courses?")
        self.assertIn("5,000", answer)
        self.assertIn("20,000", answer)

    def test_chatbot_personalized_student_progress_isolation(self):
        # Authenticated student asks about their learning progress
        answer, sources = ChatbotService.answer_query(self.student, "How much of my courses have I completed?")
        self.assertIn("Agentic AI", answer)
        self.assertIn("progress", answer.lower())

    def test_chatbot_api_endpoint(self):
        self.client.force_login(self.student)
        resp = self.client.post(
            reverse('chatbot:api_message'),
            data=json.dumps({'message': 'Tell me about the combo package'}),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data['status'], 'success')
        self.assertIn('response', data)

    def test_personalized_weak_topic_diagnosis_recommendations_and_privacy(self):
        # Create course lesson, quiz, and assignment with low score for student
        mod = Module.objects.create(course=self.course, title='ReAct Loops', order=1)
        les = Lesson.objects.create(module=mod, title='Python OOP & Decorators Revision', order=1)
        quiz = Quiz.objects.create(course=self.course, title='Python OOP Quiz', pass_percentage=70)
        QuizAttempt.objects.create(
            quiz=quiz, student=self.student, score=2, total_marks=10, percentage=Decimal('20.00'), passed=False
        )
        asm = Assignment.objects.create(course=self.course, title='Build Tool Wrapper', instructions='Write clean tools', max_marks=100)
        AssignmentSubmission.objects.create(
            assignment=asm, student=self.student, marks_obtained=40, is_graded=True
        )

        # Create confidential low score for another student
        other_student = CustomUser.objects.create_user(
            email='secret_peer@example.com', username='secret_peer', password='Password123!', role=CustomUser.Role.STUDENT
        )
        other_quiz = Quiz.objects.create(course=self.course, title='Confidential Secret Topic Quiz', pass_percentage=70)
        QuizAttempt.objects.create(
            quiz=other_quiz, student=other_student, score=1, total_marks=10, percentage=Decimal('10.00'), passed=False
        )

        answer, sources = ChatbotService.answer_query(
            self.student, "Analyze my weak topics and recommend lessons and practice questions"
        )
        self.assertIn('Python OOP Quiz', answer)
        self.assertIn('Python OOP & Decorators Revision', answer)
        self.assertIn('Practice Questions', answer)
        self.assertNotIn('Confidential Secret Topic Quiz', answer)

        priv_ans, _ = ChatbotService.answer_query(self.student, "Tell me other student score")
        self.assertIn('privacy', priv_ans.lower())

        # Verify chat UI includes Learning Pulse banner
        self.client.force_login(self.student)
        page_resp = self.client.get(reverse('chatbot:chat'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'Personal Learning Pulse')

    def test_course_specific_tutor_code_reviewer_and_communication_coach(self):
        mod = Module.objects.create(course=self.course, title='Tool Calling Module', order=1)
        Lesson.objects.create(module=mod, title='Structured JSON Function Calling', order=1, is_published=True)
        paid_only_course = Course.objects.create(
            title='Private Course Not Enrolled', category=self.category, price=Decimal('5000.00'), is_published=True
        )
        paid_mod = Module.objects.create(course=paid_only_course, title='Secret Module Title', order=1)
        Lesson.objects.create(module=paid_mod, title='Secret Paid Lesson', order=1, is_published=True)

        self.client.force_login(self.student)

        # 1. Enrolled course-specific AI tutor exposes real modules cleanly
        tutor_resp = self.client.post(
            reverse('chatbot:api_message'),
            data=json.dumps({'message': 'What topics are covered in this course?', 'course_id': self.course.id}),
            content_type='application/json',
        )
        self.assertEqual(tutor_resp.status_code, 200)
        tutor_data = tutor_resp.json()
        self.assertIn('Tool Calling Module', tutor_data['response'])

        # Unenrolled course tutor only exposes public overview, not internal modules
        locked_resp = self.client.post(
            reverse('chatbot:api_message'),
            data=json.dumps({'message': 'Show lessons', 'course_id': paid_only_course.id}),
            content_type='application/json',
        )
        self.assertEqual(locked_resp.status_code, 200)
        self.assertNotIn('Secret Module Title', locked_resp.json()['response'])

        # 2. Student dashboard surfaces AI Personalized Learning Recommendations
        dash_resp = self.client.get(reverse('accounts:student_dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'AI Personalized Learning Recommendations')

        # 3. AI Code Reviewer detects anti-patterns and syntax issues
        tools_page = self.client.get(reverse('chatbot:tools'))
        self.assertEqual(tools_page.status_code, 200)
        review_resp = self.client.post(
            reverse('chatbot:api_review_code'),
            data=json.dumps({'language': 'python', 'code': 'def run(x):\n    try:\n        return eval(x)\n    except:\n        return None'}),
            content_type='application/json',
        )
        self.assertEqual(review_resp.status_code, 200)
        rev = review_resp.json()['review']
        self.assertTrue(any('eval()' in item for item in rev['issues']))
        self.assertTrue(any('except:' in item for item in rev['issues']))

        # 4. AI Communication Coach evaluates fillers and STAR criteria
        coach_resp = self.client.post(
            reverse('chatbot:api_coach_communication'),
            data=json.dumps({
                'prompt_topic': 'Project Pitch',
                'speech_text': 'Um, I basically built a Django RAG project and improved accuracy by 25% for users.',
            }),
            content_type='application/json',
        )
        self.assertEqual(coach_resp.status_code, 200)
        coaching = coach_resp.json()['coaching']
        self.assertGreaterEqual(coaching['filler_count'], 2)
        self.assertIn('Measurable Result', coaching['star_detected'])
