"""Loads realistic demo data: users for every role, categories, amenities, 16 properties with photos,
bookings, inquiries, favourites and notifications.

Usage:  python manage.py seed_demo            (adds data once)
        python manage.py seed_demo --reset    (wipes demo data first)

Photos: if the folder SEED_IMAGES_DIR (default: seed_images/) contains r1/p1.. (residential) and c1.. (commercial)
photos, they are assigned round-robin by category (residential photos only to residential properties, commercial only to
commercial ones). Otherwise stable Unsplash URLs are used as a fallback (IMG below)."""
import datetime
import random

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking
from core.models import ActivityLog
from inquiries.models import Inquiry
from notifications.models import Notification
from properties.imaging import assign_images, discover_images
from properties.models import Amenity, Favorite, Property, PropertyCategory, PropertyImage, RecentlyViewed
from properties.setup import ensure_categories

IMG = "https://images.unsplash.com/{}?auto=format&fit=crop&w=1200&q=80"

CATEGORIES = [
    ("Apartments", "bi-building", "Flats and studios in managed communities"),
    ("Villas", "bi-house-heart", "Standalone villas with private gardens"),
    ("Independent Houses", "bi-house-door", "Duplexes and independent homes"),
    ("Commercial Spaces", "bi-shop", "Offices, showrooms and retail"),
    ("Plots", "bi-signpost-split", "Residential land and plots"),
    ("Luxury Properties", "bi-gem", "Penthouses and premium estates"),
]
AMENITIES = [
    ("Swimming Pool", "bi-water"), ("Gym", "bi-activity"), ("Clubhouse", "bi-cup-hot"), ("24x7 Security", "bi-shield-check"),
    ("Power Backup", "bi-lightning-charge"), ("Lift", "bi-arrow-down-up"), ("Garden", "bi-flower1"), ("Children's Play Area", "bi-emoji-smile"),
    ("CCTV", "bi-camera-video"), ("Covered Parking", "bi-car-front"), ("Fibre Internet", "bi-wifi"), ("Vastu Compliant", "bi-compass"),
    ("Terrace Access", "bi-sun"), ("Rainwater Harvesting", "bi-droplet-half"),
]

