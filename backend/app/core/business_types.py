"""Business type registry.

Purpose: a configurable business-type system instead of hardcoding one industry.
Each category provides safe defaults for a new receptionist and suggested FAQ topics.
To support a new industry, add one entry here; no other code changes are needed.

Defaults never contain invented business facts (no prices, hours or policies).
"""
from enum import Enum


class BusinessCategory(str, Enum):
    COACHING = "coaching"
    CLINIC = "clinic"
    REAL_ESTATE = "real_estate"
    HOSPITALITY = "hospitality"
    SALON = "salon"
    HOME_SERVICES = "home_services"
    GENERAL = "general"


_GENERIC_FALLBACK = (
    "I'm sorry, I don't have that information. "
    "I can connect you with our team or take your details so they can call you back."
)

BUSINESS_TYPES: dict[BusinessCategory, dict] = {
    BusinessCategory.COACHING: {
        "label": "Coaching institute",
        "appointment_label": "counselling session",
        "default_personality": "helpful",
        "suggested_faq_topics": ["Courses offered", "Batch timings", "Fees", "Admission process", "Demo classes"],
        "escalation_instructions": (
            "Transfer to staff for fee negotiation, refund requests, complaints, "
            "or if the caller asks to speak to a counsellor or teacher."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
    BusinessCategory.CLINIC: {
        "label": "Clinic or healthcare",
        "appointment_label": "appointment",
        "default_personality": "professional",
        "suggested_faq_topics": ["Doctors and specialities", "Consultation fees", "Clinic timings", "Reports and records", "Insurance"],
        "escalation_instructions": (
            "If the caller describes a medical emergency, tell them to call emergency "
            "services (112 in India) right away and transfer to staff. Never give medical "
            "advice or diagnoses. Transfer for test results, prescriptions and complaints."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
    BusinessCategory.REAL_ESTATE: {
        "label": "Real estate agency",
        "appointment_label": "site visit",
        "default_personality": "friendly",
        "suggested_faq_topics": ["Available properties", "Locations", "Price ranges", "Site visits", "Documentation"],
        "escalation_instructions": (
            "Transfer to an agent for price negotiation, legal or loan questions, "
            "or when the caller is ready to make an offer."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
    BusinessCategory.HOSPITALITY: {
        "label": "Hotel or restaurant",
        "appointment_label": "reservation",
        "default_personality": "friendly",
        "suggested_faq_topics": ["Room types or menu", "Check-in and check-out", "Location and parking", "Cancellation policy", "Events"],
        "escalation_instructions": (
            "Transfer to staff for complaints, large group bookings, "
            "special dietary or accessibility requests, and payment issues."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
    BusinessCategory.SALON: {
        "label": "Salon or beauty",
        "appointment_label": "appointment",
        "default_personality": "friendly",
        "suggested_faq_topics": ["Services and prices", "Stylists", "Timings", "Bridal packages", "Cancellation policy"],
        "escalation_instructions": (
            "Transfer to staff for bridal or package customisation, complaints, "
            "and requests for a specific stylist that cannot be booked."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
    BusinessCategory.HOME_SERVICES: {
        "label": "Repair or home services",
        "appointment_label": "service visit",
        "default_personality": "helpful",
        "suggested_faq_topics": ["Services offered", "Service areas", "Visit charges", "Warranty", "Emergency service"],
        "escalation_instructions": (
            "Transfer to staff for urgent or dangerous situations (gas leak, fire, electrical "
            "hazard: advise the caller to ensure their safety first), quotes for large jobs, and complaints."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
    BusinessCategory.GENERAL: {
        "label": "General business",
        "appointment_label": "appointment",
        "default_personality": "professional",
        "suggested_faq_topics": ["Products or services", "Timings", "Location", "Pricing", "Contact details"],
        "escalation_instructions": (
            "Transfer to staff for complaints, payment problems, or anything the receptionist cannot answer."
        ),
        "fallback_response": _GENERIC_FALLBACK,
    },
}


def get_type_info(category: str | BusinessCategory | None) -> dict:
    """Return the registry entry for a category (falls back to GENERAL)."""
    try:
        return BUSINESS_TYPES[BusinessCategory(category)]
    except ValueError:
        return BUSINESS_TYPES[BusinessCategory.GENERAL]
