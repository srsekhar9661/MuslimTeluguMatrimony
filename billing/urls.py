from django.urls import path

from . import views

urlpatterns = [
    path("plans/", views.plans, name="plans"),
    path("checkout/<int:pk>/", views.checkout, name="checkout"),
    path("pay/<str:order_id>/", views.pay, name="pay"),
    path("payments/verify/", views.verify, name="payment_verify"),
    path("payments/webhook/", views.webhook, name="payment_webhook"),
    path("subscription/cancel/", views.cancel_renewal, name="cancel_renewal"),
]
