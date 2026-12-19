"""Fixed choices used by the business profile. Change cities here only."""

SUPPORTED_PROVINCE = "Punjab"

# Cities offered in the dropdown. Being listed here does NOT mean verified
# coverage exists. That is decided in core/coverage.py.
SUPPORTED_CITIES = ["Lahore", "Faisalabad", "Rawalpindi", "Multan"]

OTHER_CITY = "__other__"  # internal value for "Another city in Punjab"

BUSINESS_CATEGORIES = {
    "restaurant": "Restaurant",
    "cafe": "Cafe",
    "bakery": "Bakery",
    "food_outlet": "Food Outlet",
    "catering": "Catering",
    "food_manufacturing": "Food Manufacturing/Processing",
}

BUSINESS_STRUCTURES = {
    "sole_proprietorship": "Sole Proprietorship",
    "partnership": "Partnership",
    "private_limited": "Private Limited Company",
    "other": "Other",
}

OPERATING_STATUSES = {
    "planning": "Planning to Start",
    "operating": "Currently Operating",
}

SERVICE_MODES = {
    "dine_in": "Dine-in",
    "takeaway": "Takeaway",
    "delivery": "Home delivery",
    "wholesale": "Supplying other businesses",
}