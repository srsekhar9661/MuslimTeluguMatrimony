import json
from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import OTP, User
from billing import gateway
from billing.models import Payment, Plan, Subscription
from profiles import services
from profiles.models import Block, ContactRequest, profile_for

PW = "Str0ng!Passw0rd"


def member(name, kind, mobile):
    user = User.objects.create_user(f"{name}@t.example", mobile, PW, full_name=name, kind=kind, mobile_verified=True)
    p = profile_for(user)
    p.__dict__.update(date_of_birth=date(1998, 1, 1), height_cm=165, marital_status="Never married", city="Guntur",
                      state="Andhra Pradesh", education="Degree", profession="Teacher", family_type="Joint",
                      sect="Sunni", namaz="Usually", mother_tongue="Telugu")
    p.save()
    p.refresh_status()
    return user


class ContactRuleTests(TestCase):
    def setUp(self):
        self.groom = member("imran", "groom", "9000000001")
        self.bride = member("sana", "bride", "9000000002")
        self.plan = Plan.objects.create(name="Gold", price=100, duration_days=30, views_per_day=10,
                                        interest_limit=10, shortlist_limit=10, contact_request_limit=2)
        self.url = f"/api/profiles/{self.bride.profile.code}/contact/"

    def subscribe(self):
        order = gateway.create_order(self.groom, self.plan)
        gateway.activate(order.order_id, "pay_test")

    def approve(self, *fields):
        req = services.request_contact(self.groom, self.bride.profile)
        services.decide_contact(self.bride, req, "approve", fields)
        return req

    def get(self):
        self.client.force_login(self.groom)
        return self.client.get(self.url)

    def test_anonymous_refused(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_free_member_cannot_request(self):
        with self.assertRaises(services.RuleError):
            services.request_contact(self.groom, self.bride.profile)

    def test_payment_alone_reveals_nothing(self):
        self.subscribe()
        r = self.get()
        self.assertEqual(r.status_code, 403)
        self.assertNotIn(self.bride.mobile, r.content.decode())

    def test_pending_and_rejected_stay_hidden(self):
        self.subscribe()
        req = services.request_contact(self.groom, self.bride.profile)
        self.assertEqual(self.get().status_code, 403)
        services.decide_contact(self.bride, req, "reject")
        self.assertEqual(self.get().status_code, 403)

    def test_approval_reveals_only_chosen_fields(self):
        self.subscribe()
        self.approve("phone")
        self.assertEqual(self.get().json(), {"contact": {"Mobile": self.bride.mobile}})

    def test_requester_cannot_approve_own_request(self):
        self.subscribe()
        req = services.request_contact(self.groom, self.bride.profile)
        with self.assertRaises(services.RuleError):
            services.decide_contact(self.groom, req, "approve", ["phone"])
        self.client.force_login(self.groom)
        self.client.post("/contact-requests/", {"id": req.pk, "decision": "approve", "fields": "phone"})
        self.assertEqual(ContactRequest.objects.get().status, "pending")

    def test_access_ends_on_expiry_revoke_and_block(self):
        self.subscribe()
        req = self.approve("phone", "email")
        self.assertEqual(self.get().status_code, 200)
        Subscription.objects.update(ends_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.get().status_code, 403)
        Subscription.objects.update(ends_at=timezone.now() + timedelta(days=1))
        Block.objects.create(owner=self.bride, target=self.groom)
        self.assertEqual(self.get().status_code, 403)
        Block.objects.all().delete()
        services.decide_contact(self.bride, req, "revoke")
        self.assertEqual(self.get().status_code, 403)

    def test_forged_payment_signature_rejected(self):
        order = gateway.create_order(self.groom, self.plan)
        self.client.force_login(self.groom)
        r = self.client.post("/payments/verify/", {"order_id": order.order_id, "payment_id": "x", "signature": "forged"})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Subscription.objects.exists())

    def test_webhook_is_signed_and_idempotent(self):
        order = gateway.create_order(self.groom, self.plan)
        body = json.dumps({"event": "payment.captured", "order_id": order.order_id, "payment_id": "p1"})
        self.assertEqual(self.client.post("/payments/webhook/", body, content_type="application/json").status_code, 400)
        for _ in range(2):
            r = self.client.post("/payments/webhook/", body, content_type="application/json", headers={"x-signature": gateway.sign(body)})
            self.assertEqual(r.status_code, 200)
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertEqual(Payment.objects.get().status, "paid")


class FlowTests(TestCase):
    def test_register_verify_and_publish(self):
        data = {"full_name": "Nazia", "email": "n@t.example", "mobile": "9000000009", "kind": "bride", "password": PW, "terms": "on"}
        r = self.client.post("/register/", data, follow=True)
        code = [m.message for m in r.context["messages"]][0].split()[-1]
        r = self.client.post("/verify/", {"code": code})
        self.assertRedirects(r, "/profile/edit/")
        self.assertFalse(profile_for(User.objects.get()).is_published)

    def test_duplicate_mobile_rejected(self):
        member("a", "bride", "9000000003")
        r = self.client.post("/register/", {"full_name": "B", "email": "b@t.example", "mobile": "9000000003", "kind": "bride", "password": PW, "terms": "on"})
        self.assertIn("mobile", r.context["form"].errors)

    def test_otp_locks_after_five_wrong_tries(self):
        u = member("c", "bride", "9000000004")
        code = OTP.issue(u)
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertFalse(OTP.verify(u, wrong))
        self.assertFalse(OTP.verify(u, code))

    def test_search_shows_new_opposite_profiles_and_hides_deactivated(self):
        me, bride, other = member("g", "groom", "9000000005"), member("b", "bride", "9000000006"), member("g2", "groom", "9000000007")
        self.assertEqual([p.user for p in services.searchable_profiles(me)], [bride])
        bride.status = "deactivated"
        bride.save()
        self.assertFalse(services.searchable_profiles(me).exists())

    def test_pages_render(self):
        me, bride = member("g", "groom", "9000000005"), member("b", "bride", "9000000006")
        admin = User.objects.create_superuser("adm@t.example", "9000000008", PW, full_name="Admin")
        for url in ["/", "/plans/", "/login/", "/register/", "/latest/", "/password/forgot/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(me)
        urls = ["/dashboard/", "/browse/?age_min=20&city=gun", "/profile/", f"/profiles/{bride.profile.code}/", "/shortlist/",
                "/interests/", "/contact-requests/", "/notifications/", "/plans/", "/latest/"]
        urls += [f"/settings/{t}/" for t in ["preferences", "notifications", "privacy", "security", "billing", "account"]]
        urls += [f"/profile/edit/{s}/" for s in ["personal", "career", "family", "faith", "partner", "photos"]]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(self.client.get("/console/").status_code, 403)
        self.client.force_login(admin)
        for url in ["/console/", "/console/users/", "/console/moderation/", "/console/billing/", "/console/contact-requests/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
