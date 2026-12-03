# EstateFlow - Real Estate Management System (v2: Dealer portal + Buyer portal)

*Find Your Space. Manage Your Future.*

Django + Bootstrap 5 real-estate platform. **Dealers** register, add residential/commercial properties with photos and manage
enquiries and viewing requests. **Buyers** browse the same database, save favourites, enquire and request viewings. **Admins**
approve listings. A Groq-powered assistant answers from real published listings.

> **Honest status.** The authoring environment had no Django, no database and no internet, so the code could not be executed
> there. What *was* verified: all Python compiles; template tags balance; every `{% url %}` / `redirect()` name exists; no
> undefined names or broken project imports (AST check); the chatbot query parser and the whole image pipeline (detection, crops,
> normalisation, round-robin planning) were run on your real photos. **What has not been run: the Django server and the test-suite**
> (115 test methods are written). Run `python manage.py test` first - see Section 9.

---

## 1. Windows PowerShell - install and start

```powershell
cd C:\path\to\estateflow                 # the folder that contains manage.py
python -m venv venv
venv\Scripts\Activate.ps1                 # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt            # core packages only - no PostgreSQL driver, so it cannot be blocked
copy .env.example .env                     # skip if you already have a .env; then just edit it (Section 2)
python manage.py check_db                  # shows which database is configured and tests the connection
python manage.py makemigrations
python manage.py migrate
python manage.py assign_property_images --dry-run     # preview the photo assignment (Section 5)
python manage.py seed_demo                 # optional: demo dealers, buyers, 19 properties with your photos
python manage.py createsuperuser           # your own admin account (Section 8)
python manage.py runserver
```
Open http://127.0.0.1:8000/ . (If you already ran `makemigrations`/`migrate` for version 1, the same two commands now create the
`0002_...` migrations that add the new columns - your existing rows are kept.)

## 2. Database options (read this - your Windows policy issue)

The project **never switches database silently**: whatever `DB_ENGINE` says in `.env` is used, and a clear error explains problems.
Run `python manage.py check_db` at any time.

### Option A - SQLite (works immediately, recommended for local development)
`.env`:
```
DB_ENGINE=sqlite
```
No driver, no server. Data lives in `db.sqlite3` (git-ignored). **It is a different, empty database** from your PostgreSQL one: run
`migrate`, then `seed_demo` or `createsuperuser`. Nothing is deleted from PostgreSQL.

### Option B - PostgreSQL (intended for deployment)
1. Create the database (SQL Shell / psql as `postgres`): `CREATE DATABASE estateflow;`
2. `.env`:
```
DB_ENGINE=postgres
DB_NAME=estateflow
DB_USER=postgres
DB_PASSWORD=<the password you chose when installing PostgreSQL>
DB_HOST=localhost
DB_PORT=5432
```
3. Install a driver - two ways, try in this order:
   * `pip install -r requirements-postgres.txt` -> `psycopg[binary]` (this is the one your system blocked before).
   * `pip install -r requirements-postgres-pure.txt` -> pure-Python `psycopg`. It loads `libpq.dll` from **your own PostgreSQL
     installation** instead of a DLL bundled in the wheel. Add `C:\Program Files\PostgreSQL\<version>\bin` to your PATH (Windows
     settings -> Environment Variables), open a new terminal, then run `python manage.py check_db`.
   I cannot know what your Application Control policy allows: if both are blocked, ask the system owner to allow the PostgreSQL
   driver (do **not** disable security or download DLLs from random sites) and keep using Option A meanwhile.
   (Note: Pillow, which the project needs for images, is also a compiled package; if it were blocked you would see the error when
   uploading/normalising photos.)
4. `python manage.py migrate`

Moving data from PostgreSQL to SQLite: only possible with a working driver (`dumpdata`/`loaddata`). Demo content can always be
recreated with `seed_demo`.

## 3. Roles and accounts

| Role | Stored as | Registers at | Logs in at |
|---|---|---|---|
| Dealer | `role="owner"` (shown as "Dealer") | `/dealers/register/` | `/dealers/login/` (or the normal login - dealers are routed to their dashboard) |
| Buyer | `role="customer"` (shown as "Buyer") | `/accounts/register/` | `/accounts/login/` |
| Admin | `role="admin"` / superuser | `python manage.py createsuperuser` | `/accounts/login/`, Django admin at `/django-admin/` |

Public forms cannot create admins: the buyer form has no role field and the dealer form always creates a dealer.
The **For Dealers** pill is in the navbar on every page (also in the footer and on the homepage).

**Register a dealer:** click *For Dealers* -> *Register as a dealer* -> full name, e-mail, phone, password, optional business name and
office address -> you land on the dealer dashboard.
**Register a buyer:** *Register* in the navbar -> username, name, e-mail, phone (optional), password.

Demo logins after `seed_demo`: `admin / Admin@12345`, `owner1..3 / Owner@12345` (dealers), `customer1..3 / Customer@12345` (buyers).
Change these before showing the site publicly.

## 4. Dealer portal (`/dealers/`)

