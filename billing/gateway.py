"""Mock payment gateway shaped like Razorpay (order id + payment id + HMAC signature).

To go live, replace create_order() with the provider SDK and keep the verification flow.
"""
import hashlib
import hmac
import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from datetime import timedelta

from accounts.models import audit, notify

from .models import Payment, Subscription


def sign(message):
    if isinstance(message, str):
        message = message.encode()
    return hmac.new(settings.PAYMENT_SECRET.encode(), message, hashlib.sha256).hexdigest()


def valid(message, signature):
    return hmac.compare_digest(sign(message).encode(), (signature or "").encode())


def create_order(user, plan):
    return Payment.objects.create(user=user, plan=plan, amount=plan.price, order_id=f"order_{secrets.token_hex(10)}")


@transaction.atomic
def activate(order_id, payment_id):
    """Idempotent: the browser callback and the webhook can both arrive."""
    pay = Payment.objects.select_for_update().get(order_id=order_id)
    if pay.status != Payment.Status.CREATED:
        return pay
    now = timezone.now()
    pay.subscription = Subscription.objects.create(
        user=pay.user, plan=pay.plan, starts_at=now, ends_at=now + timedelta(days=pay.plan.duration_days))
    pay.status, pay.payment_id = Payment.Status.PAID, payment_id
    pay.save()
    audit(pay.user, "payment.paid", f"{pay.order_id} ₹{pay.amount}")
    notify(pay.user, f"Your {pay.plan.name} plan is active.", "/settings/billing/", "subscription")
    return pay
