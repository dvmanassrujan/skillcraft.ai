import hmac
import hashlib
import logging
import uuid
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.utils import timezone
import razorpay
from .models import Order, Payment, Coupon, ReferralCode, ReferralUsage
from enrollments.models import Enrollment, WaitlistEntry, EnrollmentAuditLog
from courses.models import Course
from progress.models import CourseProgress
from accounts.email_utils import send_payment_receipt_email

logger = logging.getLogger(__name__)


class PaymentService:
    @staticmethod
    def send_whatsapp_payment_confirmation(order: Order, payment: Payment):
        from whatsapp_integration.client import is_cloud_api_enabled
        if not is_cloud_api_enabled():
            return
        from whatsapp_integration.services import send_payment_confirmation

        result = send_payment_confirmation(order, payment)
        if not result['sent'] and result['error'] not in {
            'WhatsApp integration is disabled.',
            'Student opted out.',
            'No WhatsApp number is available.',
        }:
            logger.error(
                "WhatsApp payment confirmation failed for order %s (%s): %s",
                order.order_number,
                payment.id,
                result['error'],
            )

    @staticmethod
    def get_razorpay_client():
        key_id = getattr(settings, 'RAZORPAY_KEY_ID', '')
        key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '')
        if key_id and key_secret and not key_id.startswith('rzp_test_placeholder'):
            return razorpay.Client(auth=(key_id, key_secret))
        return None

    @classmethod
    def create_razorpay_order(cls, order: Order):
        """
        Creates an official Razorpay order with amount in paise (1 INR = 100 paise).
        Falls back to local order ID in testing if keys are placeholder.
        """
        amount_in_paise = int(order.total_amount * 100)
        client = cls.get_razorpay_client()

        if client:
            try:
                razorpay_order = client.order.create({
                    'amount': amount_in_paise,
                    'currency': order.currency,
                    'receipt': order.order_number,
                    'payment_capture': 1
                })
                order.razorpay_order_id = razorpay_order['id']
            except Exception as exc:
                logger.error("Razorpay order creation failed for order %s: %s", order.order_number, exc)
                if not order.razorpay_order_id:
                    order.razorpay_order_id = f"order_err_{uuid.uuid4().hex[:14]}"
        else:
            # Test / local sandbox fallback
            order.razorpay_order_id = f"order_sim_{uuid.uuid4().hex[:14]}"

        order.save()
        return order.razorpay_order_id

    @classmethod
    def verify_signature(cls, razorpay_order_id, razorpay_payment_id, razorpay_signature):
        """
        Verifies SHA256 HMAC signature from Razorpay checkout.
        """
        key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '')
        if not key_secret or key_secret == 'placeholder_secret':
            # In local sandbox testing mode, verify simulated signatures
            return True

        message = f"{razorpay_order_id}|{razorpay_payment_id}".encode()
        generated_signature = hmac.new(
            key_secret.encode(),
            message,
            hashlib.sha256
        ).hexdigest()

        return hmac.compare_digest(generated_signature, razorpay_signature)

    @classmethod
    def send_payment_receipt(cls, order: Order, payment: Payment, courses=None) -> dict:
        """
        Generates and dispatches a payment receipt email via Gmail API only after
        the payment and order have been verified. Updates Payment.receipt_sent ONLY
        when Gmail API (or active test backend) confirms delivery.
        """
        if order.status != Order.Status.COMPLETED or payment.status != Payment.Status.SUCCESS:
            err = "Cannot issue receipt for unverified or incomplete payment."
            logger.warning("%s (order=%s, payment=%s)", err, order.order_number, payment.id)
            return {'sent': False, 'message_id': '', 'error': err}

        if payment.receipt_sent:
            return {'sent': True, 'message_id': payment.receipt_message_id, 'error': ''}

        if courses is None:
            courses = []
            if order.item_type == Order.ItemType.COURSE and order.course:
                courses = [order.course]
            elif order.item_type == Order.ItemType.COMBO and order.combo_package:
                courses = list(order.combo_package.courses.all())

        student = order.user or payment.user
        res = send_payment_receipt_email(student, order, payment, courses)

        if res['sent']:
            payment.receipt_sent = True
            payment.receipt_sent_at = timezone.now()
            payment.receipt_message_id = res.get('message_id', '')
            payment.receipt_error = ''
            payment.save(update_fields=[
                'receipt_sent',
                'receipt_sent_at',
                'receipt_message_id',
                'receipt_error',
            ])
            logger.info(
                "Payment receipt sent to %s for order %s (message_id=%s)",
                student.email,
                order.order_number,
                payment.receipt_message_id or 'test-backend',
            )
        else:
            payment.receipt_sent = False
            payment.receipt_error = (res.get('error') or 'Unknown receipt email delivery failure.')[:500]
            payment.save(update_fields=['receipt_sent', 'receipt_error'])
            logger.error(
                "Payment receipt delivery failed for order %s (%s): %s",
                order.order_number,
                student.email,
                payment.receipt_error,
            )

        return res

    @classmethod
    def activate_order_enrollments(cls, order: Order, payment_id: str, signature: str = ''):
        """
        Idempotently marks order completed, activates enrollments, and dispatches the payment receipt.
        """
        if order.status == Order.Status.COMPLETED:
            existing_payment = Payment.objects.filter(order=order, status=Payment.Status.SUCCESS).order_by('-created_at').first()
            if existing_payment and not existing_payment.receipt_sent:
                cls.send_payment_receipt(order, existing_payment)
            if existing_payment:
                cls.send_whatsapp_payment_confirmation(order, existing_payment)
            return True

        # 1. Record or update payment record
        payment, _ = Payment.objects.update_or_create(
            order=order,
            user=order.user,
            defaults={
                'amount': order.total_amount,
                'currency': order.currency,
                'razorpay_payment_id': payment_id,
                'razorpay_signature': signature,
                'status': Payment.Status.SUCCESS,
            }
        )

        # 2. Update order status
        order.status = Order.Status.COMPLETED
        order.save()

        # 3. Activate enrollments atomically respecting capacity & reserved waitlist offers
        activated_courses = []
        now = timezone.now()
        with transaction.atomic():
            if order.item_type == Order.ItemType.COURSE and order.course:
                locked_course = Course.objects.select_for_update().get(pk=order.course_id)
                Enrollment.objects.get_or_create(
                    user=order.user,
                    course=locked_course,
                    defaults={
                        'enrollment_type': Enrollment.EnrollmentType.PAID_INDIVIDUAL,
                        'order': order,
                        'is_active': True
                    }
                )
                WaitlistEntry.objects.filter(
                    user=order.user,
                    course=locked_course,
                    status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
                ).update(status=WaitlistEntry.Status.ACCEPTED, responded_at=now)
                EnrollmentAuditLog.objects.create(
                    user=order.user,
                    course=locked_course,
                    action=EnrollmentAuditLog.Action.ENROLLED,
                    actor=order.user,
                    details=f"Paid enrollment verified (Order {order.order_number}).",
                )
                cp, _ = CourseProgress.objects.get_or_create(user=order.user, course=locked_course)
                cp.recalculate()
                activated_courses.append(locked_course)

            elif order.item_type == Order.ItemType.COMBO and order.combo_package:
                for course in order.combo_package.courses.all():
                    locked_course = Course.objects.select_for_update().get(pk=course.pk)
                    Enrollment.objects.get_or_create(
                        user=order.user,
                        course=locked_course,
                        defaults={
                            'enrollment_type': Enrollment.EnrollmentType.PAID_COMBO,
                            'order': order,
                            'is_active': True
                        }
                    )
                    WaitlistEntry.objects.filter(
                        user=order.user,
                        course=locked_course,
                        status__in=[WaitlistEntry.Status.WAITING, WaitlistEntry.Status.OFFERED],
                    ).update(status=WaitlistEntry.Status.ACCEPTED, responded_at=now)
                    EnrollmentAuditLog.objects.create(
                        user=order.user,
                        course=locked_course,
                        action=EnrollmentAuditLog.Action.ENROLLED,
                        actor=order.user,
                        details=f"Combo enrollment verified (Order {order.order_number}).",
                    )
                    cp, _ = CourseProgress.objects.get_or_create(user=order.user, course=locked_course)
                    cp.recalculate()
                    activated_courses.append(locked_course)

        # 4. Dispatch verified Razorpay payment receipt email and update receipt_sent only on confirmed send
        DiscountService.record_order_discount_usage(order)
        cls.send_payment_receipt(order, payment, activated_courses)
        cls.send_whatsapp_payment_confirmation(order, payment)

        try:
            from core.audit import AuditService
            from core.automation import N8nAutomationService
            AuditService.log(
                'PAYMENT_ENROLLMENT_ACTIVATED',
                actor=order.user,
                actor_email=order.user.email,
                target_type='Order',
                target_id=str(order.id),
                metadata={
                    'order_number': order.order_number,
                    'amount': str(order.total_amount),
                    'courses': [c.title for c in activated_courses],
                },
            )
            N8nAutomationService.emit(
                'payment.confirmed',
                f'payment_confirmed:{order.id}:{payment.id}',
                {
                    'order_id': str(order.id),
                    'payment_id': str(payment.id),
                    'student_email': order.user.email,
                    'student_name': order.user.get_full_name() or order.user.username,
                    'whatsapp_number': order.user.effective_whatsapp_number,
                    'amount': str(order.total_amount),
                    'courses': [c.title for c in activated_courses],
                },
            )
        except Exception as exc:
            logger.warning("Non-blocking payment n8n emit failed: %s", exc)

        return True