* **Dashboard** - live counts for *that* dealer only: total, active, pending approval, sold, rented, buyer enquiries, pending viewing requests; charts; performance table.
* **My properties** - tabs (Published / Pending / Drafts / Rejected / Sold / Rented), search, view, edit, delete, change status, submit for publication.
* **Add / edit property** - Residential or Commercial; type list follows the category; bedrooms/bathrooms/balconies appear only for types where they make sense (not for plots, offices, shops, warehouses) and the server enforces the same rules; area + unit; amenities; **main image + additional photos**; on edit you can add photos, pick the main image and delete photos. Buttons: *Save as draft* / *Submit for approval* (or *Publish* if approval is off).
* **Property page** (`/dealers/properties/<id>/`) - status, photos, stats, recent enquiries and viewing requests.
* **Enquiries** and **Viewing requests** - reply, change status, confirm/reject (with notifications to buyers).
* **Public dealer page** (`/dealers/profile/<id>/`) - the dealer's published, available properties.

**Ownership is enforced in the backend**: edit/delete/status/detail views check `property.owner == request.user` (admins excepted) and return HTTP 403 otherwise; the dealer property list is queried with `owner=request.user`. Hidden buttons are not the protection.

**Publishing rules.** Statuses: Draft -> Pending approval -> Published (or Rejected); Sold/Rented are availability states. A listing needs at least one photo to be submitted/published (drafts do not). Approval is controlled by `LISTINGS_REQUIRE_APPROVAL` in `.env` (default `True`: admin must approve; `False`: dealers publish instantly). Only **Published and Available** listings appear in Explore/Buy/Rent, the homepage, the REST API and chatbot answers.

## 5. Your photos: bulk assignment

Your files are in `seed_images/`: `p1`-`p6` (residential) and `C1`/`c2`-`c6` (commercial). The command accepts prefixes `r` and `p` for
residential (your files are named `p*`) and `c` for commercial, any case, JPG/JPEG/PNG/WEBP.