# (title, category, listing, price, locality, city, state, pin, bed, bath, balc, sqft, furnishing, parking, amenities, owner_idx, verified, featured, approval, description, image_ids)
PROPERTIES = [
    ("Contemporary 4 BHK Villa with Private Pool", "Villas", "sale", 38500000, "Whitefield", "Bengaluru", "Karnataka", "560066", 4, 5, 3, 3800, "semi", True,
     ["Swimming Pool", "Garden", "24x7 Security", "Power Backup", "CCTV", "Covered Parking"], 0, True, True, "approved",
     "A statement villa with clean architectural lines, double-height living room and a private pool set in a landscaped plot. Located minutes from tech parks and international schools.\n\nThe ground floor opens to a lawn through full-height glazing, while the master suite upstairs has a private terrace.",
     ["photo-1613490493576-7fde63acd811", "photo-1512917774080-9991f1c4c750", "photo-1600607687939-ce8a6c25118c", "photo-1600566753190-17f0baa2a6c3"]),
    ("Luxury 3 BHK Apartment in Indiranagar", "Apartments", "sale", 14500000, "Indiranagar", "Bengaluru", "Karnataka", "560038", 3, 3, 2, 1650, "furnished", True,
     ["Lift", "Gym", "Clubhouse", "24x7 Security", "Power Backup", "Fibre Internet"], 0, True, True, "approved",
     "Fully furnished apartment on a high floor with warm wooden finishes, modular kitchen and two balconies overlooking tree-lined streets. Walking distance to cafes, metro and parks.",
     ["photo-1545324418-cc1a3fa10c00", "photo-1560448204-e02f11c3d0e2", "photo-1484154218962-a197022b5858", "photo-1505691938895-1758d7feb511"]),
    ("Bright 2 BHK Apartment near Hebbal Lake", "Apartments", "sale", 6800000, "Hebbal", "Bengaluru", "Karnataka", "560024", 2, 2, 1, 1150, "semi", True,
     ["Lift", "Children's Play Area", "24x7 Security", "Power Backup", "Rainwater Harvesting"], 1, True, False, "approved",
     "A well-planned east-facing 2 BHK in a gated community, ideal for first-time buyers. Good natural light, ample storage and quick access to the airport road.",
     ["photo-1522708323590-d24dbb6b0267", "photo-1502672260266-1c1ef2d93688", "photo-1556911220-bff31c812dba", "photo-1493809842364-78817add7ffb"]),
    ("Furnished 2 BHK for Rent in Koramangala", "Apartments", "rent", 42000, "Koramangala", "Bengaluru", "Karnataka", "560034", 2, 2, 1, 1100, "furnished", True,
     ["Lift", "Fibre Internet", "Power Backup", "24x7 Security", "CCTV"], 1, True, False, "approved",
     "Move-in-ready apartment with AC in bedrooms, wardrobes, sofa set and a fully equipped kitchen. Popular with working professionals; startups and restaurants are a short walk away.",
     ["photo-1560185007-cde436f6a4d0", "photo-1554995207-c18c203602cb", "photo-1522771739844-6a9f6d5f14af", "photo-1600210492486-724fe5c67fb0"]),
    ("Minimalist Studio Apartment in HSR Layout", "Apartments", "rent", 22000, "HSR Layout", "Bengaluru", "Karnataka", "560102", 1, 1, 1, 520, "furnished", False,
     ["Lift", "Fibre Internet", "24x7 Security", "CCTV"], 2, False, False, "approved",
     "A compact, thoughtfully designed studio with a loft bed, pantry kitchen and a work nook. Perfect for a single professional who values simplicity.",
     ["photo-1502672260266-1c1ef2d93688", "photo-1493809842364-78817add7ffb", "photo-1505691938895-1758d7feb511", "photo-1560448204-e02f11c3d0e2"]),
    ("Garden Villa for Rent in Vijayanagar, Mysuru", "Villas", "rent", 55000, "Vijayanagar", "Mysuru", "Karnataka", "570017", 3, 3, 2, 2400, "semi", True,
     ["Garden", "Covered Parking", "Power Backup", "Rainwater Harvesting", "Vastu Compliant"], 1, True, True, "approved",
     "A spacious 3 BHK villa in one of Mysuru's calmest neighbourhoods, with a front lawn, back courtyard and a covered car porch. Close to schools and the ring road.",
     ["photo-1580587771525-78b9dba3b914", "photo-1600596542815-ffad4c1539a9", "photo-1600573472550-8090b5e0745e", "photo-1484154218962-a197022b5858"]),
    ("Traditional-Modern Independent House in Kuvempunagar", "Independent Houses", "sale", 11200000, "Kuvempunagar", "Mysuru", "Karnataka", "570023", 3, 3, 2, 2200, "unfurnished", True,
     ["Garden", "Vastu Compliant", "Rainwater Harvesting", "Terrace Access", "Covered Parking"], 1, True, False, "approved",
     "A Vastu-compliant home blending traditional courtyard planning with modern interiors. Teak-finish doors, red-oxide flooring accents and a terrace garden.",
     ["photo-1568605114967-8130f3a36994", "photo-1570129477492-45c003edd2be", "photo-1583608205776-bfd35f0d9f83", "photo-1600585154340-be6161a56a0c"]),
    ("Modern Duplex House in Baner", "Independent Houses", "sale", 19500000, "Baner", "Pune", "Maharashtra", "411045", 4, 4, 3, 2600, "semi", True,
     ["Terrace Access", "Covered Parking", "CCTV", "Power Backup", "Garden", "24x7 Security"], 2, True, True, "approved",
     "A 4 BHK duplex with a double-height foyer, open-plan kitchen and a private terrace. Located in a quiet lane close to Baner-Balewadi high street.",
     ["photo-1600585154340-be6161a56a0c", "photo-1523217582562-09d0def993a6", "photo-1600566753190-17f0baa2a6c3", "photo-1600607687939-ce8a6c25118c"]),
    ("Sky Penthouse with Terrace, Bandra West", "Luxury Properties", "sale", 85000000, "Bandra West", "Mumbai", "Maharashtra", "400050", 3, 4, 3, 3200, "furnished", True,
     ["Swimming Pool", "Gym", "Clubhouse", "Lift", "24x7 Security", "Terrace Access", "Power Backup"], 0, True, True, "approved",
     "A premium penthouse with a wraparound terrace and sea-breeze views. Italian marble, a chef's kitchen, home automation and two dedicated car parks.",
     ["photo-1613977257363-707ba9348227", "photo-1605276374104-dee2a0ed3ce6", "photo-1600210492486-724fe5c67fb0", "photo-1560185893-a55cbc8c57e8"]),
    ("Grade-A Office Space in HITEC City", "Office Space", "rent", 185000, "HITEC City", "Hyderabad", "Telangana", "500081", 0, 3, 0, 2400, "semi", True,
     ["Lift", "Power Backup", "24x7 Security", "CCTV", "Fibre Internet", "Covered Parking"], 2, True, False, "approved",
     "Plug-and-play office floor with workstations for 30, two cabins, a conference room and a pantry. Walking distance to major IT campuses and the metro.",
     ["photo-1486406146926-c627a92ad1ab", "photo-1497366216548-37526070297c", "photo-1497366811353-6870744d04b2", "photo-1497215728101-856f4ea42174"]),
    ("Prime Retail Showroom on Banjara Hills Main Road", "Shops & Showrooms", "sale", 42000000, "Banjara Hills", "Hyderabad", "Telangana", "500034", 0, 2, 0, 1800, "unfurnished", True,
     ["Power Backup", "CCTV", "Covered Parking", "24x7 Security"], 2, True, False, "approved",
     "A double-frontage ground-floor showroom with 22 ft glass facade on a high-footfall road. Suitable for fashion, jewellery or a flagship store.",
     ["photo-1441986300917-64674bd600d8", "photo-1486406146926-c627a92ad1ab", "photo-1504384308090-c894fdcc538d", "photo-1556761175-5973dc0f32e7"]),
    ("Residential Plot on Solapur Road, Vijayapura", "Plots", "sale", 3800000, "Solapur Road", "Vijayapura", "Karnataka", "586101", 0, 0, 0, 2400, "unfurnished", False,
     ["Rainwater Harvesting", "24x7 Security"], 1, True, False, "approved",
     "A 30x80 east-facing plot in an approved layout with tarred roads, drainage and electricity connection. Ideal for building a dream home.",
     ["photo-1500382017468-9049fed747ef", "photo-1500530855697-b586d89ba3ee", "photo-1464822759023-fed622ff2c3b", "photo-1506905925346-21bda4d32df4"]),
    ("Spacious 3 BHK Apartment in Vijayapura", "Apartments", "sale", 5200000, "Athani Road", "Vijayapura", "Karnataka", "586103", 3, 2, 2, 1450, "unfurnished", True,
     ["Lift", "Power Backup", "Covered Parking", "Children's Play Area"], 1, True, True, "approved",
     "A modern 3 BHK in a new residential complex with generous balconies, modular kitchen provision and dedicated parking. Close to schools, hospitals and the bus stand.",
     ["photo-1460317442991-0ec209397118", "photo-1560185007-cde436f6a4d0", "photo-1505691938895-1758d7feb511", "photo-1484154218962-a197022b5858"]),
    ("3 BHK in a Landscaped Community, Gachibowli", "Apartments", "rent", 48000, "Gachibowli", "Hyderabad", "Telangana", "500032", 3, 3, 2, 1700, "semi", True,
     ["Swimming Pool", "Gym", "Clubhouse", "Garden", "Children's Play Area", "24x7 Security"], 0, True, False, "approved",
     "Rent a home in a green, gated community with jogging tracks, a clubhouse and a pool. Semi-furnished with wardrobes, modular kitchen and chimneys.",
     ["photo-1545324418-cc1a3fa10c00", "photo-1522708323590-d24dbb6b0267", "photo-1493809842364-78817add7ffb", "photo-1560448204-e02f11c3d0e2"]),
    ("Warehouse with Loading Docks near Chakan MIDC", "Warehouses", "rent", 95000, "Chakan MIDC", "Pune", "Maharashtra", "410501", 0, 2, 0, 12000, "unfurnished", True,
     ["Power Backup", "CCTV", "24x7 Security", "Covered Parking"], 2, True, False, "approved",
     "A 12,000 sq ft warehouse with 24 ft clear height, two loading docks and truck parking, minutes from the Pune-Nashik highway. Suitable for logistics and light manufacturing.",
     ["photo-1586528116311-ad8dd3c8310d", "photo-1553413077-190dd305871c", "photo-1504384308090-c894fdcc538d", "photo-1486406146926-c627a92ad1ab"]),
    ("Corner Shop on Gandhi Chowk, Vijayapura", "Shops & Showrooms", "sale", 7800000, "Gandhi Chowk", "Vijayapura", "Karnataka", "586101", 0, 1, 0, 620, "unfurnished", False,
     ["CCTV", "Power Backup"], 1, True, False, "approved",
     "A corner ground-floor shop with a wide frontage in the busiest market area of Vijayapura. Ideal for retail, pharmacy or a showroom.",
     ["photo-1441986300917-64674bd600d8", "photo-1504384308090-c894fdcc538d", "photo-1556761175-5973dc0f32e7", "photo-1486406146926-c627a92ad1ab"]),
    ("Ultra-Luxury 5 BHK Villa in Koregaon Park", "Luxury Properties", "sale", 56000000, "Koregaon Park", "Pune", "Maharashtra", "411001", 5, 6, 4, 4800, "furnished", True,
     ["Swimming Pool", "Gym", "Garden", "Terrace Access", "CCTV", "24x7 Security", "Power Backup"], 2, False, False, "pending",
     "A private estate with a home theatre, wine cellar, landscaped gardens and staff quarters. Submitted by the owner and awaiting admin approval.",
     ["photo-1512918728675-ed5a9ecdebfd", "photo-1613977257363-707ba9348227", "photo-1600596542815-ffad4c1539a9", "photo-1600566753190-17f0baa2a6c3"]),
    ("1 BHK Apartment for Rent in Hinjewadi", "Apartments", "rent", 18500, "Hinjewadi Phase 1", "Pune", "Maharashtra", "411057", 1, 1, 1, 640, "semi", True,
     ["Lift", "Power Backup", "24x7 Security"], 2, False, False, "pending",
     "Affordable 1 BHK close to the IT park, with a balcony and covered parking. Submitted by the owner and awaiting admin approval.",
     ["photo-1522771739844-6a9f6d5f14af", "photo-1554995207-c18c203602cb", "photo-1502672260266-1c1ef2d93688", "photo-1556911220-bff31c812dba"]),
    ("3 BHK Garden Villa in Sadashivnagar (draft)", "Villas", "sale", 21000000, "Sadashivnagar", "Bengaluru", "Karnataka", "560080", 3, 3, 2, 2800, "semi", True,
     ["Garden", "Covered Parking", "24x7 Security"], 0, False, False, "draft",
     "Draft listing still being prepared by the dealer. It is hidden from buyers until it is submitted and approved.",
     []),
]

