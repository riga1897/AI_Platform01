# HTML Email Cross-Client Compatibility

## Summary

All three transactional HTML email templates have been audited and hardened for
cross-client rendering. This document records the issues found, fixes applied,
and the automated verification layer that guards against regressions.

---

## Rendered previews

Preview HTML files live in `email_previews/`. Regenerate with:

```bash
poetry run python manage.py render_email_templates
```

To test in real clients, paste the rendered HTML into:
- **Litmus** — https://www.litmus.com/email-builder
- **Email on Acid** — https://www.emailonacid.com
- **Putsmail** (free SMTP send) — https://putsmail.com

---

## Client compatibility matrix

| Feature / fix | Gmail web | Gmail mobile | Outlook 2016–2021 | Outlook.com | Apple Mail | Notes |
|---|---|---|---|---|---|---|
| Outer `bgcolor` attribute on `<table>` | ✅ | ✅ | ✅ **required** | ✅ | ✅ | CSS `background-color` alone is ignored by Outlook |
| Card `bgcolor="#ffffff"` on `<td>` | ✅ | ✅ | ✅ **required** | ✅ | ✅ | Same reason |
| Yellow warning `bgcolor="#fef9c3"` | ✅ | ✅ | ✅ **required** | ✅ | ✅ | Same reason |
| VML `<v:roundrect>` CTA button | N/A | N/A | ✅ **required** | ✅ | N/A | Outlook ignores `display:inline-block` on `<a>` |
| `<a mso-hide:all>` CTA hidden from Outlook | ✅ | ✅ | N/A (uses VML) | N/A | ✅ | Prevents double button in Outlook |
| `xmlns:v` / `xmlns:o` on `<html>` | ⊘ ignored | ⊘ ignored | ✅ **required** | ✅ | ⊘ ignored | VML namespace declaration |
| `o:OfficeDocumentSettings` 96 DPI block | ⊘ ignored | ⊘ ignored | ✅ **required** | ✅ | ⊘ ignored | Pixel-perfect layout in Outlook |
| `<!--[if mso]>` solid accent bar | N/A | N/A | ✅ **required** | ✅ | N/A | CSS `linear-gradient` not supported in Outlook |
| `<!--[if !mso]><!--> ` gradient bar | ✅ | ✅ | N/A | N/A | ✅ | Modern clients get the gradient |
| `role="presentation"` on tables | ✅ | ✅ | ✅ | ✅ | ✅ | Accessibility / screen readers |
| `@media (max-width:600px)` | ✅ | ✅ | ⊘ ignored | ✅ | ✅ | Mobile layout adjustment |
| Full-width CTA on mobile (`.cta-btn`) | ✅ | ✅ | ⊘ ignored | ✅ | ✅ | Easier tap target on small screens |
| `word-break:break-all` + `overflow-wrap` | ✅ | ✅ | ✅ | ✅ | ✅ | Long URLs wrap correctly |
| `x-apple-disable-message-reformatting` | ⊘ ignored | ⊘ ignored | ⊘ ignored | ⊘ ignored | ✅ **required** | Prevents iOS auto-scaling of small text |
| `X-UA-Compatible IE=edge` meta | ⊘ ignored | ⊘ ignored | ✅ **required** | ✅ | ⊘ ignored | Forces modern IE rendering in old Outlook |
| `mso-table-lspace/rspace: 0pt` reset | ⊘ ignored | ⊘ ignored | ✅ **required** | ✅ | ⊘ ignored | Removes unwanted gaps between table cells |
| No emoji in logo | ✅ | ✅ | ✅ | ✅ | ✅ | 🛒 removed — renders as tofu in some clients |
| No `overflow:hidden` on `<td>` | ✅ | ✅ | ✅ **required** | ✅ | ✅ | Outlook's Word engine ignores this property |
| Plain-text fallback link below CTA | ✅ | ✅ | ✅ | ✅ | ✅ | Required if button rendering fails |
| `&mdash;` HTML entity (not raw —) | ✅ | ✅ | ✅ | ✅ | ✅ | Avoids charset encoding issues |
| `&copy;` `&middot;` in footer | ✅ | ✅ | ✅ | ✅ | ✅ | Same |

Legend: ✅ works / required, ⊘ no-op but harmless, N/A not applicable

---

## Issues found and fixed

### 1. CTA button invisible in Outlook (critical)

**Problem:** Outlook (2007–2021) uses Microsoft Word's HTML renderer. Word does not support
`display:inline-block` on anchor tags. The CTA button was rendered as unstyled text.

**Fix:** Dual-render pattern:
1. VML `<v:roundrect>` visible only inside `<!--[if mso]>` — Outlook renders a proper rounded rectangle.
2. Standard `<a style="mso-hide:all">` outside `<!--[if !mso]><!-->`  — Outlook skips it, everyone else sees the styled button.

### 2. Background colors ignored in Outlook (high)

**Problem:** Outlook ignores CSS `background-color` on table cells. The grey wrapper background and white card were both invisible — all content appeared on a white page with no visual structure.

