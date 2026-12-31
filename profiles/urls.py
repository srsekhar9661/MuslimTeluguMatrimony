from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("browse/", views.browse, name="browse"),
    path("latest/", views.latest, name="latest"),
    path("profile/", views.my_profile, name="my_profile"),
    path("profile/edit/", views.wizard, name="wizard"),
    path("profile/edit/<str:step>/", views.wizard, name="wizard_step"),
    path("profiles/<str:code>/", views.detail, name="detail"),
    path("profiles/<str:code>/act/", views.act, name="act"),
    path("api/profiles/<str:code>/contact/", views.contact_api, name="contact_api"),
    path("photos/<int:pk>/", views.photo, name="photo"),
    path("shortlist/", views.shortlist, name="shortlist"),
    path("interests/", views.interests, name="interests"),
    path("contact-requests/", views.contact_requests, name="requests"),
]
