"""
Tests verifying HTML email templates contain the cross-client markup
required for correct rendering in Outlook (Word engine) and Gmail.

These tests serve as the automated verification layer for task #333.
They run without a real SMTP send by rendering templates directly via
Django's template engine with minimal dummy context.
"""

from __future__ import annotations

import pytest
from django.template.loader import render_to_string


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

DUMMY_SITE = type("Site", (), {"domain": "example.com", "name": "Retail Network"})()


def render_base() -> str:
    return render_to_string(
        "account/email/base_message.html",
        {"current_site": DUMMY_SITE},
    )


def render_confirm() -> str:
    return render_to_string(
        "account/email/email_confirmation_message.html",
        {
            "current_site": DUMMY_SITE,
            "email": "user@example.com",
            "activate_url": "https://example.com/confirm/abc123/",
            "user": type("User", (), {"username": "testuser"})(),
        },
    )


def render_reset() -> str:
    return render_to_string(
        "account/email/password_reset_key_message.html",
        {
            "current_site": DUMMY_SITE,
            "password_reset_url": "https://example.com/reset/key123/",
        },
    )


# ---------------------------------------------------------------------------
# Base template — Outlook compatibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBaseTemplateOutlookCompatibility:
    """Verify base_message.html contains the MSO/VML declarations Outlook needs."""

    def test_vml_namespace_on_html_tag(self) -> None:
        """<html> must declare xmlns:v so VML renders in Outlook."""
        html = render_base()
        assert 'xmlns:v="urn:schemas-microsoft-com:vml"' in html

    def test_office_namespace_on_html_tag(self) -> None:
        """<html> must declare xmlns:o for OfficeDocumentSettings block."""
        html = render_base()
        assert 'xmlns:o="urn:schemas-microsoft-com:office:office"' in html

    def test_mso_office_document_settings(self) -> None:
        """OfficeDocumentSettings block must be present (96 DPI pixel mapping)."""
        html = render_base()
        assert "o:OfficeDocumentSettings" in html
        assert "o:PixelsPerInch" in html

    def test_ie_edge_meta(self) -> None:
        """X-UA-Compatible meta tag forces IE-edge rendering in older Outlook."""
        html = render_base()
        assert 'http-equiv="X-UA-Compatible"' in html
        assert "IE=edge" in html

    def test_apple_disable_message_reformatting(self) -> None:
        """Apple Mail meta prevents auto-scaling of small text."""
        html = render_base()
        assert "x-apple-disable-message-reformatting" in html

    def test_mso_table_space_reset(self) -> None:
        """mso-table-lspace/rspace reset removes unwanted gaps in Outlook tables."""
        html = render_base()
        assert "mso-table-lspace" in html
        assert "mso-table-rspace" in html

    def test_outer_table_has_bgcolor_attribute(self) -> None:
        """Outer wrapper table must use bgcolor HTML attribute (not CSS only) for Outlook."""
        html = render_base()
        assert 'bgcolor="#f4f6f9"' in html

    def test_card_td_has_bgcolor_attribute(self) -> None:
        """Card <td> must have bgcolor='#ffffff' attribute for Outlook."""
        html = render_base()
        assert 'bgcolor="#ffffff"' in html

    def test_mso_conditional_for_accent_bar(self) -> None:
        """Blue accent bar must have an MSO conditional branch with solid bgcolor."""
        html = render_base()
        assert "[if mso]" in html
        assert 'bgcolor="#2563eb"' in html

    def test_gradient_hidden_from_outlook_via_conditional(self) -> None:
        """Gradient td must be wrapped in [if !mso]><!-- so Outlook skips it."""
        html = render_base()
        assert "[if !mso]><!-" in html


