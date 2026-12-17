import hmac
import hashlib
import json
from decimal import Decimal
from unittest.mock import MagicMock, patch
from django.conf import settings
from django.core import mail
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import Course, CourseCategory, ComboPackage
from enrollments.models import Enrollment
from datetime import timedelta
from django.utils import timezone
from .models import Order, Payment, Coupon, ReferralCode, ReferralUsage
from .services import PaymentService, DiscountService


class PaymentAndEnrollmentTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student = CustomUser.objects.create_user(
            email='student_pay@example.com',
            username='student_pay',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            is_verified=True,
            phone_number='+16505551234'
        )
        self.client.force_login(self.student)
        self.category = CourseCategory.objects.create(name='Databases')
        self.course = Course.objects.create(
            title='MySQL Deep Dive',
            category=self.category,
            price=Decimal('5000.00'),
            is_published=True
        )

    def test_course_order_creation_validates_backend_price(self):
        resp = self.client.get(reverse('payments:checkout_course', kwargs={'slug': self.course.slug}))
        self.assertEqual(resp.status_code, 200)
        order = Order.objects.get(user=self.student, course=self.course)
        self.assertEqual(order.total_amount, Decimal('5000.00'))
        self.assertEqual(order.status, Order.Status.PENDING)

    def test_successful_payment_verification_activates_enrollment(self):
        order = Order.objects.create(
            order_number='ORD-TEST-001',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            razorpay_order_id='order_mock_123',
            status=Order.Status.PENDING
        )

        import hmac
        import hashlib
        from django.conf import settings
        key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', 'placeholder_secret')
        valid_sig = hmac.new(key_secret.encode(), b"order_mock_123|pay_mock_456", hashlib.sha256).hexdigest()

        resp = self.client.post(
            reverse('payments:verify_payment_api'),
            data=json.dumps({
                'order_number': order.order_number,
                'razorpay_order_id': 'order_mock_123',
                'razorpay_payment_id': 'pay_mock_456',
                'razorpay_signature': valid_sig
            }),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.COMPLETED)
        self.assertTrue(Enrollment.objects.filter(user=self.student, course=self.course, is_active=True).exists())

    def test_duplicate_enrollment_prevention(self):
        # Create active enrollment
        Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.PAID_INDIVIDUAL
        )
        # Attempt to checkout again should redirect with notice
        resp = self.client.get(reverse('payments:checkout_course', kwargs={'slug': self.course.slug}))
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse('accounts:student_dashboard'))

    @override_settings(EMAIL_BACKEND='core.email_backend.GmailOAuth2EmailBackend')
    @patch('core.email_backend.send_raw_via_gmail_api')
    @patch('core.email_backend.load_gmail_credentials')
    def test_receipt_sent_flag_and_message_id_updated_after_gmail_success(self, mock_load_creds, mock_send_raw):
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_load_creds.return_value = mock_creds
        mock_send_raw.return_value = {'id': 'gmail_rcpt_999', 'threadId': 'thr_999'}

        order = Order.objects.create(
            order_number='ORD-RCPT-001',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            razorpay_order_id='order_rcpt_123',
            status=Order.Status.PENDING
        )
        key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', 'placeholder_secret')
        valid_sig = hmac.new(key_secret.encode(), b"order_rcpt_123|pay_rcpt_456", hashlib.sha256).hexdigest()

        resp = self.client.post(
            reverse('payments:verify_payment_api'),
            data=json.dumps({
                'order_number': order.order_number,
                'razorpay_order_id': 'order_rcpt_123',
                'razorpay_payment_id': 'pay_rcpt_456',
                'razorpay_signature': valid_sig
            }),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['receipt_sent'])
        self.assertEqual(resp.json()['receipt_message_id'], 'gmail_rcpt_999')
        payment = Payment.objects.get(order=order)
        self.assertTrue(payment.receipt_sent)
        self.assertEqual(payment.receipt_message_id, 'gmail_rcpt_999')
        self.assertIsNotNone(payment.receipt_sent_at)
        self.assertEqual(payment.receipt_error, '')
        mock_send_raw.assert_called_once()

    @override_settings(EMAIL_BACKEND='core.email_backend.GmailOAuth2EmailBackend')
    @patch('core.email_backend.load_gmail_credentials', return_value=None)
    def test_receipt_sent_remains_false_when_gmail_api_fails(self, mock_load_creds):
        order = Order.objects.create(
            order_number='ORD-RCPT-FAIL-001',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            razorpay_order_id='order_rcpt_fail_123',
            status=Order.Status.PENDING
        )
        key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', 'placeholder_secret')
        valid_sig = hmac.new(key_secret.encode(), b"order_rcpt_fail_123|pay_rcpt_fail_456", hashlib.sha256).hexdigest()

        resp = self.client.post(
            reverse('payments:verify_payment_api'),
            data=json.dumps({
                'order_number': order.order_number,
                'razorpay_order_id': 'order_rcpt_fail_123',
                'razorpay_payment_id': 'pay_rcpt_fail_456',
                'razorpay_signature': valid_sig
            }),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()['receipt_sent'])
        self.assertEqual(resp.json()['receipt_message_id'], '')
        payment = Payment.objects.get(order=order)
        self.assertFalse(payment.receipt_sent)
        self.assertEqual(payment.receipt_message_id, '')
        self.assertNotEqual(payment.receipt_error, '')

    def test_failed_signature_does_not_generate_receipt(self):
        order = Order.objects.create(
            order_number='ORD-SIG-FAIL-001',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            razorpay_order_id='order_sig_fail_123',
            status=Order.Status.PENDING
        )
        resp = self.client.post(
            reverse('payments:verify_payment_api'),
            data=json.dumps({
                'order_number': order.order_number,
                'razorpay_order_id': 'order_sig_fail_123',
                'razorpay_payment_id': 'pay_sig_fail_456',
                'razorpay_signature': 'invalid_signature'
            }),
            content_type='application/json'
        )
        self.assertEqual(resp.status_code, 400)
        payment = Payment.objects.get(order=order)
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.assertFalse(payment.receipt_sent)
        self.assertEqual(len(mail.outbox), 0)

    def test_download_receipt_pdf_enforces_ownership(self):
        order = Order.objects.create(
            order_number='ORD-PDF-001',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            razorpay_order_id='order_pdf_123',
            status=Order.Status.COMPLETED,
        )
        Payment.objects.create(
            order=order,
            user=self.student,
            amount=Decimal('5000.00'),
            currency='INR',
            razorpay_payment_id='pay_pdf_456',
            status=Payment.Status.SUCCESS,
        )
        resp_owner = self.client.get(reverse('payments:download_receipt', kwargs={'order_id': order.id}))
        self.assertEqual(resp_owner.status_code, 200)
        self.assertEqual(resp_owner['Content-Type'], 'application/pdf')
        self.assertTrue(resp_owner.content.startswith(b'%PDF'))
        self.assertIn(b'C. Vishnu Nandan', resp_owner.content)
        self.assertIn(b'CEO & Trainer', resp_owner.content)

        other = CustomUser.objects.create_user(
            email='other_pay@example.com',
            username='other_pay',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
        )
        self.client.force_login(other)
        resp_other = self.client.get(reverse('payments:download_receipt', kwargs={'order_id': order.id}))
        self.assertEqual(resp_other.status_code, 403)

    def test_coupon_and_referral_server_side_validation_and_redemption(self):
        admin = CustomUser.objects.create_superuser(email='cp_admin@example.com', username='cp_admin', password='Password123!')
        referrer = CustomUser.objects.create_user(
            email='referrer@example.com', username='referrer', password='Password123!', role=CustomUser.Role.STUDENT
        )

        # Student cannot access coupon management
        self.client.force_login(self.student)
        self.assertNotEqual(self.client.get(reverse('payments:manage_coupons')).status_code, 200)

        # Admin creates active 20% coupon and expired coupon
        self.client.force_login(admin)
        self.client.post(reverse('payments:manage_coupons'), {
            'action': 'create',
            'code': 'SAVE20',
            'discount_type': Coupon.DiscountType.PERCENTAGE,
            'discount_value': '20',
            'scope': Coupon.Scope.ALL,
            'max_uses': 5,
        })
        Coupon.objects.create(
            code='EXPIRED10',
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal('10.00'),
            expires_at=timezone.now() - timedelta(days=1),
            is_active=True,
        )

        # Student applies SAVE20 at checkout -> 5000 - 20% = 4000
        self.client.force_login(self.student)
        self.client.get(reverse('payments:checkout_course', kwargs={'slug': self.course.slug}))
        self.client.post(reverse('payments:checkout_course', kwargs={'slug': self.course.slug}), {
            'action': 'apply_code',
            'promo_code': 'save20',
        })
        order = Order.objects.get(user=self.student, course=self.course, status=Order.Status.PENDING)
        self.assertEqual(order.original_amount, Decimal('5000.00'))
        self.assertEqual(order.discount_amount, Decimal('1000.00'))
        self.assertEqual(order.total_amount, Decimal('4000.00'))

        # Expired coupon rejected without modifying price cleanly when checked
        ok_exp, msg_exp = DiscountService.validate_and_apply(order, 'EXPIRED10', self.course.price)
        self.assertFalse(ok_exp)
        self.assertIn('expired', msg_exp.lower())

        # Referrer gets unique code; self-referral rejected; peer uses referral & completes purchase
        ref_obj = ReferralCode.get_for_user(referrer)
        self.client.force_login(referrer)
        order_self = Order.objects.create(
            order_number='ORD-REF-SELF',
            user=referrer,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=self.course.price,
        )
        ok_self, _ = DiscountService.validate_and_apply(order_self, ref_obj.code, self.course.price)
        self.assertFalse(ok_self)

        # Referred buyer applies referral code & finishes payment -> referrer gets bonus & usage count=1
        self.client.force_login(self.student)
        DiscountService.validate_and_apply(order, ref_obj.code, self.course.price)
        self.assertEqual(order.total_amount, Decimal('4500.00'))
        PaymentService.activate_order_enrollments(order, 'pay_ref_999', 'sig_ref_999')
        ref_obj.refresh_from_db()
        self.assertEqual(ref_obj.referrals_count, 1)
        self.assertTrue(ReferralUsage.objects.filter(referral=ref_obj, order=order).exists())
