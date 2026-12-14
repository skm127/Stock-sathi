"""Public Indian retail festival calendar shared by data generation and ML features.

No future sales data is ever leaked here; this represents known public calendar dates.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Tuple

FESTIVAL_WINDOWS: List[Tuple[str, date, date]] = [
    # Raja Parba (Odisha)
    ("Raja Parba", date(2025, 6, 12), date(2025, 6, 16)),
    ("Raja Parba", date(2026, 6, 12), date(2026, 6, 16)),
    ("Raja Parba", date(2027, 6, 12), date(2027, 6, 16)),
    # Durga Puja
    ("Durga Puja", date(2025, 9, 27), date(2025, 10, 2)),
    ("Durga Puja", date(2026, 10, 15), date(2026, 10, 20)),
    ("Durga Puja", date(2027, 10, 5), date(2027, 10, 10)),
    # Diwali
    ("Diwali", date(2025, 10, 17), date(2025, 10, 22)),
    ("Diwali", date(2026, 11, 5), date(2026, 11, 10)),
    ("Diwali", date(2027, 10, 26), date(2027, 10, 31)),
    # Makar Sankranti / Pongal
    ("Makar Sankranti", date(2026, 1, 13), date(2026, 1, 15)),
    ("Makar Sankranti", date(2027, 1, 13), date(2027, 1, 15)),
    # Holi
    ("Holi", date(2026, 3, 2), date(2026, 3, 4)),
    ("Holi", date(2027, 3, 20), date(2027, 3, 22)),
]


def get_festival_lookup() -> Dict[date, str]:
    """Return mapping of calendar date -> festival name for fast feature lookup."""
    lookup: Dict[date, str] = {}
    for name, start, end in FESTIVAL_WINDOWS:
        cur = start
        while cur <= end:
            lookup[cur] = name
            cur += timedelta(days=1)
    return lookup


FESTIVAL_BY_DATE: Dict[date, str] = get_festival_lookup()


def is_festival_date(d: date) -> bool:
    """Return True if date falls in a known retail festival window."""
    return d in FESTIVAL_BY_DATE


def festival_name_for_date(d: date) -> str | None:
    """Return festival name if date falls in a festival window, else None."""
    return FESTIVAL_BY_DATE.get(d)


# Rich retail metadata for Festive Timeline & Stock Prep (never leaks future sales).
# Dates are for planning; confirm against the Odisha notification and local panchang.
FESTIVAL_PLANNING_DISCLAIMER = (
    "Dates are for planning; confirm them against the state government notification and a local panchang. "
    "Starting category guesses are automatically replaced by your shop's own past sales wherever history exists."
)

SUPPORTED_STATES: List[str] = [
    "Odisha",
    "West Bengal",
    "Maharashtra",
    "Gujarat",
    "Tamil Nadu",
    "Karnataka",
    "Uttar Pradesh & North India",
    "All India",
]


def event_matches_state(entry: Dict[str, object], owner_state: str) -> bool:
    """Return True if a festival/season applies to the logged-in shop owner's state."""
    norm = (owner_state or "Odisha").strip()
    if norm.lower() in {"all india", "all", ""}:
        return True
    allowed = list(entry.get("states") or ["All India"])  # type: ignore[arg-type]
    return "All India" in allowed or norm in allowed


