from django.conf import settings
from django.db import models
from django.utils import timezone


class Plan(models.Model):
    name = models.CharField(max_length=40)
    price = models.PositiveIntegerField("Price (₹)")
    duration_days = models.PositiveSmallIntegerField()
    views_per_day = models.PositiveIntegerField()
    interest_limit = models.PositiveIntegerField()
    shortlist_limit = models.PositiveIntegerField()
    contact_request_limit = models.PositiveIntegerField()
    features = models.TextField(help_text="One feature per line", blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["price"]

    def feature_list(self):
        return [f for f in self.features.splitlines() if f.strip()]

    def __str__(self):
        return self.name


class Subscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    cancelled = models.BooleanField(default=False)  # refunded or revoked: access ends now
    auto_renew_off = models.BooleanField(default=False)


class Payment(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    amount = models.PositiveIntegerField()
    order_id = models.CharField(max_length=40, unique=True)
    payment_id = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.CREATED)
    subscription = models.OneToOneField(Subscription, null=True, blank=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)


def active_subscription(user):
    """Entitlements expire by date, so no cron job is needed."""
    now = timezone.now()
    return (Subscription.objects.filter(user=user, cancelled=False, starts_at__lte=now, ends_at__gt=now)
            .select_related("plan").order_by("-plan__price", "-ends_at").first())
