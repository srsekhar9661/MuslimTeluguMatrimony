from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from billing.models import active_subscription
from console.models import FAQ, Banner, SuccessStory

from . import forms, services
from .models import Block, ContactRequest, Interest, PartnerPreference, Profile, ProfilePhoto, Report, Shortlist, profile_for

PAGE = 8


def years_ago(n):
    t = date.today()
    try:
        return t.replace(year=t.year - n)
    except ValueError:
        return t.replace(year=t.year - n, day=28)


def public_latest(limit=6):
    # Visitors only get age, city and profession: no names, photos or IDs.
    return Profile.objects.filter(status="active", visible_in_search=True, user__status="active").order_by("-published_at")[:limit]


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "profiles/home.html", {
        "latest": public_latest(8), "faqs": FAQ.objects.all(), "stories": SuccessStory.objects.all()[:3],
        "total": Profile.objects.filter(status="active", user__status="active").count(),
    })


@login_required
def dashboard(request):
    user, me = request.user, profile_for(request.user)
    base = services.searchable_profiles(user)
    pref = PartnerPreference.objects.filter(profile=me).first()
    matches = base
    if pref:
        matches = matches.filter(date_of_birth__lte=years_ago(pref.age_min), date_of_birth__gt=years_ago(pref.age_max + 1))
        if pref.sect:
            matches = matches.filter(sect=pref.sect)
    return render(request, "profiles/dashboard.html", {
        "me": me, "recommended": matches[:4], "new_matches": base.order_by("-published_at")[:4],
        "shortlist_count": Shortlist.objects.filter(owner=user).count(),
        "interest_count": Interest.objects.filter(receiver=user, status="pending").count(),
        "request_count": ContactRequest.objects.filter(owner=user, status="pending").count(),
        "subscription": active_subscription(user), "banner": Banner.objects.filter(active=True).first(),
        "activity": user.notifications.all()[:5],
    })


@login_required
def browse(request):
    form = forms.SearchForm(request.GET)
    qs = services.searchable_profiles(request.user)
    if form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            qs = qs.filter(Q(profession__icontains=d["q"]) | Q(code__iexact=d["q"]))
        if d["city"]:
            qs = qs.filter(city__icontains=d["city"])
        if d["age_min"]:
            qs = qs.filter(date_of_birth__lte=years_ago(d["age_min"]))
        if d["age_max"]:
            qs = qs.filter(date_of_birth__gt=years_ago(d["age_max"] + 1))
        if d["income_min"]:
            qs = qs.filter(income_lpa__gte=d["income_min"])
        for field in ("education", "marital_status", "sect", "namaz"):
            if d[field]:
                qs = qs.filter(**{field: d[field]})
    try:
        page = max(int(request.GET.get("page", 1)), 1)
    except ValueError:
        page = 1
    rows = list(qs.order_by("-published_at", "-id")[(page - 1) * PAGE: page * PAGE + 1])
    ctx = {"profiles": rows[:PAGE], "next_page": page + 1 if len(rows) > PAGE else None, "form": form, "count": qs.count()}
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"html": render_to_string("partials/cards.html", ctx, request), "next": ctx["next_page"]})
    params = request.GET.copy()
    params.pop("page", None)
    ctx["query"] = params.urlencode()
    return render(request, "profiles/browse.html", ctx)


def latest(request):
    """Feeds the bottom-sheet popup. ?since=<ISO time> returns only newer profiles."""
    member = request.user.is_authenticated
    qs = services.searchable_profiles(request.user) if member else Profile.objects.filter(
        status="active", visible_in_search=True, user__status="active")
    since = parse_datetime(request.GET.get("since", "").replace(" ", "+")) if request.GET.get("since") else None
    if since and since.tzinfo:
        qs = qs.filter(published_at__gt=since)
    rows = list(qs.order_by("-published_at")[:3])
    return JsonResponse({"count": len(rows), "html": render_to_string("partials/latest.html", {"profiles": rows, "member": member}, request) if rows else ""})


def _profile_or_404(request, code):
    profile = services.visible_profile(request.user, code)
    if not profile:
        raise Http404("Profile not available")
    return profile


def _detail_context(request, profile):
    user = request.user
    interest = Interest.objects.filter(Q(sender=user, receiver=profile.user) | Q(sender=profile.user, receiver=user)).first()
    creq = ContactRequest.objects.filter(requester=user, owner=profile.user).first()
    contact, contact_note = None, ""
    try:
        if creq and creq.status == "approved":
            contact = services.revealed_contact(user, profile)
        elif not creq:
            services.contact_eligibility(user)
    except services.RuleError as e:
        contact_note = str(e)
    return {"p": profile, "interest": interest, "creq": creq, "contact": contact, "contact_note": contact_note,
            "shortlisted": Shortlist.objects.filter(owner=user, profile=profile).exists(),
            "show_photo": profile.photos.exists() and services.can_see_photo(user, profile),
            "preference": PartnerPreference.objects.filter(profile=profile).first()}


@login_required
def detail(request, code):
    profile = _profile_or_404(request, code)
    try:
        services.record_view(request.user, profile)
    except services.RuleError as e:
        messages.error(request, str(e))
        return redirect("plans")
    return render(request, "profiles/detail.html", _detail_context(request, profile))