OWNERS = [("owner1", "Aarav", "Mehta", "Mehta Realty Group", "Bengaluru"), ("owner2", "Kavya", "Rao", "Rao & Associates", "Mysuru"), ("owner3", "Rohan", "Deshmukh", "Deshmukh Estates", "Pune")]
CUSTOMERS = [("customer1", "Ananya", "Iyer", "Bengaluru"), ("customer2", "Vikram", "Patil", "Vijayapura"), ("customer3", "Sneha", "Reddy", "Hyderabad")]


class Command(BaseCommand):
    help = "Load realistic demo data (users, properties, bookings, inquiries...)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first")

    @transaction.atomic
    def handle(self, *args, **opts):
        random.seed(7)
        if opts["reset"]:
            Property.objects.all().delete()
            Notification.objects.all().delete()
            ActivityLog.objects.all().delete()
            User.objects.filter(username__in=["admin"] + [o[0] for o in OWNERS] + [c[0] for c in CUSTOMERS]).delete()
            self.stdout.write("Existing demo data removed.")
        elif Property.objects.exists():
            self.stdout.write(self.style.WARNING("Properties already exist. Use --reset to reload the demo data."))
            return

        now = timezone.now()
        admin, _ = User.objects.get_or_create(username="admin", defaults={"email": "admin@estateflow.example", "first_name": "Site", "last_name": "Admin", "is_staff": True, "is_superuser": True})
        admin.set_password("Admin@12345"); admin.role = "admin"; admin.is_staff = admin.is_superuser = True; admin.save()

        owners, customers = [], []
        for username, first, last, company, city in OWNERS:
            u, _ = User.objects.get_or_create(username=username, defaults={"email": f"{username}@estateflow.example", "first_name": first, "last_name": last, "role": "owner"})
            u.set_password("Owner@12345"); u.role = "owner"; u.save()
            u.profile.phone = "+9198" + str(random.randint(10000000, 99999999)); u.profile.city = city; u.profile.company_name = company
            u.profile.bio = f"{company} - sample demo owner profile."; u.profile.save()
            owners.append(u)
        for username, first, last, city in CUSTOMERS:
            u, _ = User.objects.get_or_create(username=username, defaults={"email": f"{username}@estateflow.example", "first_name": first, "last_name": last, "role": "customer"})
            u.set_password("Customer@12345"); u.role = "customer"; u.save()
            u.profile.phone = "+9197" + str(random.randint(10000000, 99999999)); u.profile.city = city; u.profile.save()
            customers.append(u)
        for i, u in enumerate([admin] + owners + customers):  # spread registration dates for the analytics chart
            User.objects.filter(pk=u.pk).update(date_joined=now - datetime.timedelta(days=random.randint(5, 150) + i))

        ensure_categories()
        cats = {c.name: c for c in PropertyCategory.objects.all()}
        amen = {n: Amenity.objects.get_or_create(name=n, defaults={"icon": icon})[0] for n, icon in AMENITIES}

        local = discover_images(settings.SEED_IMAGES_DIR)
        use_local = bool(local["residential"] or local["commercial"])
        props = []
        for (title, cat, listing, price, loc, city, state, pin, bed, bath, bal, sqft, furn, parking, ams, oi, ver, feat, appr, desc, imgs) in PROPERTIES:
            p = Property.objects.create(
                title=title, description=desc, category=cats[cat], listing_type=listing, price=price, location=loc, locality=loc, city=city, state=state,
                postal_code=pin, bedrooms=bed, bathrooms=bath, balconies=bal, area_sqft=sqft, area_value=sqft, area_unit="sqft", furnishing=furn, has_parking=parking,
                owner=owners[oi], is_verified=ver, is_featured=feat, approval_status=appr, views_count=random.randint(40, 900) if appr == "approved" else 0,
            )
            p.amenities.set([amen[a] for a in ams])
            for n, img_id in enumerate(imgs if not use_local else []):
                PropertyImage.objects.create(property=p, image_url=IMG.format(img_id), is_cover=(n == 0), order=n, caption=f"{title} - photo {n + 1}")
            Property.objects.filter(pk=p.pk).update(created_at=now - datetime.timedelta(days=random.randint(2, 160)))
            props.append(p)
        if use_local:
            report = assign_images(Property.objects.select_related("category").prefetch_related("images").order_by("pk"),
                                   {"residential": local["residential"], "commercial": local["commercial"]})
            self.stdout.write(f"Assigned local photos to {len(report['assigned'])} properties "
                              f"({len(local['residential'])} residential + {len(local['commercial'])} commercial photos, round-robin).")
        else:
            self.stdout.write(self.style.WARNING("No local photos found in SEED_IMAGES_DIR - using Unsplash URLs as a fallback."))
        approved = [p for p in props if p.approval_status == "approved"]
        # mark one as sold to demonstrate availability badges
        sold = approved[6]; sold.availability = "sold"; sold.save(update_fields=["availability"])

        today = timezone.localdate()
        c1, c2, c3 = customers
        bk = [
            (c1, approved[0], 5, "11:00", "pending", "We are a family of four and would love to see the pool area."),
            (c1, approved[1], 9, "15:00", "confirmed", "Evening visit if possible."),
            (c1, approved[3], -12, "10:00", "completed", "Thanks for the tour!"),
            (c2, approved[12], 3, "14:00", "confirmed", "Visiting from Vijayapura city centre."),
            (c2, approved[10], -20, "16:00", "cancelled", ""),
            (c3, approved[8], 7, "10:00", "pending", "Could we also see the terrace and the two car parks?"),
            (c3, approved[5], 14, "12:00", "pending", ""),
        ]
        for cust, prop, delta, slot, status, msg in bk:
            b = Booking.objects.create(property=prop, customer=cust, date=today + datetime.timedelta(days=delta), time_slot=slot, status=status, message=msg)
            Booking.objects.filter(pk=b.pk).update(created_at=now - datetime.timedelta(days=random.randint(1, 100)))

        inq = [
            (c1, approved[0], "buy", "Is the price negotiable? Also, what is the monthly maintenance?", "contacted", "Hello! The price has a little room for discussion. Maintenance is nominal as it is a standalone villa."),
            (c1, approved[2], "buy", "Please share the carpet area and the floor on which this flat is located.", "new", ""),
            (c2, approved[12], "buy", "Is the title clear and are bank loans available for this apartment?", "in_progress", "Yes, the title is clear and two banks have pre-approved the project."),
            (c3, approved[5], "rent", "Is the villa available from next month? Are pets allowed?", "resolved", "Available from the 1st. Small pets are welcome."),
            (c3, approved[8], "buy", "Can I get a virtual walkthrough before visiting?", "new", ""),
        ]
        for cust, prop, kind, msg, status, resp in inq:
            i = Inquiry.objects.create(property=prop, customer=cust, kind=kind, message=msg, status=status, response=resp, responded_at=now if resp else None)
            Inquiry.objects.filter(pk=i.pk).update(created_at=now - datetime.timedelta(days=random.randint(1, 90)))

        for cust, idxs in ((c1, [0, 1, 7]), (c2, [12, 7]), (c3, [5, 8, 9])):
            for ix in idxs:
                Favorite.objects.get_or_create(user=cust, property=approved[ix])
        for cust, idxs in ((c1, [2, 3, 4]), (c2, [10, 6]), (c3, [9, 12])):
            for ix in idxs:
                RecentlyViewed.objects.get_or_create(user=cust, property=approved[ix])

        pend = [p for p in props if p.approval_status == "pending"]
        drafts = [p for p in props if p.approval_status == "draft"]
        Notification.objects.create(user=admin, kind="property", title="New listing awaiting approval", message=f"{pend[0].title} was submitted for review.", link="/dashboard/properties/?approval=pending")
        Notification.objects.create(user=admin, kind="property", title="New listing awaiting approval", message=f"{pend[1].title} was submitted for review.", link="/dashboard/properties/?approval=pending")
        Notification.objects.create(user=owners[0], kind="booking", title="New visit request", message="Ananya Iyer requested a visit.", link="/bookings/manage/")
        Notification.objects.create(user=owners[0], kind="inquiry", title="New inquiry", message="Ananya Iyer asked about a property.", link="/inquiries/manage/")
        Notification.objects.create(user=c1, kind="booking", title="Visit confirmed", message="Your visit is now confirmed.", link="/bookings/mine/")
        Notification.objects.create(user=c1, kind="inquiry", title="Update on your inquiry", message="The owner replied to your inquiry.", link="/inquiries/mine/")
        for action, detail, who in (("login", "admin logged in", admin), ("property_approved", "Seed: listings approved", admin), ("register", "New customer account: customer1", c1)):
            ActivityLog.objects.create(user=who, action=action, detail=detail, ip_address="127.0.0.1")

        self.stdout.write(self.style.SUCCESS(f"Seeded {len(props)} properties ({len(approved)} published, {len(pend)} pending approval, {len(drafts)} draft), {len(owners)} owners, {len(customers)} customers."))
        self.stdout.write("Demo logins:\n  admin / Admin@12345\n  owner1, owner2, owner3 / Owner@12345\n  customer1, customer2, customer3 / Customer@12345")
