"""
Кастомные сериализаторы аутентификации для email-only регистрации.

dj-rest-auth по умолчанию требует username в RegisterSerializer.
Этот модуль предоставляет EmailOnlyRegisterSerializer — регистрация
только через email + пароль, без поля username в API.

Username генерируется автоматически и гарантированно уникально:
  - base = local-part email (до '@'), max 30 символов
  - если уже занято → добавляется 8-символьный hex-суффикс из uuid4
  - цикл повторяется максимум 10 раз; при неудаче — полный uuid4
"""

from __future__ import annotations

import uuid

from allauth.account.adapter import get_adapter
from allauth.account.utils import setup_user_email
from dj_rest_auth.registration.serializers import RegisterSerializer
from dj_rest_auth.serializers import UserDetailsSerializer
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from rest_framework import serializers


def _safe_user_profile(user: object) -> object | None:
    """Безопасно достаёт ``user.profile``: ``RelatedObjectDoesNotExist`` → ``None``."""
    try:
        return getattr(user, "profile", None)
    except ObjectDoesNotExist:
        return None


def _unique_username(email: str) -> str:
    """Возвращает уникальный username на основе local-part email."""
    User = get_user_model()  # noqa: N806
    base = email.split("@")[0][:30]
    candidate = base
    for _ in range(10):
        if not User.objects.filter(username=candidate).exists():
            return candidate
        suffix = uuid.uuid4().hex[:8]
        candidate = f"{base[:21]}_{suffix}"
    return uuid.uuid4().hex[:30]


class EmailOnlyRegisterSerializer(RegisterSerializer):
    """
    Сериализатор регистрации без поля username.

    Переопределяет RegisterSerializer из dj-rest-auth:
    убирает обязательный username, автогенерирует его из email
    с гарантией уникальности.
    """

    username = None  # type: ignore[assignment]
    password1 = serializers.CharField(label="Password", write_only=True, style={"input_type": "password"})
    password2 = serializers.CharField(label="Confirm password", write_only=True, style={"input_type": "password"})

    def get_cleaned_data(self) -> dict:
        return {
            "email": self.validated_data.get("email", ""),
            "password1": self.validated_data.get("password1", ""),
        }

    def save(self, request: object) -> object:  # type: ignore[override]
        adapter = get_adapter()
        self.cleaned_data = self.get_cleaned_data()

        email = self.cleaned_data["email"]
        username = _unique_username(email)

        user = adapter.new_user(request)  # type: ignore[arg-type]
        user.email = email
        user.username = username
        adapter.save_user(request, user, self, commit=False)  # type: ignore[arg-type]
        user.set_password(self.cleaned_data["password1"])
        user.save()
        setup_user_email(request, user, [])  # type: ignore[arg-type]
        return user


class UserWithProfileDetailsSerializer(UserDetailsSerializer):
    """
    Расширенный сериализатор `/auth/user/` для dj-rest-auth.

    Добавляет признаки администратора, чтобы фронт мог скрывать/показывать
    админ-функции (например, ссылку на Swagger-документацию):

    - ``is_staff`` / ``is_superuser`` — стандартные Django-флаги.
    - ``account_type`` — тип аккаунта из связанного UserProfile
      (``CUSTOMER`` / ``B2B`` / ``EMPLOYEE`` / ``ADMIN``).
    - ``is_admin`` — производный признак: ``True``, если пользователь является
      администратором по любой из бизнес-схем (``is_staff`` или
      ``account_type == "ADMIN"``).
    """

    is_staff = serializers.BooleanField(read_only=True)
    is_superuser = serializers.BooleanField(read_only=True)
    account_type = serializers.SerializerMethodField()
    is_admin = serializers.SerializerMethodField()

    class Meta(UserDetailsSerializer.Meta):
        fields = tuple(UserDetailsSerializer.Meta.fields) + (
            "is_staff",
            "is_superuser",
            "account_type",
            "is_admin",
        )
        read_only_fields = tuple(getattr(UserDetailsSerializer.Meta, "read_only_fields", ())) + (
            "is_staff",
            "is_superuser",
            "account_type",
            "is_admin",
        )

    def get_account_type(self, obj: object) -> str | None:
        profile = _safe_user_profile(obj)
        return getattr(profile, "account_type", None) if profile is not None else None

    def get_is_admin(self, obj: object) -> bool:
        if getattr(obj, "is_staff", False) or getattr(obj, "is_superuser", False):
            return True
        profile = _safe_user_profile(obj)
        return bool(profile is not None and getattr(profile, "account_type", None) == "ADMIN")
