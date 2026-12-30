"""DRF token authentication with sliding inactivity session timeout."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import authentication, exceptions
import jwt

from .models import SessionToken, User
from .security import hash_token
from .security import decode_jwt


class ThanalTokenAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        token = None
        auth_header = authentication.get_authorization_header(request).decode("utf-8")
        if auth_header.startswith(f"{self.keyword} "):
            token = auth_header[len(self.keyword) + 1:].strip()
        elif "thanal_session" in request.COOKIES:
            token = request.COOKIES.get("thanal_session")
        if not token:
            return None

        if token.count(".") == 2:
            try:
                payload = decode_jwt(token, "access")
                user = User.objects.filter(id=int(payload["sub"]), is_active=True).first()
                if not user:
                    raise exceptions.AuthenticationFailed("User unavailable.")
                return (user, token)
            except (jwt.InvalidTokenError, KeyError, ValueError, TypeError) as exc:
                raise exceptions.AuthenticationFailed("Invalid or expired access token.") from exc

        th = hash_token(token)
        try:
            sess = SessionToken.objects.select_related("user").get(token_hash=th)
        except SessionToken.DoesNotExist:
            raise exceptions.AuthenticationFailed("Session not found. Please sign in again.")

        now = timezone.now()
        timeout = timedelta(seconds=settings.THANAL_SESSION_TIMEOUT_SECONDS)
        if sess.expires_at < now or (now - sess.last_active_at) > timeout:
            sess.delete()
            raise exceptions.AuthenticationFailed("Your session timed out due to inactivity.")

        if not sess.user.is_active:
            raise exceptions.AuthenticationFailed("Account unavailable.")

        sess.last_active_at = now
        sess.expires_at = now + timeout
        sess.save(update_fields=["last_active_at", "expires_at"])
        return (sess.user, sess)
