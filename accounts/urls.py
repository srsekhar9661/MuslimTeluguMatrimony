from django.contrib.auth import views as auth
from django.urls import path, reverse_lazy

from . import views

urlpatterns = [
    path("register/", views.register, name="register"),
    path("verify/", views.verify_otp, name="verify_otp"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("notifications/", views.notifications, name="notifications"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/action/", views.account_action, name="account_action"),
    path("settings/<str:tab>/", views.settings_view, name="settings_tab"),
    path("password/forgot/", auth.PasswordResetView.as_view(
        template_name="accounts/simple_form.html", email_template_name="accounts/reset_email.txt",
        success_url=reverse_lazy("password_reset_done"), extra_context={"title": "Reset your password", "button": "Send reset link"},
    ), name="password_reset"),
    path("password/sent/", auth.PasswordResetDoneView.as_view(
        template_name="accounts/simple_form.html",
        extra_context={"title": "Check your email", "note": "If that address is registered, a reset link is on its way. In demo mode it prints in the server terminal."},
    ), name="password_reset_done"),
    path("password/<uidb64>/<token>/", auth.PasswordResetConfirmView.as_view(
        template_name="accounts/simple_form.html", success_url=reverse_lazy("login"),
        extra_context={"title": "Choose a new password", "button": "Save password"},
    ), name="password_reset_confirm"),
]
