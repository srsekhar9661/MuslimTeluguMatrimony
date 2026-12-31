from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from billing.models import Payment, active_subscription
from profiles.forms import PrivacyForm
from profiles.models import Block, profile_for

from .forms import NotificationsForm, PreferencesForm, RegisterForm
from .models import OTP, User, audit


def _send_otp(request, user):
    code = OTP.issue(user)
    request.session["otp_user"] = user.pk
    if settings.DEMO_MODE:
        messages.info(request, f"Demo mode: your verification code is {code}")


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        profile_for(user)
        _send_otp(request, user)
        return redirect("verify_otp")
    return render(request, "accounts/register.html", {"form": form})


def verify_otp(request):
    user = User.objects.filter(pk=request.session.get("otp_user")).first()
    if not user:
        return redirect("login")
    if request.method == "POST":
        if "resend" in request.POST:
            _send_otp(request, user)
            return redirect("verify_otp")
        if user.is_active and OTP.verify(user, request.POST.get("code", "").strip()):
            user.mobile_verified = True
            user.save(update_fields=["mobile_verified"])
            login(request, user)
            del request.session["otp_user"]
            messages.success(request, "Verified. Assalamu alaikum, and welcome.")
            return redirect("dashboard" if profile_for(user).is_published else "wizard")
        messages.error(request, "That code is wrong or has expired. Request a new one.")
    return render(request, "accounts/verify.html", {"mobile": user.mobile[-4:]})


def login_view(request):
    form = AuthenticationForm(request, data=request.POST or None)
    form.fields["username"].label = "Email or mobile number"
    if request.method == "POST":
        key = f"login:{request.META.get('REMOTE_ADDR')}:{request.POST.get('username', '').lower()}"
        if cache.get(key, 0) >= 5:
            messages.error(request, "Too many attempts. Try again in 15 minutes.")
        elif form.is_valid():
            cache.delete(key)
            user = form.get_user()
            if not user.mobile_verified or user.two_factor:
                _send_otp(request, user)
                return redirect("verify_otp")
            login(request, user)
            nxt = request.GET.get("next", "")
            safe = url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure())
            return redirect(nxt if safe else "dashboard")
        else:
            cache.set(key, cache.get(key, 0) + 1, 900)
    return render(request, "accounts/login.html", {"form": form})


@require_POST
def logout_view(request):
    request.user.is_authenticated and request.user.tracked_sessions.filter(session_key=request.session.session_key).delete()
    logout(request)
    return redirect("home")


@login_required
def notifications(request):
    items = list(request.user.notifications.all()[:50])
    request.user.notifications.filter(read=False).update(read=True)
    return render(request, "accounts/notifications.html", {"items": items})


@login_required
def settings_view(request, tab="preferences"):
    user, profile = request.user, profile_for(request.user)
    forms_by_tab = {
        "preferences": lambda data: PreferencesForm(data, instance=user),
        "notifications": lambda data: NotificationsForm(data, instance=user),
        "privacy": lambda data: PrivacyForm(data, instance=profile),
        "security": lambda data: PasswordChangeForm(user, data),
        "billing": None,
        "account": None,
    }
    if tab not in forms_by_tab:
        return redirect("settings")
    make = forms_by_tab[tab]
    form = make(request.POST or None) if make else None
    if request.method == "POST" and form and form.is_valid():
        obj = form.save()
        if tab == "security":
            update_session_auth_hash(request, obj)
        messages.success(request, "Saved.")
        return redirect("settings_tab", tab)
    ctx = {"tab": tab, "form": form, "tabs": list(forms_by_tab)}
    if tab == "billing":
        ctx.update(subscription=active_subscription(user), payments=Payment.objects.filter(user=user).order_by("-id"))
    if tab == "security":
        ctx.update(sessions=user.tracked_sessions.order_by("-last_seen"), current_key=request.session.session_key)
    if tab == "privacy":
        ctx["blocked"] = Block.objects.filter(owner=user).select_related("target__profile")
    return render(request, "accounts/settings.html", ctx)


@login_required
@require_POST
def account_action(request):
    user, action = request.user, request.POST.get("action")
    if action == "two_factor":
        user.two_factor = not user.two_factor
        user.save(update_fields=["two_factor"])
    elif action == "logout_others":
        others = user.tracked_sessions.exclude(session_key=request.session.session_key)
        Session.objects.filter(session_key__in=others.values_list("session_key", flat=True)).delete()
        others.delete()
        messages.success(request, "Logged out from your other devices.")
    elif action in ("deactivate", "reactivate"):
        user.status = User.Status.DEACTIVATED if action == "deactivate" else User.Status.ACTIVE
        user.save(update_fields=["status"])
        messages.success(request, "Your profile is hidden from search." if action == "deactivate" else "Your profile is visible again.")
    elif action == "delete":
        if not user.check_password(request.POST.get("password", "")):
            messages.error(request, "Password did not match, so nothing was deleted.")
            return redirect("settings_tab", "account")
        audit(None, "account.deleted", f"user #{user.pk}")
        logout(request)
        user.delete()
        return redirect("home")
    return redirect("settings_tab", "security" if action in ("two_factor", "logout_others") else "account")
