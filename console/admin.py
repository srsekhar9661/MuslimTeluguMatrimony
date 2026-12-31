from django.contrib import admin

from accounts.models import AuditLog, Notification, User
from billing.models import Payment, Plan, Subscription
from profiles.models import ContactRequest, Interest, Profile, Report

from .models import FAQ, Banner, SuccessStory


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ["full_name", "email", "kind", "status", "mobile_verified"]
    list_filter = ["kind", "status"]
    search_fields = ["full_name", "email", "mobile"]
    exclude = ["password"]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ["code", "display_name", "status", "verified", "city"]
    list_filter = ["status", "verified"]
    search_fields = ["code", "display_name"]


class ReadOnly(admin.ModelAdmin):
    """Consent and money records are audit trails: nobody edits them by hand."""
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register([ContactRequest, Payment, Subscription, AuditLog], ReadOnly)
admin.site.register([Plan, Report, Interest, Notification, Banner, FAQ, SuccessStory])
