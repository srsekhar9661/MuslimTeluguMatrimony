import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import PermissionsMixin
from django.core.mail import send_mail
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

mobile_validator = RegexValidator(r"^[6-9]\d{9}$", "Enter a 10-digit Indian mobile number.")


class UserManager(BaseUserManager):
    def create_user(self, email, mobile, password=None, **extra):
        user = self.model(email=self.normalize_email(email).lower(), mobile=mobile, **extra)
        user.set_password(password)
        user.save()
        return user

    def create_superuser(self, email, mobile, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, mobile_verified=True)
        return self.create_user(email, mobile, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    class Kind(models.TextChoices):
        BRIDE = "bride", "Bride"
        GROOM = "groom", "Groom"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DEACTIVATED = "deactivated", "Deactivated"
        SUSPENDED = "suspended", "Suspended"
        BLOCKED = "blocked", "Blocked"

    full_name = models.CharField(max_length=120)
    email = models.EmailField(unique=True)
    mobile = models.CharField(max_length=10, unique=True, validators=[mobile_validator])
    kind = models.CharField(max_length=5, choices=Kind.choices, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    mobile_verified = models.BooleanField(default=False)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    # Settings (kept apart from matrimonial profile data)
    theme = models.CharField(max_length=6, choices=[("system", "Match device"), ("light", "Light"), ("dark", "Dark")], default="system")
    language = models.CharField(max_length=2, choices=[("en", "English"), ("te", "Telugu"), ("ur", "Urdu")], default="en")
    notify_match = models.BooleanField("New matches", default=True)
    notify_interest = models.BooleanField("Interests", default=True)
    notify_contact = models.BooleanField("Contact requests", default=True)
    notify_subscription = models.BooleanField("Subscription", default=True)
    notify_email = models.BooleanField("Also send email", default=False)
    notify_sms = models.BooleanField("Also send SMS", default=False)
    two_factor = models.BooleanField("Ask for a code at every login", default=False)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["mobile", "full_name"]

    @property
    def is_active(self):
        return self.status in (self.Status.ACTIVE, self.Status.DEACTIVATED)

    def __str__(self):
        return f"{self.full_name} <{self.email}>"


class OTP(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    code_hash = models.CharField(max_length=128)
    attempts = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    @classmethod
    def issue(cls, user):
        cls.objects.filter(user=user, used=False).update(used=True)
        code = f"{secrets.randbelow(10**6):06d}"
        cls.objects.create(user=user, code_hash=make_password(code))
        return code  # a real deployment sends this by SMS

    @classmethod
    def verify(cls, user, code):
        otp = cls.objects.filter(user=user, used=False).order_by("-id").first()
        if not otp or otp.attempts >= 5 or timezone.now() - otp.created > timedelta(minutes=10):
            return False
        otp.attempts += 1
        ok = check_password(code, otp.code_hash)
        otp.used = ok
        otp.save()
        return ok


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=240)
    url = models.CharField(max_length=200, blank=True)
    read = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class UserSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tracked_sessions")
    session_key = models.CharField(max_length=40, unique=True)
    user_agent = models.CharField(max_length=200)
    last_seen = models.DateTimeField(auto_now=True)


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=60)
    detail = models.CharField(max_length=240)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


def audit(actor, action, detail):
    AuditLog.objects.create(actor=actor, action=action, detail=detail[:240])


def notify(user, message, url="", category=None):
    """In-app notification, plus email when the member switched it on."""
    if category and not getattr(user, f"notify_{category}"):
        # Contact requests need the owner's decision, so they are never dropped.
        if category != "contact":
            return
    Notification.objects.create(user=user, message=message, url=url)
    if user.notify_email:
        send_mail("Telugu Muslim Matrimony", message, None, [user.email], fail_silently=True)