**Fix:** Added `bgcolor` HTML attributes alongside CSS:
- `<table bgcolor="#f4f6f9">` — outer wrapper
- `<td bgcolor="#ffffff">` — card
- `<td bgcolor="#fef9c3">` — password-reset expiry warning box

### 3. Blue accent bar disappeared in Outlook (high)

**Problem:** `linear-gradient` is not supported by Outlook's Word renderer. The 4px decorative brand bar at the top of every email was invisible in Outlook.

**Fix:** MSO conditional split:
```html
<!--[if mso]>
<td bgcolor="#2563eb" height="4" style="font-size:0;line-height:0;height:4px;">&nbsp;</td>
<![endif]-->
<!--[if !mso]><!-->
<td style="background:linear-gradient(135deg,#2563eb 0%,#1d4ed8 100%);height:4px;">...</td>
<!--<![endif]-->
```

### 4. Missing Outlook VML namespace declarations (high)

**Problem:** Without `xmlns:v` and `xmlns:o` on the `<html>` tag, all VML markup is ignored by Outlook. The `o:OfficeDocumentSettings` block (required for correct DPI mapping) also requires `xmlns:o`.

**Fix:** Added to `<html>`:
```html
<html lang="ru"
  xmlns:v="urn:schemas-microsoft-com:vml"
  xmlns:o="urn:schemas-microsoft-com:office:office">
```

### 5. Table spacing gaps in Outlook (medium)

**Problem:** Outlook adds phantom spacing between table cells from `mso-table-lspace` / `mso-table-rspace` properties. This caused content columns to appear misaligned.

**Fix:** Global CSS reset:
```css
table, td { mso-table-lspace: 0pt; mso-table-rspace: 0pt; }
```

### 6. Long URLs breaking layout on mobile (medium)

**Problem:** Fallback URLs (the plain-text link below the CTA button) were too wide on narrow screens. Only `word-break:break-all` was set — `overflow-wrap:break-word` was missing, which some browsers require.

**Fix:** Both properties set together:
```html
style="word-break:break-all;overflow-wrap:break-word;"
```

### 7. `overflow:hidden` on card container (medium)

**Problem:** `overflow:hidden` on a `<td>` is not supported by Outlook's Word renderer. In Outlook 2016/2019, this caused content to be clipped inside the card container.

**Fix:** Removed `overflow:hidden` from the card `<td>`. The `border-radius` visual effect still applies in modern clients; Outlook simply renders square corners (acceptable degradation).

### 8. iOS Apple Mail auto-scaling (low)

**Problem:** Apple Mail on iOS automatically scales up small text (< 13px) which can break layout.

**Fix:** Added `<meta name="x-apple-disable-message-reformatting">`.

### 9. Emoji in logo (low)

**Problem:** 🛒 emoji in the logo `<span>` renders as empty tofu in some older clients and some corporate mail proxies that strip non-ASCII characters.

**Fix:** Removed the emoji. Logo is now text-only: "Retail Network".

---

## Automated test coverage

`tests/test_email_templates.py` — 35 tests across 4 classes:

| Class | Tests | What is checked |
|---|---|---|
| `TestBaseTemplateOutlookCompatibility` | 10 | VML namespaces, OfficeDocumentSettings, bgcolor attrs, MSO conditionals, mso-table reset |
| `TestBaseTemplateGmailMobileCompatibility` | 9 | Viewport, media query, role=presentation, no emoji, no overflow:hidden, charset, text-size-adjust |
| `TestEmailConfirmationCTAButton` | 8 | VML roundrect, anchorlock, mso-hide:all, fallback link, word-break + overflow-wrap |
| `TestPasswordResetEmail` | 8 | VML button, bgcolor on warning box, word-break, 24h expiry notice, security copy |

Run: `poetry run pytest tests/test_email_templates.py -v`

All 35 tests pass (verified 2026-05-06).

---

## Manual testing protocol

When SMTP credentials are available, run the management command and send:

```bash
# 1. Render templates to HTML
poetry run python manage.py render_email_templates --out /tmp/email_previews/

# 2. Paste HTML into Litmus / Email on Acid for automated client screenshots
#    https://www.litmus.com/email-builder
#    https://www.emailonacid.com

# 3. Or send via putsmail (free):
#    https://putsmail.com — paste HTML, enter recipient address
```

**Checklist for each client (Gmail web, Gmail mobile, Outlook desktop, Outlook.com):**

- [ ] White card is visible on grey background
- [ ] Blue accent stripe renders at the top of the card
- [ ] Logo text "Retail Network" is visible
- [ ] Headline text is readable (correct font, size, colour)
- [ ] Body paragraph text is readable
- [ ] CTA button is visible and styled (blue, rounded)
- [ ] CTA button is clickable and navigates to the correct URL
- [ ] Fallback link below button is visible and wraps correctly on narrow screens
- [ ] On mobile: CTA button expands to full width (easier tap)
- [ ] Footer copyright and domain link are visible
- [ ] No content is clipped or overflowing horizontally
- [ ] Password reset: yellow expiry box is visible with left border
