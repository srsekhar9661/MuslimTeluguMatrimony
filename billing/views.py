import json
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import gateway
from .models import Payment, Plan, active_subscription


def plans(request):
    sub = active_subscription(request.user) if request.user.is_authenticated else None
    return render(request, "billing/plans.html", {"plans": Plan.objects.filter(active=True), "subscription": sub,
                                                 "free": settings.FREE_LIMITS})


@login_required
@require_POST
def checkout(request, pk):
    plan = get_object_or_404(Plan, pk=pk, active=True)
    pay = gateway.create_order(request.user, plan)
    return redirect("pay", pay.order_id)


@login_required
def pay(request, order_id):
    """Stands in for the gateway's hosted checkout page (demo only)."""
    if not settings.DEMO_MODE:
        raise Http404
    order = get_object_or_404(Payment, order_id=order_id, user=request.user, status="created")
    if request.method == "POST":
        if request.POST.get("result") != "success":
            order.status = "failed"
            order.save()
            messages.error(request, "Payment was not completed. You have not been charged.")
            return redirect("plans")
        payment_id = f"pay_{secrets.token_hex(10)}"
        signature = gateway.sign(f"{order.order_id}|{payment_id}")  # the real gateway does this
        return render(request, "billing/processing.html", {"order": order, "payment_id": payment_id, "signature": signature})
    return render(request, "billing/pay.html", {"order": order})


@login_required
@require_POST
def verify(request):
    order_id, payment_id = request.POST.get("order_id", ""), request.POST.get("payment_id", "")
    order = get_object_or_404(Payment, order_id=order_id, user=request.user)
    if not gateway.valid(f"{order_id}|{payment_id}", request.POST.get("signature")):
        return HttpResponseBadRequest("Payment signature could not be verified.")
    gateway.activate(order.order_id, payment_id)
    messages.success(request, "Payment verified. Your plan is active.")
    return redirect("settings_tab", "billing")


@csrf_exempt
@require_POST
def webhook(request):
    if not gateway.valid(request.body, request.headers.get("x-signature")):
        return HttpResponseBadRequest("bad signature")
    try:
        data = json.loads(request.body)
        if data["event"] == "payment.captured":
            gateway.activate(data["order_id"], data["payment_id"])
    except (ValueError, KeyError, Payment.DoesNotExist):
        return HttpResponseBadRequest("bad payload")
    return HttpResponse("ok")


@login_required
@require_POST
def cancel_renewal(request):
    sub = active_subscription(request.user)
    if sub:
        sub.auto_renew_off = True
        sub.save()
        messages.success(request, f"Cancelled. Your plan stays active until {sub.ends_at:%d %b %Y}.")
    return redirect("settings_tab", "billing")
