"""All business rules live here so that pages and the JSON API cannot disagree."""
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import User, audit, notify
from billing.models import active_subscription

from .models import Block, ContactRequest, Interest, Profile, ProfileView, Shortlist


class RuleError(Exception):
    """A message that is safe to show to the member."""


def blocked_ids(user):
    pairs = Block.objects.filter(Q(owner=user) | Q(target=user)).values_list("owner_id", "target_id")
    return {i for pair in pairs for i in pair} - {user.pk}


def searchable_profiles(user):
    qs = (Profile.objects.filter(status=Profile.Status.ACTIVE, visible_in_search=True, user__status=User.Status.ACTIVE)
          .exclude(user=user).exclude(user_id__in=blocked_ids(user)).select_related("user").prefetch_related("photos"))
    if user.kind:
        qs = qs.exclude(user__kind=user.kind)  # brides see grooms and vice versa
    return qs


def visible_profile(user, code):
    profile = searchable_profiles(user).filter(code=code).first()
    if profile:
        return profile
    # People who already contacted you stay reviewable even if they are hidden from search.
    profile = Profile.objects.filter(code=code, user__status=User.Status.ACTIVE).exclude(user_id__in=blocked_ids(user)).first()
    if profile and (profile.user == user
                    or Interest.objects.filter(sender=profile.user, receiver=user).exists()
                    or ContactRequest.objects.filter(requester=profile.user, owner=user).exists()):
        return profile
    return None


def limit(user, key):
    sub = active_subscription(user)
    if sub:
        return getattr(sub.plan, {"views": "views_per_day", "interests": "interest_limit", "shortlists": "shortlist_limit"}[key])
    return settings.FREE_LIMITS[key]


def record_view(user, profile):
    if profile.user == user:
        return
    today = timezone.localdate()
    if ProfileView.objects.filter(viewer=user, profile=profile, day=today).exists():
        return
    if ProfileView.objects.filter(viewer=user, day=today).count() >= limit(user, "views"):
        raise RuleError("You have reached today's profile view limit. Upgrade your plan to see more.")
    ProfileView.objects.create(viewer=user, profile=profile, day=today)


def require_published(user):
    if user.status != User.Status.ACTIVE or not Profile.objects.filter(user=user, status=Profile.Status.ACTIVE).exists():
        raise RuleError("Complete and publish your own profile first.")


def toggle_shortlist(user, profile):
    row = Shortlist.objects.filter(owner=user, profile=profile).first()
    if row:
        row.delete()
        return False
    if Shortlist.objects.filter(owner=user).count() >= limit(user, "shortlists"):
        raise RuleError("Your shortlist is full. Remove a profile or upgrade your plan.")
    Shortlist.objects.create(owner=user, profile=profile)
    return True


def send_interest(user, profile):
    require_published(user)
    if Interest.objects.filter(Q(sender=user, receiver=profile.user) | Q(sender=profile.user, receiver=user)).exists():
        raise RuleError("There is already an interest between you two.")
    if Interest.objects.filter(sender=user).count() >= limit(user, "interests"):
        raise RuleError("You have used all the interests in your plan.")
    Interest.objects.create(sender=user, receiver=profile.user)
    notify(profile.user, f"{user.profile.display_name} has expressed interest in your profile.", reverse("interests"), "interest")


def decide_interest(user, interest, accept):
    if interest.receiver != user or interest.status != Interest.Status.PENDING:
        raise RuleError("This interest can no longer be changed.")
    interest.status = Interest.Status.ACCEPTED if accept else Interest.Status.DECLINED
    interest.save()
    notify(interest.sender, f"{user.profile.display_name} {interest.status} your interest.", reverse("interests"), "interest")


# --- Core rule: subscription enables the request, the owner's approval enables disclosure ---

def contact_eligibility(user):
    """The active subscription if the user may send a new request, else raise."""
    sub = active_subscription(user)
    if not sub or sub.plan.contact_request_limit < 1:
        raise RuleError("Contact requests need an active premium plan.")
    used = ContactRequest.objects.filter(requester=user, created__gte=sub.starts_at).count()
    if used >= sub.plan.contact_request_limit:
        raise RuleError("You have used all contact requests in this plan.")
    return sub


@transaction.atomic
def request_contact(user, profile):
    require_published(user)
    if profile.user == user or not searchable_profiles(user).filter(pk=profile.pk).exists():
        raise RuleError("This profile is not available.")
    if not profile.allow_contact_requests:
        raise RuleError("This member is not accepting contact requests.")
    if ContactRequest.objects.filter(requester=user, owner=profile.user).exists():
        raise RuleError("You have already sent a request to this member.")
    contact_eligibility(user)
    req = ContactRequest.objects.create(requester=user, owner=profile.user)
    audit(user, "contact.requested", f"request #{req.pk}")
    notify(profile.user, f"{user.profile.display_name} is asking for your contact details.", reverse("requests"), "contact")
    return req


def decide_contact(owner, req, decision, fields=()):
    """decision: approve | reject | revoke (owner), cancel (requester)."""
    S = ContactRequest.Status
    allowed = {
        "approve": (req.owner, [S.PENDING], S.APPROVED),
        "reject": (req.owner, [S.PENDING], S.REJECTED),
        "revoke": (req.owner, [S.APPROVED], S.CANCELLED),
        "cancel": (req.requester, [S.PENDING], S.CANCELLED),
    }
    if decision not in allowed:
        raise RuleError("Unknown action.")
    actor, from_states, to_state = allowed[decision]
    if owner != actor or req.status not in from_states:
        raise RuleError("You cannot do that with this request.")
    if decision == "approve":
        req.share_phone, req.share_email, req.share_wali = ("phone" in fields, "email" in fields, "wali" in fields)
        if not (req.share_phone or req.share_email or req.share_wali):
            raise RuleError("Choose at least one detail to share.")
    req.status, req.decided_at = to_state, timezone.now()
    req.save()
    audit(owner, f"contact.{decision}", f"request #{req.pk}")
    if decision != "cancel":
        verb = {"approve": "approved", "reject": "declined", "revoke": "withdrew access to"}[decision]
        notify(req.requester, f"{owner.profile.display_name} {verb} your contact request.", reverse("requests"), "contact")


def revealed_contact(user, profile):
    """The only function in the project that returns another member's phone or email."""
    req = ContactRequest.objects.filter(requester=user, owner=profile.user).first()
    if not req or req.status != ContactRequest.Status.APPROVED:
        raise RuleError("The profile owner has not approved your request.")
    if not active_subscription(user):
        raise RuleError("Your plan has expired. Renew it to view approved contact details.")
    if profile.user.status != User.Status.ACTIVE or profile.user_id in blocked_ids(user):
        raise RuleError("This profile is not available.")
    data = {}
    if req.share_phone:
        data["Mobile"] = profile.user.mobile
    if req.share_email:
        data["Email"] = profile.user.email
    if req.share_wali and profile.wali_phone:
        data["Wali / guardian"] = f"{profile.wali_name} {profile.wali_phone}".strip()
    audit(user, "contact.viewed", f"request #{req.pk}")
    return data


def can_see_photo(viewer, profile):
    if viewer == profile.user or viewer.is_staff:
        return True
    if not visible_profile(viewer, profile.code) or profile.photo_visibility == "nobody":
        return False
    if profile.photo_visibility == "members":
        return True
    return Interest.objects.filter(
        Q(sender=viewer, receiver=profile.user, status="accepted") | Q(sender=profile.user, receiver=viewer)
    ).exists()  # your own accepted interest, or they approached you first
