from django.conf import settings


def globals(request):
    ctx = {"DEMO_MODE": settings.DEMO_MODE}
    if request.user.is_authenticated:
        ctx["unread_count"] = request.user.notifications.filter(read=False).count()
    return ctx
