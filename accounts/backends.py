from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

from .models import User


class EmailOrMobileBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        username = (username or kwargs.get("email") or "").strip()
        user = User.objects.filter(Q(email__iexact=username) | Q(mobile=username)).first()
        if user is None:
            User().set_password(password)  # equalise response time
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