@login_required
@require_POST
def act(request, code):
    profile, user, action = _profile_or_404(request, code), request.user, request.POST.get("action")
    try:
        if action == "shortlist":
            added = services.toggle_shortlist(user, profile)
            text = "Added to your shortlist" if added else "Removed from your shortlist"
            if request.headers.get("x-requested-with") == "fetch":
                return JsonResponse({"on": added, "message": text})
            messages.success(request, text)
        elif action == "interest":
            services.send_interest(user, profile)
            messages.success(request, "Interest sent. In sha Allah, you will hear back soon.")
        elif action == "contact":
            services.request_contact(user, profile)
            messages.success(request, "Request sent. Contact details appear only if the owner approves.")
        elif action == "block" and profile.user != user:
            Block.objects.get_or_create(owner=user, target=profile.user)
            Shortlist.objects.filter(owner=user, profile=profile).delete()
            messages.success(request, "Blocked. You will no longer see each other.")
            return redirect("browse")
        elif action == "report" and request.POST.get("reason", "").strip():
            Report.objects.create(reporter=user, profile=profile, reason=request.POST["reason"].strip()[:300])
            messages.success(request, "Report sent to our moderators.")
    except services.RuleError as e:
        if request.headers.get("x-requested-with") == "fetch":
            return JsonResponse({"error": str(e)}, status=403)
        messages.error(request, str(e))
    return redirect("detail", profile.code)


def contact_api(request, code):
    """GET /api/profiles/<code>/contact/ - authorised entirely on the server."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Log in first."}, status=401)
    profile = get_object_or_404(Profile, code=code)
    try:
        response = JsonResponse({"contact": services.revealed_contact(request.user, profile)})
    except services.RuleError as e:
        response = JsonResponse({"error": str(e)}, status=403)
    response["Cache-Control"] = "no-store"
    return response


@login_required
def photo(request, pk):
    item = get_object_or_404(ProfilePhoto.objects.select_related("profile__user"), pk=pk)
    if not services.can_see_photo(request.user, item.profile):
        raise Http404
    response = FileResponse(item.image.open("rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    return response


STEPS = [("personal", "About you", forms.PersonalForm), ("career", "Education and work", forms.CareerForm),
         ("family", "Family", forms.FamilyForm), ("faith", "Faith and practice", forms.FaithForm),
         ("partner", "Partner preferences", forms.PreferenceForm), ("photos", "Photos", None)]


@login_required
def wizard(request, step="personal"):
    me = profile_for(request.user)
    keys = [s[0] for s in STEPS]
    if step not in keys:
        raise Http404
    index = keys.index(step)
    Form = STEPS[index][2]
    if step == "photos":
        form = forms.PhotoForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and request.POST.get("delete"):
            item = get_object_or_404(me.photos, pk=request.POST["delete"])
            item.image.delete(save=False)
            item.delete()
            return redirect("wizard_step", step)
        if request.method == "POST" and form.is_valid():
            if me.photos.count() >= 5:
                messages.error(request, "You can keep up to 5 photos. Delete one first.")
            else:
                ProfilePhoto.objects.create(profile=me, image=form.cleaned_data["image"])
            return redirect("wizard_step", step)
    else:
        instance = PartnerPreference.objects.get_or_create(profile=me)[0] if step == "partner" else me
        form = Form(request.POST or None, instance=instance)
        if request.method == "POST" and form.is_valid():
            form.save()
            me.refresh_from_db()
            me.refresh_status()
            messages.success(request, "Saved.")
            return redirect("wizard_step", keys[index + 1])
    return render(request, "profiles/wizard.html", {
        "form": form, "me": me, "step": step, "steps": [(k, t) for k, t, _ in STEPS], "title": STEPS[index][1],
        "missing": [Profile._meta.get_field(f).verbose_name for f in me.REQUIRED if not getattr(me, f)],
    })


@login_required
def my_profile(request):
    me = profile_for(request.user)
    ctx = _detail_context(request, me)
    ctx["preview"] = True
    return render(request, "profiles/detail.html", ctx)


@login_required
def shortlist(request):
    ids = Shortlist.objects.filter(owner=request.user).values_list("profile_id", flat=True)
    return render(request, "profiles/shortlist.html", {"profiles": services.searchable_profiles(request.user).filter(pk__in=ids)})


@login_required
def interests(request):
    user = request.user
    if request.method == "POST":
        item = get_object_or_404(Interest, pk=request.POST.get("id"), receiver=user)
        try:
            services.decide_interest(user, item, request.POST.get("decision") == "accept")
        except services.RuleError as e:
            messages.error(request, str(e))
        return redirect("interests")
    hidden = services.blocked_ids(user)
    return render(request, "profiles/interests.html", {
        "received": Interest.objects.filter(receiver=user).exclude(sender_id__in=hidden).select_related("sender__profile"),
        "sent": Interest.objects.filter(sender=user).exclude(receiver_id__in=hidden).select_related("receiver__profile"),
    })


@login_required
def contact_requests(request):
    user = request.user
    if request.method == "POST":
        item = get_object_or_404(ContactRequest.objects.filter(Q(owner=user) | Q(requester=user)), pk=request.POST.get("id"))
        try:
            services.decide_contact(user, item, request.POST.get("decision"), request.POST.getlist("fields"))
            messages.success(request, "Done.")
        except services.RuleError as e:
            messages.error(request, str(e))
        return redirect("requests")
    hidden = services.blocked_ids(user)
    return render(request, "profiles/requests.html", {
        "received": ContactRequest.objects.filter(owner=user).exclude(requester_id__in=hidden).select_related("requester__profile"),
        "sent": ContactRequest.objects.filter(requester=user).exclude(owner_id__in=hidden).select_related("owner__profile"),
    })
