# Version 2 - Dealer portal, buyer portal, image pipeline

Everything below was changed on top of the existing EstateFlow project (nothing was replaced, no data is deleted).

## Database model changes (run `makemigrations` + `migrate`)

| Model | Change |
|---|---|
| `accounts.User` | `Role` labels only: `owner` is now shown as **Dealer**, `customer` as **Buyer** (stored values unchanged, so existing users keep working). New helper `is_dealer_role`. |
| `accounts.UserProfile` | + `office_address`; `company_name` is now the "business / agency name". |
| `properties.PropertyCategory` | + `segment` (Residential / Commercial, indexed), + `has_rooms` (are bedrooms relevant for this type?). New default types: Office Space, Shops & Showrooms, Warehouses. |
| `properties.Property` | + `locality`, + `address`, + `area_value` and `area_unit` (sq ft, sq m, sq yd, cent, guntha, acre; `area_sqft` is recalculated automatically so search keeps working), `approval_status` gains **Draft** (Approved is now labelled **Published**). New indexes `(city, locality)` and `(owner, approval_status)`. |
| `properties.PropertyReport` (new) | Buyer reports of listings (reason, details, status, admin note). One open report per user per listing (partial unique constraint). |
| existing models reused unchanged | `PropertyImage` (multiple photos + `is_cover`), `Favorite`, `Booking` (viewing requests), `Inquiry` (enquiries; the dealer is `inquiry.property.owner`), `Notification`, chat models. |

Visibility rule used everywhere (site, REST API, chatbot): only **Published AND Available** listings are public.

## Files created (26 + 15 photos)
- `dealers/__init__.py`
- `dealers/admin.py`
- `dealers/apps.py`
- `dealers/forms.py`
- `dealers/migrations/__init__.py`
- `dealers/models.py`
- `dealers/tests.py`
- `dealers/urls.py`
- `dealers/views.py`
- `properties/imaging.py`
- `properties/management/commands/assign_property_images.py`
- `properties/management/commands/check_db.py`
- `properties/management/commands/setup_marketplace.py`
- `properties/setup.py`
- `properties/tests_imaging.py`
- `requirements-postgres-pure.txt`
- `requirements-postgres.txt`
- `static/js/emi.js`
- `static/js/property_form.js`
- `static/js/segment_filter.js`
- `templates/dealers/landing.html`
- `templates/dealers/login.html`
- `templates/dealers/profile.html`
- `templates/dealers/property_detail.html`
- `templates/dealers/register.html`
- `templates/partials/field.html`
- `seed_images/` - your 12 photos (`p1`-`p6` residential, `C1`/`c2`-`c6` commercial). `p1`, `p2`, `p6` had a stray strip of another picture along the bottom: cleaned copies are used and the untouched originals are kept in `seed_images/_originals_with_artifacts/`.

## Files changed (52)
- `.env.example`
- `accounts/admin.py`
- `accounts/forms.py`
- `accounts/models.py`
- `accounts/tests.py`
- `chatbot/groq_client.py`
- `chatbot/retrieval.py`
- `chatbot/views.py`
- `config/settings.py`
- `config/urls.py`
- `core/context_processors.py`
- `core/tests_helpers.py`
- `core/views.py`
- `dashboard/views.py`
- `properties/admin.py`
- `properties/api.py`
- `properties/apps.py`
- `properties/filters.py`
- `properties/forms.py`
- `properties/management/commands/seed_demo.py`
- `properties/models.py`
- `properties/tests.py`
- `properties/urls.py`
- `properties/views.py`
- `requirements.txt`
- `static/css/main.css`
- `static/js/chatbot.js`
- `templates/accounts/login.html`
- `templates/accounts/register.html`
- `templates/bookings/form.html`
- `templates/bookings/manage.html`
- `templates/bookings/mine.html`
- `templates/core/about.html`
- `templates/core/home.html`
- `templates/core/privacy.html`
- `templates/core/terms.html`
- `templates/dashboard/admin_home.html`
- `templates/dashboard/customer_home.html`
- `templates/dashboard/owner_home.html`
- `templates/inquiries/form.html`
- `templates/inquiries/manage.html`
- `templates/inquiries/mine.html`
- `templates/notifications/list.html`
- `templates/partials/chatbot.html`
- `templates/partials/footer.html`
- `templates/partials/navbar.html`
- `templates/partials/sidebar.html`
- `templates/properties/_card.html`
- `templates/properties/detail.html`
- `templates/properties/form.html`
- `templates/properties/list.html`
- `templates/properties/mine.html`
