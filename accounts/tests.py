from django.test import TestCase, Client
from django.urls import reverse
from .models import CustomUser, StudentPortfolio


class AccountsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student = CustomUser.objects.create_user(
            email='teststudent@example.com',
            username='teststudent',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            first_name='Test',
            last_name='Student',
            is_verified=True,
            phone_number='+16505551234'
        )
        self.trainer = CustomUser.objects.create_user(
            email='testtrainer@example.com',
            username='testtrainer',
            password='Password123!',
            role=CustomUser.Role.TRAINER,
            first_name='Test',
            last_name='Trainer'
        )
        self.admin = CustomUser.objects.create_superuser(
            email='testadmin@example.com',
            username='testadmin',
            password='Password123!'
        )

    def test_student_registration(self):
        resp = self.client.post(reverse('accounts:register'), {
            'email': 'newstudent@example.com',
            'username': 'newstudent',
            'first_name': 'New',
            'last_name': 'User',
            'password': 'StrongPassword123!',
            'confirm_password': 'StrongPassword123!',
            'target_job_role': 'AI Developer'
        })
        self.assertEqual(resp.status_code, 302)
        user = CustomUser.objects.get(email='newstudent@example.com')
        self.assertTrue(user.is_student)
        self.assertEqual(user.student_profile.target_job_role, 'AI Developer')

    def test_student_login(self):
        resp = self.client.post(reverse('accounts:login'), {
            'email': 'teststudent@example.com',
            'password': 'Password123!'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('core:dashboard_router'))

        authenticated_login = self.client.get(reverse('accounts:login'))
        self.assertEqual(authenticated_login.status_code, 302)
        self.assertEqual(authenticated_login.url, reverse('core:dashboard_router'))

    def test_student_login_navigation_action(self):
        response = self.client.get(reverse('core:home'))
        content = response.content.decode()

        self.assertContains(response, reverse('accounts:login'))
        self.assertContains(response, 'student-login-btn')
        self.assertContains(response, 'bi-mortarboard-fill')
        self.assertLess(content.index('Student Login'), content.index('Trainer Portal'))
        self.assertLess(content.index('Trainer Portal'), content.index('Register'))

        dashboard_response = self.client.get(reverse('accounts:student_dashboard'))
        self.assertEqual(dashboard_response.status_code, 302)
        self.assertEqual(
            dashboard_response.url,
            f"{reverse('accounts:login')}?next={reverse('accounts:student_dashboard')}",
        )

    def test_trainer_login(self):
        resp = self.client.post(reverse('accounts:trainer_login'), {
            'email': 'testtrainer@example.com',
            'password': 'Password123!'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse('accounts:trainer_dashboard'))

    def test_student_cannot_access_trainer_portal(self):
        # A normal student trying to log into the trainer portal should be rejected
        resp = self.client.post(reverse('accounts:trainer_login'), {
            'email': 'teststudent@example.com',
            'password': 'Password123!'
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Access denied")

    def test_student_portfolio_builder_visibility_and_auto_integrations(self):
        from courses.models import CourseCategory, Course
        from certificates.models import Certificate
        from assessments.models import PracticalProject, StudentProjectSubmission

        cat = CourseCategory.objects.create(name='AI Portfolio Track')
        course = Course.objects.create(title='Agentic Systems', category=cat, trainer=self.trainer, is_published=True)
        Certificate.objects.create(user=self.student, course=course, certificate_code='CERT-PORT-001', is_valid=True)
        proj = PracticalProject.objects.create(
            course=course, domain=PracticalProject.Domain.AGENTIC_AI, title='Tool Calling Coordinator', description='Capstone'
        )
        StudentProjectSubmission.objects.create(
            project=proj, student=self.student, github_url='https://github.com/student/coord', status=StudentProjectSubmission.Status.APPROVED
        )

        # Student builds portfolio as PUBLIC with hidden email
        self.client.force_login(self.student)
        self.client.post(reverse('accounts:portfolio_builder'), {
            'slug': 'test-student-ai',
            'headline': 'Python & Agentic AI Developer',
            'bio': 'Building intelligent backends.',
            'skills': 'Python, Django, MySQL, Agentic AI',
            'education': 'B.Tech CSE',
            'custom_projects_text': 'PDF RAG QA | Python, FAISS | Indexed docs | https://github.com/student/rag | https://demo.example.com',
            'visibility': StudentPortfolio.Visibility.PUBLIC,
            'include_lms_projects': 'on',
            'include_certificates': 'on',
        })
        portfolio = StudentPortfolio.objects.get(student=self.student)
        self.assertEqual(portfolio.slug, 'test-student-ai')

        # Anonymous public visitor sees projects & cert, NOT hidden email
        self.client.logout()
        pub_resp = self.client.get(reverse('accounts:public_portfolio', kwargs={'slug': 'test-student-ai'}))
        self.assertEqual(pub_resp.status_code, 200)
        self.assertContains(pub_resp, 'PDF RAG QA')
        self.assertContains(pub_resp, 'Tool Calling Coordinator')
        self.assertContains(pub_resp, 'CERT-PORT-001')
        self.assertNotContains(pub_resp, 'teststudent@example.com')

        # Switching visibility to PRIVATE blocks anonymous access (404), keeps owner & trainer access
        portfolio.visibility = StudentPortfolio.Visibility.PRIVATE
        portfolio.save()
        self.assertEqual(self.client.get(reverse('accounts:public_portfolio', kwargs={'slug': 'test-student-ai'})).status_code, 404)

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('accounts:public_portfolio', kwargs={'slug': 'test-student-ai'})).status_code, 200)

    def test_learning_data_export_pdf_csv_json_privacy_and_expiration(self):
        import json
        from datetime import timedelta
        from django.utils import timezone
        from courses.models import CourseCategory, Course
        from enrollments.models import Enrollment
        from .models import DataExportAudit

        other = CustomUser.objects.create_user(
            email='other_exp@example.com', username='other_exp', password='Password123!', role=CustomUser.Role.STUDENT
        )
        cat = CourseCategory.objects.create(name='Export Track')
        course = Course.objects.create(title='Data Privacy Course', category=cat, trainer=self.trainer, is_published=True)
        Enrollment.objects.create(user=self.student, course=course, is_active=True)

        self.client.force_login(self.student)
        for fmt in ['JSON', 'CSV', 'PDF']:
            resp = self.client.post(reverse('accounts:export_data'), {'export_format': fmt})
            self.assertEqual(resp.status_code, 302)
            dl_resp = self.client.get(resp['Location'])
            self.assertEqual(dl_resp.status_code, 200)
            if fmt == 'JSON':
                parsed = json.loads(dl_resp.content)
                self.assertEqual(parsed['student_profile']['email'], self.student.email)
                self.assertEqual(parsed['enrollments'][0]['course'], 'Data Privacy Course')
                self.assertNotIn('password', dl_resp.content.decode('utf-8').lower())

        audit = DataExportAudit.objects.filter(student=self.student).first()
        self.assertGreaterEqual(audit.download_count, 1)

        # Cross-user download blocked (403)
        self.client.force_login(other)
        self.assertEqual(
            self.client.get(reverse('accounts:download_learning_data', kwargs={'token': audit.download_token})).status_code,
            403,
        )

        # Expired link rejected cleanly (410)
        self.client.force_login(self.student)
        audit.expires_at = timezone.now() - timedelta(minutes=1)
        audit.save(update_fields=['expires_at'])
        self.assertEqual(
            self.client.get(reverse('accounts:download_learning_data', kwargs={'token': audit.download_token})).status_code,
            410,
        )

    def test_user_timezone_preference_and_middleware(self):
        self.client.force_login(self.student)
        self.client.post(reverse('accounts:profile'), {
            'first_name': 'Test',
            'last_name': 'Student',
            'phone_number': '+16505551234',
            'timezone': 'America/New_York',
            'reminder_minutes_before': 45,
            'headline': 'Developer',
        })
        self.student.refresh_from_db()
        self.assertEqual(self.student.timezone, 'America/New_York')
        self.assertEqual(self.student.reminder_minutes_before, 45)
        self.assertEqual(self.client.get(reverse('accounts:profile')).status_code, 200)

    def test_student_registration_links_visible_on_public_pages(self):
        register_url = reverse('accounts:register')
        home_resp = self.client.get(reverse('core:home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, register_url)
        for label in (
            'Register',
            'Student Login',
            'Trainer Portal',
            'About Trainer',
            'Courses',
            'Combo Package',
            'Live Classes',
            'AI Mentor',
            'Careers',
            'Enquiry',
            'Blog',
            'Contact Us',
            'FAQ',
        ):
            self.assertContains(home_resp, label)

        login_resp = self.client.get(reverse('accounts:login'))
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, register_url)

        trainer_login_resp = self.client.get(reverse('accounts:trainer_login'))
        self.assertEqual(trainer_login_resp.status_code, 200)
        self.assertContains(trainer_login_resp, register_url)

        reg_page = self.client.get(register_url)
        self.assertEqual(reg_page.status_code, 200)
        self.assertContains(reg_page, 'Candidate Registration')
        self.assertContains(reg_page, 'Candidate Sign Up')
