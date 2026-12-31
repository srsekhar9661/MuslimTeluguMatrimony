# Telugu Muslim Matrimony (Django demo)

## Run it

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py seed_demo
    python manage.py runserver

Open http://127.0.0.1:8000. Run the tests with `python manage.py test`.

## Demo logins (password `Nikah@Demo2026`)

| Email | Role |
|---|---|
| imran@demo.example | Groom with a Gold plan, has a pending contact request to Ayesha |
| ayesha@demo.example | Bride who can accept the interest and approve the request |
| sana@demo.example | Free member (try checkout) |
| admin@demo.example | Administrator (/console/ and /django-admin/) |

Try the core rule: log in as Ayesha, approve under **Contact requests**, then log in as Imran and open her profile.

## Where things are

| Path | Contents |
|---|---|
| `accounts/` | Email or mobile login, OTP, settings, notifications, sessions, audit log |
| `profiles/` | Profile wizard, search, shortlist, interests, contact requests |
| `profiles/services.py` | All business rules, including contact authorisation |
| `billing/` | Plans, subscriptions, mock gateway with signature check and webhook |
| `console/` | Admin panel, banners, FAQs, success stories |
| `static/js/app.js` | Scroll reveal, bottom sheet, infinite scroll, toasts |

## Scroll and popup behaviour

- Cards rise from the bottom as they scroll into view.
- On the landing page and dashboard, reaching the end slides up a "Just joined" sheet.
- While a page is open, it checks every 30 seconds and pops up newly published profiles.
- Search loads more results as you scroll.
- "Reduce motion" device settings switch the animations off.

## Defaults chosen for the open decisions (section 9)

| Decision | Demo choice | Change it in |
|---|---|---|
| Moderation | Publish immediately, admin verifies afterwards | `PROFILE_MODERATION=1` |
| Free limits | 15 views a day, 5 interests, 10 shortlists | `FREE_LIMITS` in settings |
| Plan entitlements | Silver, Gold, Platinum (sample prices) | Admin > Plans and payments |
| Revoking approval | Owner can withdraw at any time | `services.decide_contact` |
| Messaging | Not included | |
| Contact fields | Owner picks mobile, email and/or wali number | |

## Not production ready yet

- OTP and SMS: the code is shown on screen. No SMS provider is connected.
- Payments: mock only. Integrate Razorpay (or another gateway) in `billing/gateway.py`.
- Email: printed to the terminal.
- Telugu and Urdu: the preference is saved, but the pages are not translated.
- Renewal is manual. There is no auto-debit.
- Before deploying: set `DEMO_MODE=0`, `SECRET_KEY`, `PAYMENT_SECRET`, `ALLOWED_HOSTS`; use PostgreSQL,
  object storage for photos, a shared cache for login rate limits, and add rate limits to OTP resend and registration.
  Serve static files through your web server. `DEMO_MODE=0` requires HTTPS.


## Application screenshots

### Homepage
![Homepage](screenshots/homepage.png)

### Profile Homepage
![Profile Homepage](screenshots/profileDashboard.png)