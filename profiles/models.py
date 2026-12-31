from datetime import date

from django.conf import settings
from django.db import models
from django.utils import timezone

from accounts.models import User

C = lambda *items: [(i, i) for i in items]


class Profile(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Incomplete"
        PENDING = "pending", "Waiting for review"
        ACTIVE = "active", "Published"
        REJECTED = "rejected", "Changes needed"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    code = models.CharField("Profile ID", max_length=12, unique=True, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
    verified = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)

    # Personal
    display_name = models.CharField(max_length=60, blank=True)
    date_of_birth = models.DateField(null=True)
    height_cm = models.PositiveSmallIntegerField("Height (cm)", null=True)
    marital_status = models.CharField(max_length=20, choices=C("Never married", "Divorced", "Widowed"), blank=True)
    city = models.CharField(max_length=60, blank=True)
    state = models.CharField(max_length=30, choices=C("Telangana", "Andhra Pradesh", "Other"), blank=True)
    about = models.TextField(max_length=800, blank=True)
    # Education and career
    education = models.CharField(max_length=40, choices=C("Intermediate", "Diploma", "Degree", "B.Tech", "Post-graduate", "Medical", "Aalim / Aalima", "Doctorate"), blank=True)
    profession = models.CharField(max_length=60, blank=True)
    income_lpa = models.PositiveSmallIntegerField("Annual income (lakh ₹)", null=True, blank=True)
    # Family
    father_occupation = models.CharField(max_length=60, blank=True)
    mother_occupation = models.CharField(max_length=60, blank=True)
    siblings = models.CharField(max_length=80, blank=True)
    family_type = models.CharField(max_length=20, choices=C("Joint", "Nuclear"), blank=True)
    wali_name = models.CharField("Wali / guardian name", max_length=60, blank=True)
    wali_phone = models.CharField("Wali / guardian phone", max_length=15, blank=True)
    # Religious
    sect = models.CharField("Community", max_length=30, choices=C("Sunni", "Shia", "Ahle Hadith", "Prefer not to say"), blank=True)
    namaz = models.CharField("Salah (namaz)", max_length=30, choices=C("Five times daily", "Usually", "Sometimes", "Learning"), blank=True)
    quran = models.CharField("Quran reading", max_length=30, choices=C("Daily", "Often", "Occasionally", "Hafiz / Hafiza"), blank=True)
    modesty = models.CharField("Hijab / beard", max_length=30, choices=C("Niqab", "Hijab", "Full beard", "Trimmed beard", "Prefer not to say"), blank=True)
    mother_tongue = models.CharField(max_length=20, choices=C("Telugu", "Urdu", "Telugu and Urdu"), blank=True)
    mahr_view = models.CharField("Mahr preference", max_length=80, blank=True)

    # Privacy
    visible_in_search = models.BooleanField("Show my profile in search", default=True)
    photo_visibility = models.CharField(max_length=10, choices=[("members", "All signed-in members"), ("accepted", "Only after I accept their interest"), ("nobody", "Nobody")], default="accepted")
    allow_contact_requests = models.BooleanField("Let premium members ask for my contact details", default=True)

    REQUIRED = ["display_name", "date_of_birth", "height_cm", "marital_status", "city", "state", "education",
                "profession", "family_type", "sect", "namaz", "mother_tongue"]
    OPTIONAL = ["about", "father_occupation", "mother_occupation", "siblings", "quran", "modesty", "wali_name"]

    class Meta:
        ordering = ["-published_at", "-id"]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f"TMM{100000 + self.pk}"
            Profile.objects.filter(pk=self.pk).update(code=self.code)

    def __str__(self):
        return f"{self.code} {self.display_name}"

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        t, d = date.today(), self.date_of_birth
        return t.year - d.year - ((t.month, t.day) < (d.month, d.day))

    @property
    def completion(self):
        fields = self.REQUIRED + self.OPTIONAL
        done = sum(bool(getattr(self, f)) for f in fields)
        done += bool(self.pk and self.photos.exists())
        return round(done * 100 / (len(fields) + 1))

    @property
    def is_published(self):
        return self.status == self.Status.ACTIVE

    def refresh_status(self):
        """Publish automatically (or queue for review) once the required fields are in."""
        complete = all(getattr(self, f) for f in self.REQUIRED) and self.user.mobile_verified
        if not complete:
            self.status = self.Status.DRAFT
        elif self.status in (self.Status.DRAFT, self.Status.REJECTED):
            self.status = self.Status.PENDING if settings.PROFILE_MODERATION else self.Status.ACTIVE
            if self.status == self.Status.ACTIVE:
                self.published_at = self.published_at or timezone.now()
        self.save()


def profile_for(user):
    return Profile.objects.get_or_create(user=user, defaults={"display_name": user.full_name.split(" ")[0]})[0]


class ProfilePhoto(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="photos/")
    created = models.DateTimeField(auto_now_add=True)


class PartnerPreference(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="preference")
    age_min = models.PositiveSmallIntegerField(default=21)
    age_max = models.PositiveSmallIntegerField(default=35)
    city = models.CharField(max_length=60, blank=True)
    education = models.CharField(max_length=40, blank=True)
    sect = models.CharField("Community", max_length=30, blank=True, choices=C("Sunni", "Shia", "Ahle Hadith"))
    expectations = models.TextField(max_length=500, blank=True)


class Shortlist(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="shortlists")
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "profile"], name="one_shortlist")]


class ProfileView(models.Model):
    viewer = models.ForeignKey(User, on_delete=models.CASCADE)
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE)
    day = models.DateField(default=timezone.localdate)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["viewer", "profile", "day"], name="one_view_per_day")]


class Interest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="interests_sent")
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name="interests_received")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["sender", "receiver"], name="one_interest")]


class ContactRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    requester = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contact_requests_sent")
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contact_requests_received")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PENDING)
    # The owner chooses exactly what to reveal
    share_phone = models.BooleanField(default=False)
    share_email = models.BooleanField(default=False)
    share_wali = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["requester", "owner"], name="one_contact_request")]


class Block(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="blocks")
    target = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "target"], name="one_block")]


class Report(models.Model):
    reporter = models.ForeignKey(User, on_delete=models.CASCADE)
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reports")
    reason = models.CharField(max_length=300)
    resolved = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
