"""Predefined answers used when Groq is not configured or unavailable."""

FAQS = [
    (("schedule", "visit", "book a visit", "site visit", "booking"),
     "To schedule a visit: open a property, click 'Schedule a visit', choose a date and an available time slot, add an optional message and submit. "
     "The owner will confirm or reject it and you'll get a notification. You need a customer account to book."),
    (("difference between buying and renting", "buy or rent", "buying vs renting", "rent vs buy"),
     "Buying means paying the full price (often with a home loan) and owning the asset - good for long-term plans and wealth building, but it needs a large upfront cost. "
     "Renting has a low upfront cost and more flexibility, but you build no ownership. Use the 'Buy / Rent' filter to explore both on EstateFlow."),
    (("built-up", "carpet area", "super built"),
     "Carpet area is the usable floor area inside the walls (where you can lay a carpet). Built-up area = carpet area + wall thickness + balconies/utility areas. "
     "Super built-up area adds a share of common areas such as lobbies and lifts. EstateFlow lists the built-up area."),
    (("register", "sign up", "create account", "create an account"),
     "Click 'Register' in the top bar, pick 'Customer' (to buy/rent) or 'Owner / Agent' (to list properties), fill in your details and choose a strong password."),
    (("inquiry", "inquire", "contact owner", "contact the owner"),
     "Open a property and click 'Contact owner' to send an inquiry. Track its status (New, Contacted, In Progress, Resolved) under 'My inquiries' in your dashboard."),
    (("list my property", "add property", "post property", "owner", "agent", "sell my"),
     "Register as an 'Owner / Agent', then use 'Add property' in your dashboard. Upload photos and details; an administrator reviews the listing before it goes live."),
    (("favorite", "favourite", "wishlist", "save property", "saved"),
     "Click the heart icon on any property card to save it. View saved properties and compare up to three of them from 'Favorites'."),
    (("what is estateflow", "about", "how does", "how it works", "platform"),
     "EstateFlow is a real estate platform: browse verified listings, filter by budget and location, save favourites, schedule visits and message owners - all in one place."),
    (("hello", "hi", "hey", "help"),
     "Hi! I'm the EstateFlow AI Assistant. Ask me to find properties by budget or city, or ask how booking visits, inquiries and registration work."),
]

DEFAULT = ("I can help with finding properties (try 'Show 2 BHK apartments in Bengaluru under ₹70 lakh'), "
           "booking visits, inquiries, buying vs renting, and how EstateFlow works.")


def faq_answer(text):
    t = text.lower()
    for keywords, answer in FAQS:
        if any(k in t for k in keywords):
            return answer
    return DEFAULT