SEASONAL_AND_FESTIVAL_TIMELINE: List[Dict[str, object]] = [
    {
        "name": "Winter Wellness Peak",
        "kind": "season",
        "states": ["All India"],
        "date_label": "15 Nov – 25 Jan",
        "windows": [(date(2025, 11, 15), date(2026, 1, 25)), (date(2026, 11, 15), date(2027, 1, 25))],
        "explicit_order_by": None,
        "categories": ["Health & Wellness", "Breakfast", "Beverages", "Dairy & Staples"],
        "default_uplift_pct": 45.0,
        "prep_note": "High winter demand for Chyawanprash, Honey, Oats, Tea & Ghee.",
    },
    {
        "name": "Makar Sankranti",
        "kind": "festival",
        "states": ["Odisha", "Maharashtra", "Karnataka", "Uttar Pradesh & North India", "West Bengal"],
        "date_label": "14 Jan",
        "windows": [(date(2026, 1, 13), date(2026, 1, 15)), (date(2027, 1, 13), date(2027, 1, 15))],
        "explicit_order_by": date(2026, 12, 31),
        "categories": ["Staples", "Dairy & Staples", "Flours & Pulses", "Snacks", "Dairy", "Gifting"],
        "default_uplift_pct": 35.0,
        "prep_note": "Likely demand: Rice, jaggery, coconut, banana, milk products.",
    },
    {
        "name": "Pongal",
        "kind": "festival",
        "states": ["Tamil Nadu"],
        "date_label": "14–17 Jan",
        "windows": [(date(2027, 1, 14), date(2027, 1, 17))],
        "explicit_order_by": date(2026, 12, 31),
        "categories": ["Staples", "Dairy & Staples", "Flours & Pulses", "Gifting", "Snacks"],
        "default_uplift_pct": 65.0,
        "prep_note": "Tamil Nadu Pongal surge: raw rice, jaggery, ghee, cashews & milk.",
    },
    {
        "name": "Uttarayan Kite Festival",
        "kind": "festival",
        "states": ["Gujarat"],
        "date_label": "14–15 Jan",
        "windows": [(date(2027, 1, 14), date(2027, 1, 15))],
        "explicit_order_by": date(2026, 12, 31),
        "categories": ["Snacks", "Beverages", "Gifting", "Flours & Pulses"],
        "default_uplift_pct": 55.0,
        "prep_note": "Gujarat Uttarayan surge: chikki/jaggery, undhiyu staples, snacks & cold drinks.",
    },
    {
        "name": "Eid-ul-Fitr",
        "kind": "festival",
        "states": ["All India"],
        "date_label": "About 10 Mar",
        "windows": [(date(2027, 3, 9), date(2027, 3, 11))],
        "explicit_order_by": date(2027, 2, 24),
        "categories": ["Staples", "Noodles & Pasta", "Gifting", "Dairy & Staples", "Snacks"],
        "default_uplift_pct": 40.0,
        "prep_note": "Likely demand: Vermicelli, sugar, dates, dry fruit (confirm moon sighting).",
    },
    {
        "name": "Dola Purnima and Holi",
        "kind": "festival",
        "states": ["All India"],
        "date_label": "22 Mar",
        "windows": [(date(2026, 3, 2), date(2026, 3, 4)), (date(2027, 3, 20), date(2027, 3, 22))],
        "explicit_order_by": date(2027, 3, 8),
        "categories": ["Snacks", "Beverages", "Cooking Oil", "Flours & Pulses", "Personal Care", "Staples"],
        "default_uplift_pct": 45.0,
        "prep_note": "Likely demand: Colours, sweet ingredients, cold drinks, snacks & cooking oil.",
    },
    {
        "name": "Summer Cooling Season",
        "kind": "season",
        "states": ["All India"],
        "date_label": "15 Mar – 20 Jun",
        "windows": [(date(2026, 3, 15), date(2026, 6, 20)), (date(2027, 3, 15), date(2027, 6, 20))],
        "explicit_order_by": date(2027, 3, 1),
        "categories": ["Beverages", "Dairy"],
        "default_uplift_pct": 85.0,
        "prep_note": "Mango drinks, glucose powder & buttermilk surge 2x+ in peak summer heat.",
    },
    {
        "name": "Gudi Padwa and Ugadi",
        "kind": "festival",
        "states": ["Maharashtra", "Karnataka"],
        "date_label": "8 Apr",
        "windows": [(date(2027, 4, 7), date(2027, 4, 8))],
        "explicit_order_by": date(2027, 3, 25),
        "categories": ["Staples", "Dairy & Staples", "Flours & Pulses", "Gifting"],
        "default_uplift_pct": 45.0,
        "prep_note": "New Year festive surge: jaggery, besan, chana dal, ghee & dry fruits.",
    },
    {
        "name": "Pana Sankranti",
        "kind": "festival",
        "states": ["Odisha"],
        "date_label": "14 Apr",
        "windows": [(date(2027, 4, 13), date(2027, 4, 15))],
        "explicit_order_by": date(2027, 3, 31),
        "categories": ["Staples", "Dairy", "Flours & Pulses", "Beverages"],
        "default_uplift_pct": 35.0,
        "prep_note": "Odisha New Year demand: Jaggery, sattu, curd, sugar & cooling drinks.",
    },
    {
        "name": "Pohela Boishakh / Baisakhi / Puthandu",
        "kind": "festival",
        "states": ["West Bengal", "Tamil Nadu", "Uttar Pradesh & North India"],
        "date_label": "14–15 Apr",
        "windows": [(date(2027, 4, 14), date(2027, 4, 15))],
        "explicit_order_by": date(2027, 3, 31),
        "categories": ["Staples", "Dairy & Staples", "Snacks", "Gifting", "Beverages"],
        "default_uplift_pct": 45.0,
        "prep_note": "Regional New Year demand: rice, sweets ingredients, ghee, tea & cold beverages.",
    },
    {
        "name": "Raja",
        "kind": "festival",
        "states": ["Odisha"],
        "date_label": "14–15 Jun",
        "windows": [(date(2025, 6, 12), date(2025, 6, 16)), (date(2026, 6, 12), date(2026, 6, 16)), (date(2027, 6, 14), date(2027, 6, 15))],
        "explicit_order_by": date(2027, 5, 31),
        "categories": ["Staples", "Cooking Oil", "Flours & Pulses", "Snacks", "Dairy & Staples"],
        "default_uplift_pct": 65.0,
        "prep_note": "Odisha Raja demand: Rice flour, coconut, jaggery, ghee, oil & snacks.",
    },
    {
        "name": "Rath Yatra",
        "kind": "festival",
        "states": ["Odisha", "West Bengal", "Gujarat"],
        "date_label": "5 Jul",
        "windows": [(date(2027, 7, 4), date(2027, 7, 6))],
        "explicit_order_by": date(2027, 6, 21),
        "categories": ["Snacks", "Beverages", "Staples", "Gifting", "Healthy Snacks"],
        "default_uplift_pct": 45.0,
        "prep_note": "Likely demand: Snacks, drinks, sweets & dry prasad packs.",
    },
    {
        "name": "Raksha Bandhan",
        "kind": "festival",
        "states": ["All India"],
        "date_label": "17 Aug",
        "windows": [(date(2027, 8, 16), date(2027, 8, 18))],
        "explicit_order_by": date(2027, 8, 3),
        "categories": ["Gifting", "Snacks", "Healthy Snacks", "Staples"],
        "default_uplift_pct": 45.0,
        "prep_note": "Likely demand: Rakhi, sweets, chocolates & festive gift packs.",
    },
    {
        "name": "Ganesh Puja and Nuakhai",
        "kind": "festival",
        "states": ["Odisha"],
        "date_label": "4–5 Sep",
        "windows": [(date(2027, 9, 4), date(2027, 9, 5))],
        "explicit_order_by": date(2027, 8, 21),
        "categories": ["Staples", "Dairy & Staples", "Gifting", "Snacks", "Flours & Pulses"],
        "default_uplift_pct": 55.0,
        "prep_note": "Likely demand: Puja items, new rice, sugar, ghee & sweets.",
    },
    {
        "name": "Ganesh Chaturthi",
        "kind": "festival",
        "states": ["Maharashtra", "Karnataka", "Gujarat", "Tamil Nadu"],
        "date_label": "4 Sep",
        "windows": [(date(2027, 9, 4), date(2027, 9, 6))],
        "explicit_order_by": date(2027, 8, 21),
        "categories": ["Staples", "Dairy & Staples", "Gifting", "Flours & Pulses"],
        "default_uplift_pct": 60.0,
        "prep_note": "Modak & prasad demand: rice flour, jaggery, ghee, dry fruit & sweets.",
    },
    {
        "name": "Navratri Garba",
        "kind": "festival",
        "states": ["Gujarat", "Maharashtra", "Uttar Pradesh & North India"],
        "date_label": "1–9 Oct",
        "windows": [(date(2027, 10, 1), date(2027, 10, 9))],
        "explicit_order_by": date(2027, 9, 17),
        "categories": ["Healthy Snacks", "Staples", "Dairy & Staples", "Beverages", "Flours & Pulses"],
        "default_uplift_pct": 65.0,
        "prep_note": "Fasting & Navratri surge: makhana, dry fruit, milk, beverages & oil.",
    },
    {
        "name": "Durga Puja and Dussehra",
        "kind": "festival",
        "states": ["Odisha", "West Bengal", "Karnataka", "Maharashtra", "Uttar Pradesh & North India", "Tamil Nadu", "Gujarat"],
        "date_label": "6–9 Oct",
        "windows": [(date(2025, 9, 27), date(2025, 10, 2)), (date(2026, 10, 15), date(2026, 10, 20)), (date(2027, 10, 6), date(2027, 10, 9))],
        "explicit_order_by": date(2027, 9, 22),
        "categories": ["Staples", "Cooking Oil", "Flours & Pulses", "Snacks", "Dairy & Staples", "Gifting"],
        "default_uplift_pct": 75.0,
        "prep_note": "Likely demand: Oil, flour, sugar, ghee, puja items & festive pantry packs.",
    },
    {
        "name": "Diwali",
        "kind": "festival",
        "states": ["All India"],
        "date_label": "29 Oct",
        "windows": [(date(2025, 10, 17), date(2025, 10, 22)), (date(2026, 11, 5), date(2026, 11, 10)), (date(2027, 10, 28), date(2027, 10, 30))],
        "explicit_order_by": date(2027, 10, 15),
        "categories": ["Staples", "Cooking Oil", "Flours & Pulses", "Snacks", "Dairy & Staples", "Gifting"],
        "default_uplift_pct": 85.0,
        "prep_note": "Likely demand: Oil, ghee, lamps, sweets, dry fruit & gift boxes.",
    },
    {
        "name": "Chhath Puja",
        "kind": "festival",
        "states": ["Uttar Pradesh & North India"],
        "date_label": "5 Nov",
        "windows": [(date(2027, 11, 4), date(2027, 11, 6))],
        "explicit_order_by": date(2027, 10, 22),
        "categories": ["Staples", "Flours & Pulses", "Dairy & Staples", "Gifting"],
        "default_uplift_pct": 60.0,
        "prep_note": "High demand for wheat atta, jaggery, ghee, dry fruits & puja essentials.",
    },
    {
        "name": "Kartika Purnima",
        "kind": "festival",
        "states": ["Odisha", "West Bengal"],
        "date_label": "14 Nov",
        "windows": [(date(2027, 11, 13), date(2027, 11, 15))],
        "explicit_order_by": date(2027, 10, 31),
        "categories": ["Staples", "Flours & Pulses", "Dairy & Staples", "Spices", "Gifting"],
        "default_uplift_pct": 40.0,
        "prep_note": "Likely demand: Puja items, arwa rice, dal, spices & vegetarian staples.",
    },
]

