from datetime import timedelta

from django.utils import timezone

from .models import UserSession


class TrackSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user, key = request.user, request.session.session_key
        if user.is_authenticated and key:
            row = UserSession.objects.filter(session_key=key).first()
            if not row:
                UserSession.objects.create(user=user, session_key=key, user_agent=request.headers.get("user-agent", "")[:200])
            elif timezone.now() - row.last_seen > timedelta(minutes=5):
                row.save()
        return self.get_response(request)
