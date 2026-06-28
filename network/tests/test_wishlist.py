"""Тесты для моделей и API вишлиста."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from network.models import Wishlist, WishlistItem

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(username="wishlist_user", email="wish@test.com", password="pass123")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(username="other_user", email="other@test.com", password="pass123")


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def other_client(other_user):
    client = APIClient()
    client.force_authenticate(user=other_user)
    return client


class TestWishlistModel:
    def test_wishlist_created_auto_on_get(self, auth_client):
        url = reverse("wishlist")
        resp = auth_client.get(url)
        assert resp.status_code == 200
        assert "items" in resp.data

    def test_wishlist_is_empty_initially(self, auth_client):
        resp = auth_client.get(reverse("wishlist"))
        assert resp.data["items"] == []
        assert resp.data["items_count"] == 0

    def test_wishlist_str(self, user, db):
        wishlist = Wishlist.objects.create(user=user)
        assert "wishlist_user" in str(wishlist)


class TestWishlistItemModel:
    def test_item_str(self, user, db):
        wishlist = Wishlist.objects.create(user=user)
        item = WishlistItem.objects.create(
            wishlist=wishlist,
            name="Test Item",
            priority=WishlistItem.Priority.HIGH,
        )
        assert "Test Item" in str(item)

    def test_default_status_is_want(self, user, db):
        wishlist = Wishlist.objects.create(user=user)
        item = WishlistItem.objects.create(wishlist=wishlist, name="X")
        assert item.status == WishlistItem.Status.WANT

    def test_default_priority_is_medium(self, user, db):
        wishlist = Wishlist.objects.create(user=user)
        item = WishlistItem.objects.create(wishlist=wishlist, name="X")
        assert item.priority == WishlistItem.Priority.MEDIUM


class TestWishlistItemAPI:
    def test_add_item(self, auth_client):
        url = reverse("wishlistitem-list")
        resp = auth_client.post(url, {"name": "Dyson V15", "price": "49990", "priority": "HIGH"}, format="json")
        assert resp.status_code == 201
        assert resp.data["name"] == "Dyson V15"
        assert resp.data["priority"] == "HIGH"

    def test_list_items(self, auth_client, user, db):
        wishlist = Wishlist.objects.create(user=user)
        WishlistItem.objects.create(wishlist=wishlist, name="Item 1", price=Decimal("1000"))
        WishlistItem.objects.create(wishlist=wishlist, name="Item 2", price=Decimal("2000"))
        resp = auth_client.get(reverse("wishlistitem-list"))
        assert resp.status_code == 200
        assert len(resp.data) == 2

    def test_update_status(self, auth_client, user, db):
        wishlist = Wishlist.objects.create(user=user)
        item = WishlistItem.objects.create(wishlist=wishlist, name="Book")
        url = reverse("wishlistitem-detail", kwargs={"pk": item.pk})
        resp = auth_client.patch(url, {"status": "BOUGHT"}, format="json")
        assert resp.status_code == 200
        assert resp.data["status"] == "BOUGHT"

    def test_delete_item(self, auth_client, user, db):
        wishlist = Wishlist.objects.create(user=user)
        item = WishlistItem.objects.create(wishlist=wishlist, name="Delete me")
        url = reverse("wishlistitem-detail", kwargs={"pk": item.pk})
        resp = auth_client.delete(url)
        assert resp.status_code == 204
        assert not WishlistItem.objects.filter(pk=item.pk).exists()

    def test_users_cannot_see_each_others_items(self, auth_client, other_client, user, other_user, db):
        wishlist = Wishlist.objects.create(user=user)
        WishlistItem.objects.create(wishlist=wishlist, name="Secret item")
        resp = other_client.get(reverse("wishlistitem-list"))
        assert resp.status_code == 200
        assert len(resp.data) == 0

    def test_total_price_in_wishlist(self, auth_client, user, db):
        wishlist = Wishlist.objects.create(user=user)
        WishlistItem.objects.create(wishlist=wishlist, name="A", price=Decimal("1000"), status="WANT")
        WishlistItem.objects.create(wishlist=wishlist, name="B", price=Decimal("2000"), status="WANT")
        WishlistItem.objects.create(wishlist=wishlist, name="C", price=Decimal("500"), status="BOUGHT")
        resp = auth_client.get(reverse("wishlist"))
        assert resp.status_code == 200
        assert Decimal(resp.data["total_price"]) == Decimal("3000")

    def test_unauthenticated_returns_401(self):
        client = APIClient()
        resp = client.get(reverse("wishlist"))
        assert resp.status_code == 401

    def test_add_item_with_url_and_notes(self, auth_client):
        url = reverse("wishlistitem-list")
        resp = auth_client.post(url, {
            "name": "AirPods Pro",
            "url": "https://apple.com/airpods-pro",
            "price": "19990",
            "priority": "MEDIUM",
            "notes": "Белые, 2-е поколение",
        }, format="json")
        assert resp.status_code == 201
        assert resp.data["url"] == "https://apple.com/airpods-pro"
        assert resp.data["notes"] == "Белые, 2-е поколение"

    def test_priority_ordering_high_before_medium_before_low(self, auth_client, user, db):
        wishlist = Wishlist.objects.create(user=user)
        WishlistItem.objects.create(wishlist=wishlist, name="Low item", priority="LOW")
        WishlistItem.objects.create(wishlist=wishlist, name="High item", priority="HIGH")
        WishlistItem.objects.create(wishlist=wishlist, name="Medium item", priority="MEDIUM")
        resp = auth_client.get(reverse("wishlistitem-list"))
        assert resp.status_code == 200
        priorities = [item["priority"] for item in resp.data]
        assert priorities == ["HIGH", "MEDIUM", "LOW"]


class TestShoppingAdviceAPI:
    def _mock_llm(self):
        mock_response = MagicMock()
        mock_response.content = "Купите сейчас: iPhone"
        mock_response.tokens_input = 10
        mock_response.tokens_output = 20
        mock_response.cost_usd = Decimal("0.001")
        return mock_response

    def test_shopping_advice_ok(self, auth_client):
        with patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory:
            mock_provider = MagicMock()
            mock_provider.chat.return_value = self._mock_llm()
            mock_factory.return_value = mock_provider
            resp = auth_client.post(reverse("ai-shopping-advice"), {"budget": "10000"}, format="json")
        assert resp.status_code == 200
        assert "advice" in resp.data

    def test_shopping_advice_negative_budget_rejected(self, auth_client):
        resp = auth_client.post(reverse("ai-shopping-advice"), {"budget": "-500"}, format="json")
        assert resp.status_code == 400

    def test_shopping_advice_provider_error_returns_503(self, auth_client):
        with patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory:
            mock_factory.return_value.chat.side_effect = Exception("Connection refused")
            resp = auth_client.post(reverse("ai-shopping-advice"), {}, format="json")
        assert resp.status_code == 503

    def test_chat_ok(self, auth_client):
        with patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory:
            mock_provider = MagicMock()
            mock_provider.chat.return_value = self._mock_llm()
            mock_factory.return_value = mock_provider
            resp = auth_client.post(reverse("ai-chat"), {"message": "Что купить?"}, format="json")
        assert resp.status_code == 200
        assert "reply" in resp.data

    def test_chat_empty_message_rejected(self, auth_client):
        resp = auth_client.post(reverse("ai-chat"), {"message": ""}, format="json")
        assert resp.status_code == 400

    def test_chat_message_too_long_rejected(self, auth_client):
        resp = auth_client.post(reverse("ai-chat"), {"message": "x" * 2001}, format="json")
        assert resp.status_code == 400

    def test_chat_provider_error_returns_503(self, auth_client):
        with patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory:
            mock_factory.return_value.chat.side_effect = RuntimeError("LLM unavailable")
            resp = auth_client.post(reverse("ai-chat"), {"message": "Привет"}, format="json")
        assert resp.status_code == 503

    def test_chat_unauthenticated_returns_401(self):
        resp = APIClient().post(reverse("ai-chat"), {"message": "Привет"}, format="json")
        assert resp.status_code == 401

    def test_shopping_advice_unauthenticated_returns_401(self):
        resp = APIClient().post(reverse("ai-shopping-advice"), {}, format="json")
        assert resp.status_code == 401
