from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from assessments.models import Quiz, QuizAttempt
from courses.models import Course, CourseCategory, Module, Lesson
from enrollments.models import Enrollment
from progress.models import LessonProgress
from .models import Certificate
from .pdf_generator import generate_certificate_pdf
from .services import (
    CertificateDuplicateError,
    CertificateEligibilityError,
    CertificateEligibilityService,
)


class CertificateTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student = CustomUser.objects.create_user(
            email='student_cert@example.com',
            username='student_cert',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            first_name='Sarah',
            last_name='Connor'
        )
        self.category = CourseCategory.objects.create(name='AI')
        self.course = Course.objects.create(
            title='Deep Learning Mastery',
            category=self.category,
            price=Decimal('5000.00'),
            is_published=True
        )
        self.cert = Certificate.objects.create(
            certificate_code='SC-TEST-9999',
            user=self.student,
            course=self.course
        )

    def _make_eligible(self):
        Enrollment.objects.create(user=self.student, course=self.course)
        module = Module.objects.create(course=self.course, title='Core Module')
        lesson = Lesson.objects.create(module=module, title='Core Lesson')
        LessonProgress.objects.create(
            user=self.student,
            lesson=lesson,
            is_completed=True,
        )
        final_quiz = Quiz.objects.create(
            course=self.course,
            title='Final Assessment',
            module=None,
        )
        QuizAttempt.objects.create(
            quiz=final_quiz,
            student=self.student,
            score=8,
            total_marks=10,
            percentage=Decimal('80.00'),
            passed=True,
        )

    def test_pdf_generation_returns_valid_bytes(self):
        pdf_bytes = generate_certificate_pdf(self.cert)
        self.assertTrue(isinstance(pdf_bytes, bytes))
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertIn(b'SARAH CONNOR', pdf_bytes)
        self.assertIn(b'Deep Learning Mastery', pdf_bytes)
        self.assertIn(b'C. Vishnu Nandan', pdf_bytes)
        self.assertIn(b'Private institute-issued', pdf_bytes)

    def test_public_certificate_verification_page(self):
        resp = self.client.get(reverse('certificates:verify', kwargs={'code': self.cert.verification_token}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Sarah Connor')
        self.assertContains(resp, 'Deep Learning Mastery')
        self.assertContains(resp, 'SC-TEST-9999')

    def test_legacy_certificate_code_redirects_to_secure_token(self):
        resp = self.client.get(reverse('certificates:verify', kwargs={'code': self.cert.certificate_code}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, self.cert.get_absolute_url())

    def test_download_certificate_pdf_authenticated(self):
        self.client.force_login(self.student)
        resp = self.client.get(reverse('certificates:download', kwargs={'code': self.cert.certificate_code}))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')

    def test_student_cannot_download_another_students_certificate(self):
        other = CustomUser.objects.create_user(
            email='other_cert@example.com',
            username='other_cert',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
        )
        self.client.force_login(other)
        resp = self.client.get(reverse('certificates:download', kwargs={'code': self.cert.certificate_code}))
        self.assertEqual(resp.status_code, 403)

    def test_revoked_certificate_public_page_shows_revoked_status(self):
        admin = CustomUser.objects.create_superuser(
            email='admin_revoke@example.com',
            username='admin_revoke',
            password='Password123!',
        )
        CertificateEligibilityService.revoke(
            self.cert,
            actor=admin,
            reason='Certificate data correction',
        )
        resp = self.client.get(
            reverse('certificates:verify', kwargs={'code': self.cert.verification_token})
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'REVOKED CERTIFICATE')
        self.assertNotContains(resp, 'Certificate data correction')

    def test_admin_can_manage_certificates_and_requirements(self):
        admin = CustomUser.objects.create_superuser(
            email='admin_manage@example.com',
            username='admin_manage',
            password='Password123!',
        )
        self.client.force_login(admin)

        manage_resp = self.client.get(reverse('certificates:manage'))
        self.assertEqual(manage_resp.status_code, 200)
        self.assertContains(manage_resp, 'Certificate Management')

        requirement_resp = self.client.post(
            reverse('certificates:manage'),
            {
                'action': 'save_requirement',
                'course_id': self.course.id,
                'is_enabled': 'on',
                'required_lesson_completion_percentage': '90',
                'require_mandatory_assignments': 'on',
                'minimum_quiz_score': '70',
                'require_final_assessment': 'on',
                'require_final_project_approval': '',
            },
        )
        self.assertEqual(requirement_resp.status_code, 302)
        requirement = self.course.certificate_requirement
        self.assertEqual(requirement.required_lesson_completion_percentage, Decimal('90.00'))
        self.assertEqual(requirement.minimum_quiz_score, Decimal('70.00'))

    def test_eligible_student_receives_certificate_and_duplicate_is_prevented(self):
        self.cert.delete()
        self._make_eligible()
        certificate = CertificateEligibilityService.issue(self.student, self.course, actor=self.student)

        self.assertTrue(certificate.is_active)
        self.assertTrue(certificate.verification_token)
        self.assertEqual(certificate.assessment_status, 'COMPLETED')
        with self.assertRaises(CertificateDuplicateError):
            CertificateEligibilityService.issue(self.student, self.course, actor=self.student)

    def test_ineligible_student_cannot_receive_certificate(self):
        self.cert.delete()
        Enrollment.objects.create(user=self.student, course=self.course)
        result = CertificateEligibilityService.evaluate(self.student, self.course)

        self.assertFalse(result.eligible)
        self.assertTrue(result.reasons)
        with self.assertRaises(CertificateEligibilityError):
            CertificateEligibilityService.issue(self.student, self.course, actor=self.student)

    def test_revoke_and_reissue_create_audit_trail(self):
        self.cert.delete()
        self._make_eligible()
        original = CertificateEligibilityService.issue(self.student, self.course, actor=self.student)
        admin = CustomUser.objects.create_superuser(
            email='admin_cert@example.com',
            username='admin_cert',
            password='Password123!',
        )

        CertificateEligibilityService.revoke(original, actor=admin, reason='Data correction')
        original.refresh_from_db()
        self.assertEqual(original.status, Certificate.Status.REVOKED)

        replacement = CertificateEligibilityService.reissue(
            original,
            actor=admin,
            reason='Corrected student name',
        )
        replacement.refresh_from_db()
        self.assertTrue(replacement.is_active)
        self.assertEqual(replacement.reissue_of, original)
        self.assertEqual(replacement.reissue_count, 1)
        self.assertEqual(replacement.audit_logs.count(), 1)
