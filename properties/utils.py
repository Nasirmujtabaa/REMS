"""Small helpers shared by templates, the chatbot and the API."""


def indian_group(number):
    """12345678 -> '1,23,45,678' (Indian digit grouping)."""
    s = str(int(number))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def format_inr(amount, listing_type="sale"):
    """Human friendly price in INR: ₹1.25 Cr, ₹68 L, or ₹45,000/mo for rentals."""
    amount = int(amount)
    if listing_type == "rent":
        return f"₹{indian_group(amount)}/mo"
    if amount >= 10_000_000:
        value = f"{amount / 10_000_000:.2f}".rstrip("0").rstrip(".")
        return f"₹{value} Cr"
    if amount >= 100_000:
        value = f"{amount / 100_000:.2f}".rstrip("0").rstrip(".")
        return f"₹{value} L"
    return f"₹{indian_group(amount)}"
