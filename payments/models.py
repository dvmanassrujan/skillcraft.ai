import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings


class Order(models.Model):
    class ItemType(models.TextChoices):
        COURSE = 'COURSE', 'Individual Course'
        COMBO = 'COMBO', 'Combo Package'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        COMPLETED = 'COMPLETED', 'Completed'
        FAILED = 'FAILED', 'Failed'
        REFUNDED = 'REFUNDED', 'Refunded'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='orders')
    item_type = models.CharField(max_length=20, choices=ItemType.choices)
    course = models.ForeignKey('courses.Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    combo_package = models.ForeignKey('courses.ComboPackage', on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    original_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    coupon = models.ForeignKey('payments.Coupon', on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    applied_code = models.CharField(max_length=40, blank=True, default='')
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default='INR')
    razorpay_order_id = models.CharField(max_length=100, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Order {self.order_number} ({self.get_status_display()}) - ₹{self.total_amount}"


class Payment(models.Model):
    class Status(models.TextChoices):
        INITIATED = 'INITIATED', 'Initiated'
        SUCCESS = 'SUCCESS', 'Success'
        FAILED = 'FAILED', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payments')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default='INR')
    razorpay_payment_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    razorpay_signature = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INITIATED)
    error_code = models.CharField(max_length=100, blank=True)
    error_description = models.TextField(blank=True)
    receipt_sent = models.BooleanField(default=False)
    receipt_sent_at = models.DateTimeField(null=True, blank=True)
    receipt_message_id = models.CharField(max_length=128, blank=True, default='')
    receipt_error = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment {self.razorpay_payment_id or self.id} ({self.status}) - ₹{self.amount}"


class Refund(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSED = 'PROCESSED', 'Processed'
        FAILED = 'FAILED', 'Failed'

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='refunds')
    razorpay_refund_id = models.CharField(max_length=100, unique=True, blank=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Refund ₹{self.amount} for {self.payment.razorpay_payment_id}"


class Coupon(models.Model):
    class DiscountType(models.TextChoices):
        PERCENTAGE = 'PERCENTAGE', 'Percentage (%)'
        FIXED = 'FIXED', 'Fixed Amount (₹)'

    class Scope(models.TextChoices):
        ALL = 'ALL', 'All Courses & Combo'
        SPECIFIC_COURSE = 'SPECIFIC_COURSE', 'Specific Course'
        COMBO_ONLY = 'COMBO_ONLY', 'Combo Package Only'

    code = models.CharField(max_length=40, unique=True)
    discount_type = models.CharField(max_length=20, choices=DiscountType.choices, default=DiscountType.PERCENTAGE)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    scope = models.CharField(max_length=25, choices=Scope.choices, default=Scope.ALL)
    applicable_course = models.ForeignKey(
        'courses.Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='coupons'
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    max_uses = models.PositiveIntegerField(default=100, help_text="0 = Unlimited")
    used_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_coupons'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        suffix = f"{self.discount_value}%" if self.discount_type == self.DiscountType.PERCENTAGE else f"₹{self.discount_value}"
        return f"{self.code} (-{suffix})"


class ReferralCode(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='referral_code')
    code = models.CharField(max_length=30, unique=True)
    discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('10.00'))
    referrals_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def get_for_user(cls, user):
        obj = cls.objects.filter(owner=user).first()
        if obj is None:
            raw = ''.join(ch for ch in (user.username or 'USER').upper() if ch.isalnum())[:6] or 'USER'
            code = f"REF-{raw}-{uuid.uuid4().hex[:4].upper()}"
            obj = cls.objects.create(owner=user, code=code)
        return obj

    def __str__(self):
        return f"{self.code} ({self.owner.email})"


class ReferralUsage(models.Model):
    referral = models.ForeignKey(ReferralCode, on_delete=models.CASCADE, related_name='usages')
    referred_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='referral_redemptions')
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='referral_usage')
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.referral.code} used by {self.referred_user.email} on {self.order.order_number}"
