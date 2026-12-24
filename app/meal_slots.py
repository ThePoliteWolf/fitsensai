"""Which meal of the day something was: breakfast, lunch, dinner or a snack. No database, no HTTP."""

# key -> label. The key is what's stored on the meal; the order is the order of the day.
SLOTS = {"breakfast": "Breakfast", "lunch": "Lunch", "dinner": "Dinner", "snack": "Snack"}


def suggest_slot(hour: int) -> str:
    """A sensible default for the hour of the day (0-23), so most of the time nobody has to pick.

    Late night counts as a snack: a 1 am bowl of cereal isn't dinner.
    """
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 19 <= hour < 23:
        return "dinner"
    return "snack"  # the afternoon gap (4 to 7 pm) and late night


def parse_slot(value: str) -> str | None:
    """What the form sent: '' means 'no label' (meals saved before labels existed), anything else must be a real slot."""
    if not value:
        return None
    if value not in SLOTS:
        raise ValueError("Pick breakfast, lunch, dinner or snack.")
    return value
