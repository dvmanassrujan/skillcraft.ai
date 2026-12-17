from django.contrib import admin
from .models import Order, Payment, Refund, Coupon, ReferralCode, ReferralUsage


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'user', 'item_type', 'total_amount', 'discount_amount', 'applied_code', 'status', 'created_at')
    list_filter = ('status', 'item_type')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('order', 'user', 'amount', 'status', 'receipt_sent', 'created_at')


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ('payment', 'amount', 'status', 'created_at')


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_type', 'discount_value', 'scope', 'used_count', 'max_uses', 'is_active', 'expires_at')
    list_filter = ('discount_type', 'scope', 'is_active')


@admin.register(ReferralCode)
class ReferralCodeAdmin(admin.ModelAdmin):
    list_display = ('code', 'owner', 'discount_percentage', 'referrals_count', 'created_at')


@admin.register(ReferralUsage)
class ReferralUsageAdmin(admin.ModelAdmin):
    list_display = ('referral', 'referred_user', 'order', 'discount_amount', 'created_at')

