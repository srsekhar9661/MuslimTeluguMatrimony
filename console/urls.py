from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="console"),
    path("users/", views.users, name="console_users"),
    path("moderation/", views.moderation, name="console_moderation"),
    path("billing/", views.billing, name="console_billing"),
    path("contact-requests/", views.requests_log, name="console_requests"),
]