```powershell
python manage.py assign_property_images --dry-run                 # preview, saves nothing
python manage.py assign_property_images                           # properties that have NO image
python manage.py assign_property_images --replace-external        # also replace the old seed photos that are only external URLs
python manage.py assign_property_images --overwrite               # replace images of ALL properties (explicit opt-in)
python manage.py assign_property_images --source "C:\my\photos"    # another folder
python manage.py assign_property_images --gallery-count 4         # 1 main + 3 gallery photos per property (default 3)
python manage.py assign_property_images --trim-overlays           # heuristic: cut stray strips at the bottom of screenshot-sourced photos
```
* Residential photos go **only** to residential properties, commercial **only** to commercial ones (decided by the property type's segment).
* Deterministic round-robin by property id (no randomness). When there are more properties than photos the report lists
  **"Shared main images"** and which property codes share them. Properties with no matching group are listed in red.
* Manually uploaded images are never overwritten unless you pass `--overwrite`.
* Photos are saved as consistent **3:2 JPEGs** (centred crop; extreme panoramas such as `c4` are kept whole over a blurred background) so cards never stretch. Dealer uploads go through the same normaliser. Cards and gallery are 3:2 with `object-fit: cover`; a placeholder appears if an image is missing, and every `<img>` has an `onerror` fallback.
* `seed_demo` uses the same logic automatically when `seed_images/` contains photos (otherwise it falls back to Unsplash URLs).
* Licence note: some of your photos look like stock images (one has a "premium" crown badge). Make sure you may use them.

## 6. Buyer portal

Browse `/properties/` (Buy / Rent via the navbar or filters): search by location **and locality**, filter residential/commercial, type, buy/rent,
price range, bedrooms, area, furnishing, amenities, parking; sort; paginate. Property pages have a photo gallery with a full-screen lightbox,
price per sq ft, an EMI calculator (for sale listings), the dealer's card (+ phone for logged-in users), *Request a viewing*, *Contact dealer*,
favourites, *Report this listing* and similar properties. Buyers see *My enquiries*, *My viewing requests* and *Favorites* in their dashboard.
Buyers cannot reach any dealer page (HTTP 403).

## 7. Chatbot (one chatbot - the existing EstateFlow AI Assistant)

* Floating **"Ask EstateFlow AI"** pill on every page (pulsing ring, "AI" badge, one-time greeting bubble, "Close chat" state).
* The server first queries the database (published + available only; understands city, locality, BHK, budget such as "under 70 lakh", buy/rent, residential/commercial, office/shop/warehouse, parking) and gives **only those listings** to the model. Cards under each reply come from the database, not from the AI.
* It explains buying/renting, viewing requests and enquiries, and tells users to press **Contact dealer** on a listing.

**Configure:** https://console.groq.com/keys -> *Create API Key* (starts with `gsk_`) -> paste into `.env` as `GROQ_API_KEY=gsk_...`
-> stop and restart `runserver`. Optional: `GROQ_MODEL` (default `llama-3.3-70b-versatile`; check https://console.groq.com/docs/models).
**Test:** open the bubble and ask *"Show 2 BHK apartments in Bengaluru under 70 lakh"* or *"commercial office space for rent"*.
Without a key (or if Groq fails) it falls back to built-in FAQ answers and still shows matching database listings. The key is only read in
`config/settings.py` / `chatbot/groq_client.py`; it never reaches the browser. Terminal line `Groq returned HTTP 401/404/429` explains failures
(401 key, 404/400 model name, 429 rate limit).

## 8. Admin (`/django-admin/` and `/dashboard/`)

Users list shows role, phone, business and listing count, with role filters. Properties: thumbnail, segment, status, filters (status, availability,
segment, type, city, verified), search (title, code, city, locality, dealer), photo inline with previews, and bulk actions *Publish*, *Reject*, *Move
to draft*, *Mark verified* (publishing skips listings without photos). **Property reports** can be dismissed, or the reported listings unpublished.
Bookings and enquiries are listed with filters. The custom dashboard (`/dashboard/`) keeps approvals, analytics and CSV export.
Create your admin: `python manage.py createsuperuser`.

## 9. Test the complete dealer -> buyer workflow (manual, ~5 minutes)

1. `.env`: `LISTINGS_REQUIRE_APPROVAL=True`. Start the server.
2. Dealer: *For Dealers* -> register -> *Add property* -> choose Residential / Apartment, fill the form, pick a main image + extra photos -> **Submit for approval**.
3. In another browser (or a private window) open `/properties/`: the listing is **not** visible yet (pending).
4. Admin (`/dashboard/properties/?approval=pending`): **Approve**. The dealer gets a notification.
5. Buyer: register at `/accounts/register/`, open Explore Properties - the property is there with its photo; open it: all photos in the gallery.
6. Buyer: *Contact dealer* (send an enquiry) and *Request a viewing*.
7. Dealer: *Enquiries* shows the message -> reply and change status; *Viewing requests* -> confirm. The buyer sees both under *My enquiries* / *My viewing requests*.
8. Dealer: *Mark sold* -> the listing disappears from public search.
9. Log in as another dealer and open the first dealer's edit URL (`/dealers/properties/<id>/edit/`) -> HTTP 403.

**Automated tests:** `python manage.py test` (115 tests: registration/login, role permissions, ownership, create/edit/delete, image rules, approval,
search filters, booking validation, enquiries, dashboard numbers, chatbot, Groq error handling, image pipeline and the bulk-assignment command).
No results are claimed here - run it and note the real output.

## 10. Project structure (new/changed parts)

```
dealers/        For Dealers landing, dealer register/login, dealer property page, public dealer profile, URL routes for the dealer CRUD
properties/     models (+segment, locality, area unit, Draft, reports), forms, views, imaging.py (photo pipeline), setup.py (default types),
                commands: assign_property_images, setup_marketplace, check_db, seed_demo
seed_images/    your photos (p1-p6 residential, C1/c2-c6 commercial)
docs/           CHANGES_V2.md (every created/changed file), v1 report + presentation (they describe version 1 and were not updated)
```

## 11. Remaining limitations

* Not executed by the author (see "Honest status"); expect to fix small first-run errors.
* The dealer role is stored as `role="owner"` and labelled "Dealer" (kept to avoid breaking existing accounts); a rename to `dealer` would need a data migration.
* Notifications are in-app only (no e-mail/SMS). No payments, maps or document verification. "Verified" means an admin approved the listing.
* Dealer uploads are re-encoded as 3:2 JPEG (consistent cards) - originals are not kept.
* `--trim-overlays` is a heuristic for screenshot-sourced pictures (it is opt-in; your three affected photos were cleaned once and shipped in `seed_images/`).
* The EMI calculator is indicative (client-side maths). Rate limiting uses a per-process cache; use Redis in multi-process production.
* The v1 project report and PPT in `docs/` still describe version 1 (owner role, no dealer portal).
* Hero/dealer-page background photos are hot-linked from Unsplash (a colour fallback shows offline).
* CDN assets (Bootstrap, Chart.js, Google Fonts) need internet access.

## 12. Troubleshooting

| Symptom | Fix |
|---|---|
| `DB_ENGINE=postgres but the PostgreSQL driver 'psycopg' could not be loaded` | Install `requirements-postgres*.txt` (Section 2) or set `DB_ENGINE=sqlite` |
| `check_db` -> `Connection FAILED` | PostgreSQL service not running, wrong password in `.env`, or database not created |
| `no such column` / `column ... does not exist` | Run `python manage.py makemigrations` then `migrate` |
| Types list empty on the add-property form | Run `python manage.py setup_marketplace` (also runs after every `migrate`) |
| Photos not assigned | `python manage.py assign_property_images --dry-run` shows which files were matched; names must look like `p1.png` / `r2.jpg` / `c3.jpg` |
| Chatbot always answers with FAQs | Key missing/typo, server not restarted, or retired model name (see terminal log) |
| `403 Forbidden` | Your role may not open that page (by design) |