class DiscountService:
    """Server-side validator for promo coupons and student referral codes."""

    @classmethod
    def validate_and_apply(cls, order: Order, code: str, base_amount: Decimal) -> tuple:
        clean_code = (code or '').strip().upper()
        if not clean_code:
            return False, "Please enter a valid coupon or referral code."

        # 1. Check Coupon table first
        coupon = Coupon.objects.filter(code=clean_code, is_active=True).first()
        if coupon:
            now = timezone.now()
            if coupon.expires_at and coupon.expires_at < now:
                return False, f"Coupon '{clean_code}' has expired."
            if coupon.max_uses > 0 and coupon.used_count >= coupon.max_uses:
                return False, f"Coupon '{clean_code}' has reached its maximum usage limit."
            if coupon.scope == Coupon.Scope.COMBO_ONLY and order.item_type != Order.ItemType.COMBO:
                return False, f"Coupon '{clean_code}' is valid only for Combo Package orders."
            if coupon.scope == Coupon.Scope.SPECIFIC_COURSE:
                if order.item_type != Order.ItemType.COURSE or order.course_id != coupon.applicable_course_id:
                    return False, f"Coupon '{clean_code}' is valid only for {coupon.applicable_course.title if coupon.applicable_course else 'selected course'}."

            if coupon.discount_type == Coupon.DiscountType.PERCENTAGE:
                disc = (base_amount * coupon.discount_value) / Decimal('100.00')
            else:
                disc = coupon.discount_value

            disc = round(min(disc, max(Decimal('0.00'), base_amount - Decimal('1.00'))), 2)
            order.original_amount = base_amount
            order.discount_amount = disc
            order.total_amount = base_amount - disc
            order.coupon = coupon
            order.applied_code = clean_code
            order.save(update_fields=['original_amount', 'discount_amount', 'total_amount', 'coupon', 'applied_code', 'updated_at'])
            return True, f"Coupon '{clean_code}' applied! Saved ₹{disc}."

        # 2. Check ReferralCode table
        ref = ReferralCode.objects.filter(code=clean_code).select_related('owner').first()
        if ref:
            if ref.owner_id == order.user_id:
                return False, "You cannot apply your own referral code."
            if ReferralUsage.objects.filter(referred_user=order.user, order__status=Order.Status.COMPLETED).exists():
                return False, "Referral discounts apply on your first purchase only."
            disc = round((base_amount * ref.discount_percentage) / Decimal('100.00'), 2)
            disc = min(disc, max(Decimal('0.00'), base_amount - Decimal('1.00')))
            order.original_amount = base_amount
            order.discount_amount = disc
            order.total_amount = base_amount - disc
            order.coupon = None
            order.applied_code = clean_code
            order.save(update_fields=['original_amount', 'discount_amount', 'total_amount', 'coupon', 'applied_code', 'updated_at'])
            return True, f"Referral code '{clean_code}' applied! Saved ₹{disc}."

        return False, f"Promo or referral code '{clean_code}' is invalid or inactive."

    @classmethod
    def clear_discount(cls, order: Order, base_amount: Decimal):
        order.original_amount = base_amount
        order.discount_amount = Decimal('0.00')
        order.total_amount = base_amount
        order.coupon = None
        order.applied_code = ''
        order.save(update_fields=['original_amount', 'discount_amount', 'total_amount', 'coupon', 'applied_code', 'updated_at'])

    @classmethod
    def record_order_discount_usage(cls, order: Order):
        if order.coupon_id:
            Coupon.objects.filter(id=order.coupon_id).update(used_count=order.coupon.used_count + 1)
        elif order.applied_code:
            ref = ReferralCode.objects.filter(code=order.applied_code).first()
            if ref and not ReferralUsage.objects.filter(order=order).exists():
                ReferralUsage.objects.create(
                    referral=ref,
                    referred_user=order.user,
                    order=order,
                    discount_amount=order.discount_amount,
                )
                ref.referrals_count += 1
                ref.save(update_fields=['referrals_count'])
                try:
                    from progress.models import GamificationConfig
                    from progress.gamification import GamificationService
                    pts = GamificationConfig.get_active().referral_bonus_points
                    GamificationService.award_points(
                        ref.owner,
                        source_key=f"referral_{order.order_number}",
                        points=pts,
                        reason=f"Referral purchase via {ref.code}",
                    )
                except Exception:
                    pass
