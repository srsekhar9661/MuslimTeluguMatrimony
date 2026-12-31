from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import AuditLog, User, audit, notify
from billing.models import Payment, Plan, Subscription, active_subscription
from profiles.models import ContactRequest, Profile, Report


def staff_only(view):
    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return inner


PlanForm = forms.modelform_factory(Plan, fields="__all__")


@staff_only
def dashboard(request):
    now = timezone.now()
    members = User.objects.filter(is_staff=False)
    stats = [
        ("Total users", members.count()),
        ("Brides", members.filter(kind="bride").count()),
        ("Grooms", members.filter(kind="groom").count()),
        ("Active profiles", Profile.objects.filter(status="active", user__status="active").count()),
        ("Pending verification", Profile.objects.filter(verified=False).exclude(status="draft").count()),
        ("Premium members", Subscription.objects.filter(cancelled=False, ends_at__gt=now).values("user").distinct().count()),
        ("Revenue (₹)", Payment.objects.filter(status="paid").aggregate(s=Sum("amount"))["s"] or 0),
        ("Pending contact requests", ContactRequest.objects.filter(status="pending").count()),
    ]
    by_status = ContactRequest.objects.values("status").annotate(n=Count("id"))
    return render(request, "console/dashboard.html", {"stats": stats, "by_status": by_status, "logs": AuditLog.objects.select_related("actor")[:15]})


@staff_only
def users(request):
    if request.method == "POST":
        u = get_object_or_404(User, pk=request.POST.get("id"), is_staff=False)
        status = request.POST.get("status")
        if status in User.Status.values:
            u.status = status
            u.save(update_fields=["status"])
            audit(request.user, "admin.user_status", f"user #{u.pk} -> {status}")
            messages.success(request, f"{u.full_name} is now {status}.")
        return redirect("console_users")
    q = request.GET.get("q", "")
    rows = User.objects.filter(is_staff=False).filter(Q(full_name__icontains=q) | Q(email__icontains=q) | Q(mobile__icontains=q)).order_by("-id")[:100]
    return render(request, "console/users.html", {"users": rows, "q": q, "statuses": User.Status.choices})


@staff_only
def moderation(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "resolve":
            Report.objects.filter(pk=request.POST.get("id")).update(resolved=True)
        else:
            p = get_object_or_404(Profile, pk=request.POST.get("id"))
            if action == "approve" and p.status != "draft":
                p.status, p.verified = "active", True
                p.published_at = p.published_at or timezone.now()
                notify(p.user, "Your profile is verified and published.", "/profile/")
            elif action == "reject":
                p.status, p.verified = "rejected", False
                notify(p.user, "Your profile needs changes. Please review and save it again.", "/profile/edit/")
            p.save()
        audit(request.user, f"admin.{action}", f"#{request.POST.get('id')}")
        return redirect("console_moderation")
    return render(request, "console/moderation.html", {
        "queue": Profile.objects.filter(Q(status="pending") | Q(status="active", verified=False)).select_related("user"),
        "reports": Report.objects.filter(resolved=False).select_related("profile", "reporter"),
    })


@staff_only
def billing(request):
    plan = Plan.objects.filter(pk=request.GET.get("plan") or None).first() if str(request.GET.get("plan", "")).isdigit() else None
    form = PlanForm(request.POST if request.POST.get("form") == "plan" else None, instance=plan)
    if request.method == "POST" and request.POST.get("form") == "refund":
        pay = get_object_or_404(Payment, pk=request.POST.get("id"), status="paid")
        pay.status = "refunded"
        pay.save()
        if pay.subscription:
            pay.subscription.cancelled = True
            pay.subscription.save()
        audit(request.user, "admin.refund", f"{pay.order_id} ₹{pay.amount}")
        notify(pay.user, f"Your payment of ₹{pay.amount} was marked refunded.", "/settings/billing/", "subscription")
        return redirect("console_billing")
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        audit(request.user, "admin.plan_saved", saved.name)
        messages.success(request, "Plan saved.")
        return redirect("console_billing")
    return render(request, "console/billing.html", {"form": form, "plans": Plan.objects.all(),
                                                    "payments": Payment.objects.select_related("user", "plan").order_by("-id")[:100]})


@staff_only
def requests_log(request):
    # Status history only. Admins never see or grant contact details here.
    return render(request, "console/requests.html", {"rows": ContactRequest.objects.select_related("requester", "owner")[:200]})
