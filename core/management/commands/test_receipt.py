import uuid
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from courses.models import Course
from payments.models import Order, Payment
from payments.services import PaymentService

User = get_user_model()


class Command(BaseCommand):
    help = 'Tests Razorpay payment receipt email delivery via Gmail API and checks Payment.receipt_sent.'

    def add_arguments(self, parser):
        parser.add_argument('--order-number', default='', help='Optional existing Order number to re-test receipt send.')
        parser.add_argument('--to', default='', help='Recipient student email (used when creating/finding test order).')

    def handle(self, *args, **options):
        order_number = options['order_number'].strip()
        to_email = options['to'].strip().lower()

        if order_number:
            order = Order.objects.filter(order_number=order_number).first()
            if not order:
                raise CommandError(f"Order {order_number} not found.")
            payment = Payment.objects.filter(order=order, status=Payment.Status.SUCCESS).order_by('-created_at').first()
            if not payment:
                raise CommandError(f"No verified SUCCESS payment found for order {order_number}.")
        else:
            if not to_email or '@' not in to_email:
                raise CommandError("Provide either --order-number or --to <student_email>.")
            user = User.objects.filter(email__iexact=to_email).first()
            if not user:
                user = User.objects.create_user(
                    email=to_email,
                    username=f"receipt_test_{uuid.uuid4().hex[:6]}",
                    password=uuid.uuid4().hex,
                    first_name='Receipt',
                    last_name='Tester',
                    role=User.Role.STUDENT,
                    is_verified=True,
                )
            course = Course.objects.filter(is_published=True).first()
            order = Order.objects.create(
                order_number=f"ORD-TEST-{uuid.uuid4().hex[:6].upper()}",
                user=user,
                course=course,
                item_type=Order.ItemType.COURSE,
                total_amount=course.price if course else Decimal('4999.00'),
                currency='INR',
                razorpay_order_id=f"order_test_{uuid.uuid4().hex[:8]}",
                status=Order.Status.COMPLETED,
            )
            payment = Payment.objects.create(
                order=order,
                user=user,
                amount=order.total_amount,
                currency='INR',
                razorpay_payment_id=f"pay_test_{uuid.uuid4().hex[:8]}",
                status=Payment.Status.SUCCESS,
            )

        res = PaymentService.send_payment_receipt(order, payment)
        payment.refresh_from_db()
        if res['sent'] and payment.receipt_sent:
            self.stdout.write(self.style.SUCCESS(
                f"Receipt email sent to {order.user.email} | order={order.order_number} | "
                f"receipt_sent={payment.receipt_sent} | message_id={payment.receipt_message_id}"
            ))
        else:
            raise CommandError(
                f"Receipt email failed for order={order.order_number}: {res['error']} "
                f"(receipt_sent={payment.receipt_sent})"
            )
