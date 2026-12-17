import uuid
import json
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponse
from django.contrib import messages
from django.conf import settings

from datetime import datetime
from django.utils import timezone
from accounts.permissions import admin_required
from .models import Order, Payment, Coupon, ReferralCode, ReferralUsage
from .services import PaymentService, DiscountService
from courses.models import Course, ComboPackage
from enrollments.models import Enrollment
from enrollments.services import PrerequisiteDiagnosticService, CapacityWaitlistService


@login_required
def checkout_course_view(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)

    # Check if already enrolled
    if Enrollment.objects.filter(user=request.user, course=course, is_active=True).exists():
        messages.info(request, "You are already actively enrolled in this course!")
        return redirect('accounts:student_dashboard')

    prereq_eval = PrerequisiteDiagnosticService.evaluate_user_for_course(request.user, course)
    if not prereq_eval['met']:
        missing_titles = ", ".join(c.title for c in prereq_eval['missing_courses'])
        messages.warning(
            request,
            f"Prerequisites recommended before enrolling in '{course.title}': complete {missing_titles}, pass the diagnostic assessment, or request an admin override.",
        )
        return redirect('courses:detail', slug=course.slug)

    has_seat, seat_msg = CapacityWaitlistService.user_has_seat_for_checkout_locked(request.user, course)
    if not has_seat:
        messages.warning(request, seat_msg)
        return redirect('courses:detail', slug=course.slug)

    # Create pending order
    order_num = f"ORD-CRS-{uuid.uuid4().hex[:8].upper()}"
    order, _ = Order.objects.get_or_create(
        user=request.user,
        course=course,
        item_type=Order.ItemType.COURSE,
        status=Order.Status.PENDING,
        defaults={
            'order_number': order_num,
            'total_amount': course.price,
            'currency': 'INR'
        }
    )
    # Ensure correct backend price (re-validate any applied discount server-side)
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'remove_code':
            DiscountService.clear_discount(order, course.price)
            messages.info(request, "Promo code removed.")
        elif action == 'apply_code':
            ok, msg = DiscountService.validate_and_apply(order, request.POST.get('promo_code', ''), course.price)
            if ok:
                messages.success(request, msg)
            else:
                messages.error(request, msg)
        return redirect('payments:checkout_course', slug=course.slug)

    if order.applied_code:
        ok, _ = DiscountService.validate_and_apply(order, order.applied_code, course.price)
        if not ok:
            DiscountService.clear_discount(order, course.price)
    else:
        order.original_amount = course.price
        order.discount_amount = Decimal('0.00')
        order.total_amount = course.price
        order.save()

    razorpay_order_id = PaymentService.create_razorpay_order(order)
    from whatsapp_integration.click_to_chat import ClickToChatConfigurationError, generate_payment_support_link
    try:
        whatsapp_payment_support_link = generate_payment_support_link(order.order_number)
    except ClickToChatConfigurationError:
        whatsapp_payment_support_link = ''

    context = {
        'order': order,
        'item': course,
        'item_type': 'course',
        'razorpay_order_id': razorpay_order_id,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
        'user': request.user,
        'whatsapp_payment_support_link': whatsapp_payment_support_link,
    }
    return render(request, 'payments/checkout.html', context)


@login_required
def checkout_combo_view(request):
    combo = ComboPackage.objects.filter(is_active=True).first()
    if combo is None:
        messages.info(request, "No active combo package is published yet. Explore individual courses below.")
        return redirect('courses:list')

    # Check if student is already enrolled in all courses of the combo
    combo_courses = combo.courses.all()
    if combo_courses.exists():
        enrolled_ids = set(Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True))
        combo_ids = set(combo_courses.values_list('id', flat=True))
        if combo_ids.issubset(enrolled_ids):
            messages.info(request, "You are already actively enrolled in all courses included in this combo package!")
            return redirect('accounts:student_dashboard')

    order_num = f"ORD-CMB-{uuid.uuid4().hex[:8].upper()}"
    order, _ = Order.objects.get_or_create(
        user=request.user,
        combo_package=combo,
        item_type=Order.ItemType.COMBO,
        status=Order.Status.PENDING,
        defaults={
            'order_number': order_num,
            'total_amount': combo.price,
            'currency': 'INR'
        }
    )
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'remove_code':
            DiscountService.clear_discount(order, combo.price)
            messages.info(request, "Promo code removed.")
        elif action == 'apply_code':
            ok, msg = DiscountService.validate_and_apply(order, request.POST.get('promo_code', ''), combo.price)
            if ok:
                messages.success(request, msg)
            else:
                messages.error(request, msg)
        return redirect('payments:checkout_combo')

    if order.applied_code:
        ok, _ = DiscountService.validate_and_apply(order, order.applied_code, combo.price)
        if not ok:
            DiscountService.clear_discount(order, combo.price)
    else:
        order.original_amount = combo.price
        order.discount_amount = Decimal('0.00')
        order.total_amount = combo.price
        order.save()

    razorpay_order_id = PaymentService.create_razorpay_order(order)
    from whatsapp_integration.click_to_chat import ClickToChatConfigurationError, generate_payment_support_link
    try:
        whatsapp_payment_support_link = generate_payment_support_link(order.order_number)
    except ClickToChatConfigurationError:
        whatsapp_payment_support_link = ''

    context = {
        'order': order,
        'item': combo,
        'item_type': 'combo',
        'razorpay_order_id': razorpay_order_id,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
        'user': request.user,
        'whatsapp_payment_support_link': whatsapp_payment_support_link,
    }
    return render(request, 'payments/checkout.html', context)


