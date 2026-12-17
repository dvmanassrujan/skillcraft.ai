from decimal import Decimal
from django.test import TestCase
from django.db import IntegrityError
from accounts.models import CustomUser
from courses.models import CourseCategory, Course
from enrollments.models import Enrollment


class EnrollmentTests(TestCase):
    def setUp(self):
        self.student = CustomUser.objects.create_user(
            email='enroll_student@example.com',
            username='enroll_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.category = CourseCategory.objects.create(name='Data Science')
        self.course = Course.objects.create(
            title='Machine Learning Fundamentals',
            category=self.category,
            price=Decimal('5000.00'),
            is_published=True
        )

    def test_enrollment_creation(self):
        enrollment = Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.PAID_INDIVIDUAL,
            is_active=True
        )
        self.assertTrue(enrollment.is_active)
        self.assertEqual(enrollment.course, self.course)
        self.assertEqual(enrollment.user, self.student)

    def test_duplicate_enrollment_prevention(self):
        Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.PAID_INDIVIDUAL,
            is_active=True
        )
        with self.assertRaises(IntegrityError):
            Enrollment.objects.create(
                user=self.student,
                course=self.course,
                enrollment_type=Enrollment.EnrollmentType.COMPLIMENTARY_ADMIN,
                is_active=True
            )

    def test_complimentary_enrollment(self):
        enrollment = Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.COMPLIMENTARY_ADMIN,
            is_active=True
        )
        self.assertEqual(enrollment.enrollment_type, Enrollment.EnrollmentType.COMPLIMENTARY_ADMIN)
        self.assertTrue(enrollment.is_active)

    def test_course_prerequisites_diagnostic_and_admin_override(self):
        from django.test import Client
        from django.urls import reverse
        from assessments.models import Quiz, QuizQuestion

        client = Client()
        admin = CustomUser.objects.create_superuser(
            email='admin_enr@example.com', username='admin_enr', password='Password123!'
        )
        py_course = Course.objects.create(
            title='Python Fundamentals Prep',
            category=self.category,
            price=Decimal('5000.00'),
            is_published=True,
        )
        self.course.prerequisite_courses.add(py_course)
        diag_quiz = Quiz.objects.create(
            course=self.course,
            title='ML Readiness Diagnostic',
            is_diagnostic=True,
            pass_percentage=60,
        )
        q1 = QuizQuestion.objects.create(
            quiz=diag_quiz,
            question_text='Which library provides ndarray?',
            option_a='NumPy', option_b='Flask', option_c='SQLite', option_d='HTML',
            correct_option='A',
            topic_tag='NumPy & Pandas',
            recommended_course=py_course,
            order=1,
        )

        # Student missing prerequisite is blocked from checkout cleanly (not rejected permanently)
        client.force_login(self.student)
        checkout_resp = client.get(reverse('payments:checkout_course', kwargs={'slug': self.course.slug}))
        self.assertEqual(checkout_resp.status_code, 302)

        # Prospective student CAN take diagnostic quiz before enrolling; failing shows topic recommendations
        fail_resp = client.post(reverse('assessments:quiz_attempt', kwargs={'quiz_id': diag_quiz.id}), {
            f'question_{q1.id}': 'B',
        }, follow=True)
        self.assertEqual(fail_resp.status_code, 200)
        self.assertContains(fail_resp, 'NumPy &amp; Pandas')
        self.assertContains(fail_resp, 'Python Fundamentals Prep')

        # Admin grants prerequisite override (also verify student blocked from manage_waitlists)
        self.assertEqual(client.get(reverse('enrollments:manage_waitlists')).status_code, 302)
        client.force_login(admin)
        client.post(reverse('enrollments:manage_waitlists'), {
            'action': 'grant_prereq_override',
            'student_email': self.student.email,
            'course_id': self.course.id,
            'reason': 'Industry Python verified',
        })

        # Checkout succeeds after override
        client.force_login(self.student)
        with self.settings(RAZORPAY_KEY_ID='rzp_test_placeholder_key'):
            ok_resp = client.get(reverse('payments:checkout_course', kwargs={'slug': self.course.slug}))
        self.assertEqual(ok_resp.status_code, 200)

    def test_capacity_limit_waitlist_expiration_decline_and_promotion(self):
        from datetime import timedelta
        from django.test import Client
        from django.urls import reverse
        from django.utils import timezone
        from enrollments.models import WaitlistEntry, EnrollmentAuditLog
        from enrollments.services import CapacityWaitlistService

        s2 = CustomUser.objects.create_user(
            email='wait2@example.com', username='wait2', password='Password123!', role=CustomUser.Role.STUDENT
        )
        s3 = CustomUser.objects.create_user(
            email='wait3@example.com', username='wait3', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.course.max_capacity = 1
        self.course.save(update_fields=['max_capacity'])

        seat1 = Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.PAID_INDIVIDUAL,
            is_active=True,
        )

        # Course full -> checkout redirects s2; s2 and s3 join waitlist in FIFO order
        c = Client()
        c.force_login(s2)
        self.assertEqual(c.get(reverse('payments:checkout_course', kwargs={'slug': self.course.slug})).status_code, 302)
        c.post(reverse('enrollments:join_waitlist', kwargs={'slug': self.course.slug}))
        c.post(reverse('enrollments:join_waitlist', kwargs={'slug': self.course.slug}))  # duplicate prevented
        self.assertEqual(WaitlistEntry.objects.filter(user=s2, course=self.course).count(), 1)

        c.force_login(s3)
        c.post(reverse('enrollments:join_waitlist', kwargs={'slug': self.course.slug}))
        w2 = WaitlistEntry.objects.get(user=s2, course=self.course)
        w3 = WaitlistEntry.objects.get(user=s3, course=self.course)
        self.assertEqual(w2.queue_position, 1)
        self.assertEqual(w3.queue_position, 2)

        # Open a seat -> FIFO promotes s2 to OFFERED
        seat1.is_active = False
        seat1.save(update_fields=['is_active'])
        CapacityWaitlistService.expire_stale_offers_and_promote(self.course)
        w2.refresh_from_db()
        w3.refresh_from_db()
        self.assertEqual(w2.status, WaitlistEntry.Status.OFFERED)
        self.assertEqual(w3.status, WaitlistEntry.Status.WAITING)

        # s2 declines -> auto-promotes s3 to OFFERED
        c.force_login(s2)
        c.post(reverse('enrollments:decline_waitlist_offer', kwargs={'entry_id': w2.id}))
        w2.refresh_from_db()
        w3.refresh_from_db()
        self.assertEqual(w2.status, WaitlistEntry.Status.DECLINED)
        self.assertEqual(w3.status, WaitlistEntry.Status.OFFERED)

        # Expired offer for s3 transitions to EXPIRED cleanly
        WaitlistEntry.objects.filter(id=w3.id).update(offer_expires_at=timezone.now() - timedelta(minutes=5))
        CapacityWaitlistService.expire_stale_offers_and_promote(self.course)
        w3.refresh_from_db()
        self.assertEqual(w3.status, WaitlistEntry.Status.EXPIRED)
        self.assertTrue(EnrollmentAuditLog.objects.filter(course=self.course, action=EnrollmentAuditLog.Action.OFFER_EXPIRED).exists())
