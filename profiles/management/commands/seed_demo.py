"""Creates fictional demo data through the same models and rules the app uses."""
import random
import secrets
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import User
from billing import gateway
from billing.models import Plan
from console.models import FAQ, Banner, SuccessStory
from profiles import services
from profiles.models import PartnerPreference, profile_for

PASSWORD = "Nikah@Demo2026"
BRIDES = "Ayesha Fathima Zainab Maryam Sana Nazia Rukhsar Asma Hafsa Sumayya Farheen Shaista Amreen Juveria".split()
GROOMS = "Imran Arshad Faizan Sohail Yaseen Irfan Bilal Junaid Salman Adnan Rizwan Tahseen Naveed Zubair".split()
CITIES = [("Hyderabad", "Telangana"), ("Vijayawada", "Andhra Pradesh"), ("Guntur", "Andhra Pradesh"),
          ("Warangal", "Telangana"), ("Kurnool", "Andhra Pradesh"), ("Nellore", "Andhra Pradesh"), ("Nizamabad", "Telangana")]
JOBS = [("B.Tech", "Software engineer"), ("Medical", "Dentist"), ("Post-graduate", "Lecturer"), ("Degree", "Accountant"),
        ("B.Tech", "Civil engineer"), ("Medical", "Pharmacist"), ("Post-graduate", "Data analyst"), ("Aalim / Aalima", "Arabic teacher")]


class Command(BaseCommand):
    help = "Load fictional demo members, plans and content (demo mode only)."

    def handle(self, *args, **options):
        if not settings.ALLOW_DEMO_SEED:
            raise CommandError("Refusing to seed demo accounts when DEMO_MODE is off.")
        if User.objects.exists():
            self.stdout.write("Data already present; nothing to do.")
            return
        rnd = random.Random(7)
        for name, price, days, views, interests, shortlist, contacts, feats in [
            ("Silver", 999, 90, 50, 30, 50, 5, "Priority support"),
            ("Gold", 1999, 180, 120, 80, 150, 15, "Priority support\nProfile highlight review"),
            ("Platinum", 3499, 365, 300, 200, 400, 40, "Priority support\nDedicated family assistance"),
        ]:
            Plan.objects.create(name=name, price=price, duration_days=days, views_per_day=views, interest_limit=interests,
                                shortlist_limit=shortlist, contact_request_limit=contacts, features=feats)

        members = {}
        n = 0
        for kind, names in (("bride", BRIDES), ("groom", GROOMS)):
            for i, name in enumerate(names):
                n += 1
                # 00000-prefixed style numbers are not real subscriber numbers
                user = User.objects.create_user(f"{name.lower()}@demo.example", f"90000000{n:02d}", PASSWORD,
                                                full_name=f"{name} (Demo)", kind=kind, mobile_verified=True,
                                                terms_accepted_at=timezone.now())
                p = profile_for(user)
                city, state = rnd.choice(CITIES)
                edu, job = JOBS[(i + n) % len(JOBS)]
                age = rnd.randint(22, 29) if kind == "bride" else rnd.randint(25, 33)
                p.__dict__.update(
                    display_name=name, date_of_birth=date.today() - timedelta(days=age * 365 + 100),
                    height_cm=rnd.randint(152, 168) if kind == "bride" else rnd.randint(165, 182),
                    marital_status="Never married", city=city, state=state, education=edu, profession=job,
                    income_lpa=rnd.randint(4, 18), family_type=rnd.choice(["Joint", "Nuclear"]), sect="Sunni",
                    namaz=rnd.choice(["Five times daily", "Usually"]), quran=rnd.choice(["Daily", "Often"]),
                    mother_tongue=rnd.choice(["Telugu", "Telugu and Urdu"]),
                    modesty="Hijab" if kind == "bride" else "Trimmed beard",
                    about="Looking for a kind, practising partner who values family.",
                    father_occupation="Business", mother_occupation="Homemaker", siblings="One brother, one sister",
                    wali_name="Guardian (demo)", wali_phone=f"90000001{n:02d}", verified=i % 3 != 0,
                )
                p.save()
                p.refresh_status()
                if p.status == "pending":
                    p.status = "active"
                p.published_at = timezone.now() - timedelta(hours=rnd.randint(1, 900))
                p.save()
                PartnerPreference.objects.create(profile=p, age_min=21, age_max=34)
                members[name] = user

        User.objects.create_superuser("admin@demo.example", "9000000999", PASSWORD, full_name="Demo Admin")

        # Imran is premium; Ayesha has one pending interest and contact request to act on
        order = gateway.create_order(members["Imran"], Plan.objects.get(name="Gold"))
        gateway.activate(order.order_id, f"pay_{secrets.token_hex(6)}")
        services.send_interest(members["Imran"], members["Ayesha"].profile)
        services.request_contact(members["Imran"], members["Ayesha"].profile)

        Banner.objects.create(text="Ramadan is coming in February. Keep your profile up to date for your family’s search.")
        for q, a in [
            ("Does paying show me phone numbers?", "No. A premium plan lets you send a request. Details appear only if the owner approves."),
            ("Can my parents manage the search?", "Yes. You can add your wali’s number and share it instead of your own."),
            ("Who can see my photos?", "By default, only people whose interest you accepted or who approached you."),
        ]:
            FAQ.objects.create(question=q, answer=a)
        SuccessStory.objects.create(title="Sample story (demo content)", body="This space is for stories from real couples, published with their consent.")
        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready. Password for all accounts: {PASSWORD}\n"
            "  imran@demo.example (premium groom), ayesha@demo.example (bride), admin@demo.example (admin)"))