@login_required
def verify_payment_api(request):
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    try:
        data = json.loads(request.body)
        order_number = data.get('order_number')
        razorpay_payment_id = data.get('razorpay_payment_id')
        razorpay_order_id = data.get('razorpay_order_id')
        razorpay_signature = data.get('razorpay_signature', '')

        order = get_object_or_404(Order, order_number=order_number, user=request.user)

        # Verify signature
        is_valid = PaymentService.verify_signature(
            razorpay_order_id=razorpay_order_id,
            razorpay_payment_id=razorpay_payment_id,
            razorpay_signature=razorpay_signature
        )

        if not is_valid:
            Payment.objects.create(
                order=order,
                user=request.user,
                amount=order.total_amount,
                razorpay_payment_id=razorpay_payment_id,
                status=Payment.Status.FAILED,
                error_code='SIGNATURE_MISMATCH',
                error_description='Cryptographic signature verification failed'
            )
            order.status = Order.Status.FAILED
            order.save()
            return JsonResponse({'status': 'error', 'message': 'Payment signature verification failed.'}, status=400)

        # Success - Activate enrollment
        PaymentService.activate_order_enrollments(
            order=order,
            payment_id=razorpay_payment_id,
            signature=razorpay_signature
        )
        latest_payment = Payment.objects.filter(order=order, status=Payment.Status.SUCCESS).order_by('-created_at').first()

        return JsonResponse({
            'status': 'success',
            'message': 'Payment verified and enrollment activated!',
            'receipt_sent': bool(latest_payment and latest_payment.receipt_sent),
            'receipt_message_id': latest_payment.receipt_message_id if latest_payment else '',
            'redirect_url': '/accounts/student/dashboard/'
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@csrf_exempt
def razorpay_webhook_api(request):
    """
    Webhook handler for server-to-server Razorpay events.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    webhook_secret = getattr(settings, 'RAZORPAY_WEBHOOK_SECRET', '')
    webhook_signature = request.headers.get('X-Razorpay-Signature', '')

    if webhook_secret and webhook_secret != 'placeholder_webhook_secret':
        import hmac, hashlib
        digest = hmac.new(webhook_secret.encode(), request.body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(digest, webhook_signature):
            from analytics.observability import ObservabilityService
            ObservabilityService.record_event(
                'WEBHOOK_FAILURE',
                'payments.razorpay_webhook',
                'Razorpay webhook signature verification failed.',
                path=request.path,
            )
            return HttpResponse(status=400)

    try:
        payload = json.loads(request.body)
        event = payload.get('event')

        if event == 'order.paid':
            entity = payload['payload']['order']['entity']
            rzp_order_id = entity['id']
            payment_entity = payload['payload']['payment']['entity']
            payment_id = payment_entity['id']

            try:
                order = Order.objects.get(razorpay_order_id=rzp_order_id)
                PaymentService.activate_order_enrollments(order=order, payment_id=payment_id)
            except Order.DoesNotExist:
                pass

        return HttpResponse(status=200)
    except Exception as exc:
        from analytics.observability import ObservabilityService
        ObservabilityService.record_event(
            'WEBHOOK_FAILURE',
            'payments.razorpay_webhook',
            f'Razorpay webhook processing error: {exc}',
            path=request.path,
        )
        return HttpResponse(status=500)


@login_required
def payment_history_view(request):
    orders = list(
        Order.objects.filter(user=request.user)
        .select_related('course', 'combo_package')
        .prefetch_related('payments')
        .order_by('-created_at')
    )
    for order in orders:
        order.latest_payment = (
            order.payments.filter(status=Payment.Status.SUCCESS).order_by('-created_at').first()
        )
    return render(request, 'payments/history.html', {'orders': orders})


@login_required
def resend_receipt_view(request, order_id):
    if request.method != 'POST':
        return redirect('payments:history')

    order = get_object_or_404(Order, id=order_id, user=request.user, status=Order.Status.COMPLETED)
    payment = Payment.objects.filter(order=order, status=Payment.Status.SUCCESS).order_by('-created_at').first()
    if not payment:
        messages.error(request, f"No verified payment found for order {order.order_number}.")
        return redirect('payments:history')

    res = PaymentService.send_payment_receipt(order, payment)
    if res['sent']:
        messages.success(
            request,
            f"Payment receipt sent to {request.user.email} (Gmail Message ID: {res['message_id'] or 'sent'})."
        )
    else:
        messages.error(request, f"Could not deliver payment receipt: {res['error']}")

    return redirect('payments:history')


@login_required
def download_receipt_pdf_view(request, order_id):
    order = get_object_or_404(Order, id=order_id, status=Order.Status.COMPLETED)
    if order.user != request.user and not request.user.is_administrator:
        return HttpResponse("Unauthorized", status=403)

    payment = Payment.objects.filter(order=order, status=Payment.Status.SUCCESS).order_by('-created_at').first()
    if not payment:
        return HttpResponse("No verified payment record found for this order.", status=404)

    from .pdf_generator import generate_receipt_pdf
    pdf_bytes = generate_receipt_pdf(order, payment)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Receipt_{order.order_number}.pdf"'
    return response


@login_required
def referrals_view(request):
    """Student referral code & referral conversion tracking portal."""
    ref_code = ReferralCode.get_for_user(request.user)
    usages = ReferralUsage.objects.filter(referral=ref_code).select_related('referred_user', 'order')
    return render(request, 'payments/referrals.html', {
        'referral_code': ref_code,
        'usages': usages,
    })


@admin_required
def manage_coupons_view(request):
    """Administrator coupon creation, expiry/limit setup & activation toggling."""
    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'toggle':
            coupon = get_object_or_404(Coupon, id=request.POST.get('coupon_id'))
            coupon.is_active = not coupon.is_active
            coupon.save(update_fields=['is_active'])
            messages.success(request, f"Coupon '{coupon.code}' {'activated' if coupon.is_active else 'deactivated'}.")
        elif action == 'delete':
            coupon = get_object_or_404(Coupon, id=request.POST.get('coupon_id'))
            if coupon.used_count > 0:
                messages.error(request, f"Cannot delete redeemed coupon '{coupon.code}'; disable it instead.")
            else:
                code = coupon.code
                coupon.delete()
                messages.success(request, f"Coupon '{code}' deleted.")
        else:
            code = request.POST.get('code', '').strip().upper()
            discount_type = request.POST.get('discount_type', Coupon.DiscountType.PERCENTAGE)
            discount_value = Decimal(request.POST.get('discount_value', '10') or '10')
            scope = request.POST.get('scope', Coupon.Scope.ALL)
            course_id = request.POST.get('applicable_course_id', '').strip()
            max_uses = int(request.POST.get('max_uses', '100') or '0')
            exp_raw = request.POST.get('expires_at', '').strip()
            expires_at = None
            if exp_raw:
                dt = datetime.fromisoformat(exp_raw)
                expires_at = timezone.make_aware(dt) if timezone.is_naive(dt) else dt

            if not code:
                messages.error(request, "Coupon code is required.")
            elif Coupon.objects.filter(code=code).exists():
                messages.error(request, f"Coupon code '{code}' already exists.")
            else:
                course_obj = Course.objects.filter(id=course_id).first() if (scope == Coupon.Scope.SPECIFIC_COURSE and course_id) else None
                Coupon.objects.create(
                    code=code,
                    discount_type=discount_type,
                    discount_value=discount_value,
                    scope=scope,
                    applicable_course=course_obj,
                    expires_at=expires_at,
                    max_uses=max(0, max_uses),
                    created_by=request.user,
                )
                messages.success(request, f"Created coupon '{code}'.")
        return redirect('payments:manage_coupons')

    return render(request, 'payments/manage_coupons.html', {
        'coupons': Coupon.objects.select_related('applicable_course').order_by('-created_at'),
        'courses': Course.objects.filter(is_published=True),
        'discount_types': Coupon.DiscountType.choices,
        'scopes': Coupon.Scope.choices,
    })