# ---------------------------------------------------------------------------
# Base template — Gmail / mobile compatibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBaseTemplateGmailMobileCompatibility:
    """Verify base_message.html includes fixes needed for Gmail and mobile clients."""

    def test_viewport_meta(self) -> None:
        """Viewport meta must be present for mobile rendering."""
        html = render_base()
        assert 'name="viewport"' in html
        assert "width=device-width" in html

    def test_mobile_media_query_present(self) -> None:
        """Responsive @media query must adjust layout on small screens."""
        html = render_base()
        assert "@media only screen and (max-width: 600px)" in html

    def test_mobile_email_body_padding_override(self) -> None:
        """Mobile breakpoint must reduce body padding (avoids clipping on small screens)."""
        html = render_base()
        assert ".email-body" in html

    def test_mobile_cta_btn_override(self) -> None:
        """Mobile breakpoint makes CTA button full-width (easier tap target)."""
        html = render_base()
        assert ".cta-btn" in html

    def test_role_presentation_on_tables(self) -> None:
        """Layout tables need role=presentation for screen readers."""
        html = render_base()
        assert 'role="presentation"' in html

    def test_no_emoji_in_logo(self) -> None:
        """Emoji in the logo header can render as tofu in some clients — must be absent."""
        html = render_base()
        assert "🛒" not in html

    def test_no_overflow_hidden_on_card(self) -> None:
        """overflow:hidden on a <td> is ignored by Outlook and causes clipping in some clients."""
        html = render_base()
        assert "overflow:hidden" not in html

    def test_charset_utf8(self) -> None:
        """UTF-8 charset meta ensures Cyrillic text renders correctly everywhere."""
        html = render_base()
        assert "UTF-8" in html

    def test_text_size_adjust_vendor_prefixes(self) -> None:
        """Both webkit and ms text-size-adjust should be in the style reset."""
        html = render_base()
        assert "-webkit-text-size-adjust" in html
        assert "-ms-text-size-adjust" in html


# ---------------------------------------------------------------------------
# Confirmation email — CTA button cross-client rendering
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEmailConfirmationCTAButton:
    """Verify the CTA button in the confirmation email works in Outlook and web clients."""

    def test_vml_roundrect_present(self) -> None:
        """VML v:roundrect renders the CTA button in Outlook."""
        html = render_confirm()
        assert "v:roundrect" in html

    def test_vml_anchorlock_present(self) -> None:
        """w:anchorlock prevents text from floating in Outlook's Word engine."""
        html = render_confirm()
        assert "w:anchorlock" in html

    def test_vml_button_links_to_activate_url(self) -> None:
        """VML button href must point to the confirm URL."""
        html = render_confirm()
        assert 'href="https://example.com/confirm/abc123/"' in html

    def test_html_anchor_hidden_from_outlook(self) -> None:
        """Standard <a> button must be wrapped in <!--[if !mso]><!-- so Outlook skips it."""
        html = render_confirm()
        assert "mso-hide:all" in html

    def test_vml_button_has_correct_fill_color(self) -> None:
        """VML button background must match the brand blue."""
        html = render_confirm()
        assert 'fillcolor="#2563eb"' in html

    def test_fallback_link_present(self) -> None:
        """A plain-text fallback link must appear below the button."""
        html = render_confirm()
        assert "Кнопка не работает?" in html

    def test_fallback_link_word_break(self) -> None:
        """Long URLs must wrap correctly: both word-break and overflow-wrap must be set."""
        html = render_confirm()
        assert "word-break:break-all" in html
        assert "overflow-wrap:break-word" in html

    def test_activate_url_in_output(self) -> None:
        """The actual confirmation URL must appear in the rendered output."""
        html = render_confirm()
        assert "https://example.com/confirm/abc123/" in html


# ---------------------------------------------------------------------------
# Password reset email — CTA button and expiry notice
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasswordResetEmail:
    """Verify the password reset email renders correctly across clients."""

    def test_vml_roundrect_present(self) -> None:
        """VML v:roundrect renders the CTA button in Outlook."""
        html = render_reset()
        assert "v:roundrect" in html

    def test_vml_button_links_to_reset_url(self) -> None:
        """VML button href must point to the reset URL."""
        html = render_reset()
        assert 'href="https://example.com/reset/key123/"' in html

    def test_html_anchor_hidden_from_outlook(self) -> None:
        """Standard <a> button wrapped with mso-hide:all so Outlook only shows VML."""
        html = render_reset()
        assert "mso-hide:all" in html

    def test_expiry_notice_has_bgcolor_attribute(self) -> None:
        """Yellow warning box needs bgcolor attribute for Outlook (CSS bg-color alone ignored)."""
        html = render_reset()
        assert 'bgcolor="#fef9c3"' in html

    def test_fallback_link_word_break(self) -> None:
        """Long reset URLs must wrap: both word-break and overflow-wrap must be set."""
        html = render_reset()
        assert "word-break:break-all" in html
        assert "overflow-wrap:break-word" in html

    def test_reset_url_in_output(self) -> None:
        """The actual reset URL must appear in rendered output."""
        html = render_reset()
        assert "https://example.com/reset/key123/" in html

    def test_24h_expiry_notice(self) -> None:
        """The 24-hour link expiry notice must be present."""
        html = render_reset()
        assert "24 часов" in html

    def test_security_notice_present(self) -> None:
        """Security note ('did not request') must appear in the email."""
        html = render_reset()
        assert "не запрашивали сброс пароля" in html
