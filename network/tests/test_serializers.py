"""
Тесты вспомогательных сериализаторов (auth_serializers).

Тесты доменных сериализаторов catalog / network / orders / warehouse
вынесены в network/tests/serializers/<domain>.py.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist

from network.auth_serializers import _safe_user_profile, _unique_username


@pytest.mark.django_db
class TestUniqueUsername:
    """Тесты _unique_username из network/auth_serializers.py."""

    def test_returns_base_when_free(self) -> None:
        result = _unique_username("testuser@example.com")
        assert result == "testuser"

    def test_adds_suffix_on_collision(self) -> None:
        User = get_user_model()
        User.objects.create_user(username="coluser", password="x")
        result = _unique_username("coluser@example.com")
        assert result != "coluser"
        assert "_" in result or len(result) == 30

    def test_uuid_fallback_after_10_collisions(self) -> None:
        User = get_user_model()
        with patch.object(User.objects, "filter") as mock_filter:
            mock_filter.return_value.exists.return_value = True
            result = _unique_username("any@example.com")
        assert len(result) == 30


class TestSafeUserProfile:
    """Тесты безопасного доступа к связанному профилю пользователя."""

    def test_returns_none_when_related_profile_is_missing(self) -> None:
        class UserWithoutProfile:
            @property
            def profile(self):
                raise ObjectDoesNotExist

        assert _safe_user_profile(UserWithoutProfile()) is None
