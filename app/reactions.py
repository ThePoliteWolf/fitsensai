"""Meal reactions: praise for protein-rich meals, a desi-style roast for calorie bombs.

Fun only: nothing here changes any number in the app. The roasts scold choices and discipline, the way a
desi mom or gym coach would. They never comment on weight or bodies, and never suggest skipping meals
(tests enforce that).
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app import services
from app.models import Goal, Meal, Preference

KCAL_PER_G_PROTEIN = 4
TOO_SMALL_KCAL = 150  # chai, a fruit: not worth judging
HERO_SHARE, HERO_MIN_PROTEIN = 0.30, 20
SOLID_SHARE, SOLID_MIN_PROTEIN = 0.20, 15
ROAST_MIN_KCAL, ROAST_MAX_SHARE = 500, 0.12


@dataclass(frozen=True)
class Pool:
    title: str
    icon: str  # a name from the icon macro in _ui.html
    mood: str  # "praise" or "roast": decides the banner colour, and roasts can be switched off
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Reaction:
    title: str
    icon: str
    mood: str
    text: str


# Placeholders: {protein} and {calories} for this meal, {total_protein} for the day, {over} kcal over budget.
POOLS = {
    "hero": Pool("Protein hero!", "sparkle", "praise", (
        "{protein} g protein in {calories} kcal! Muscles ne abhi thank-you card bheja hai.",
        "Wah bhai wah! {protein} g protein. Aaj toh gym trainer bhi proud hoga.",
        "Protein game strong! {protein} g in sirf {calories} kcal. Keep it up, champion.",
        "Ekdum mast plate. {protein} g protein, calories control mein. Yehi chahiye tha!",
        "Shabaash! {protein} g protein dekh ke dumbbells bhi khush ho gaye.",
        "Full marks! {protein} g protein, {calories} kcal. Mummy ko bhi bata do.",
        "Ye hui na baat! {protein} g protein, zero drama.",
        "Future you ne abhi chhota sa dance kiya. {protein} g protein in {calories} kcal!",
        "Discipline level: topper. {protein} g protein, {calories} kcal.",
        "Kya baat hai! Aise hi chalta raha toh results pakke. {protein} g protein!",
    )),
    "solid": Pool("Solid choice", "check", "praise", (
        "Decent! {protein} g protein. Thoda aur hota toh hero ban jaata.",
        "Achha balance hai, boss. {protein} g protein, koi complaint nahi.",
        "Sahi ja rahe ho. {protein} g protein in {calories} kcal.",
        "Not bad at all! {protein} g protein. Next time ek katori dahi add kar do?",
        "Theek-thaak se upar. {protein} g protein, nice.",
        "Good going! {protein} g protein. Thoda paneer ya ek anda aur, aur full marks.",
    )),
    "roast": Pool("Oye!", "alert", "roast", (
        "{calories} kcal aur sirf {protein} g protein? Muscles ne missing-person complaint likhwa di hai.",
        "Itni calories, itna kam protein. Mummy dekhti toh chappal nikal leti.",
        "{protein} g protein in {calories} kcal? Ye meal tha ya cheat-day ka trailer?",
        "Bhai, protein kahan hai? Plate mein dhoondha, mila hi nahi.",
        "Samosa-level protein detected. Kahin ek paneer ro raha hai.",
        "{calories} kcal, {protein} g protein. Discipline chhutti pe gaya hai kya?",
        "Plan tha healthy khaane ka. Plate ne plan badal diya, aur tumne hone diya.",
        "Calories full, protein gul. Agla meal dal, paneer ya eggs wala, samjhe?",
        "Gym trainer ne ye plate dekh li toh 50 extra squats pakke.",
        "Aise khaoge toh goals sirf Instagram pe milenge. Next meal mein protein, promise?",
        "{protein} g protein? Isse zyada toh chutney mein hota hai. Next meal sambhal lena.",
    )),
    "over_budget": Pool("Ring laal ho gayi!", "alert", "roast", (
        "Budget cross, {over} kcal upar. Kal ka khana aaj hi kha liya kya?",
        "Overdraft alert! Calorie account {over} kcal minus mein. Baaki din halka rakhna, boss.",
        "{over} kcal over. Ab ek lambi walk toh banti hai, bhai.",
        "Calorie budget khatam, {over} kcal upar. Discipline ko phone karo, bolo wapas aaye.",
    )),
    "protein_goal": Pool("Protein target done!", "target", "praise", (
        "Aaj ka protein target complete: {total_protein} g. Champion move!",
        "{total_protein} g protein for the day. Muscles party kar rahe hain.",
        "Target achieved, {total_protein} g protein! Ab bas calories mein rehna, boss.",
    )),
}


def protein_share(calories: float, protein_g: float) -> float:
    """How much of a meal's calories come from protein (0 to 1)."""
    return protein_g * KCAL_PER_G_PROTEIN / calories if calories > 0 else 0.0


def meal_tier(calories: float, protein_g: float) -> str | None:
    """'hero', 'solid', 'roast', or None for ordinary meals and snacks too small to judge."""
    if calories < TOO_SMALL_KCAL:
        return None
    share = protein_share(calories, protein_g)
    if share >= HERO_SHARE and protein_g >= HERO_MIN_PROTEIN:
        return "hero"
    if share >= SOLID_SHARE and protein_g >= SOLID_MIN_PROTEIN:
        return "solid"
    if calories >= ROAST_MIN_KCAL and share < ROAST_MAX_SHARE:
        return "roast"
    return None


def react(
    meal: services.Totals, before: services.Totals, goal: Goal | None, seed: int, roast: bool,
    calorie_target: float | None = None,
) -> Reaction | None:
    """The reaction to one meal, given what was eaten earlier that day. Same meal, same line (seeded).

    `calorie_target` is today's calorie target when it differs from the goal's (carry-over); the ring uses it, so we do too.
    """
    tier = meal_tier(meal.calories, meal.protein_g)
    after_kcal, after_protein = before.calories + meal.calories, before.protein_g + meal.protein_g
    protein_rich = tier in ("hero", "solid")
    kcal_target = calorie_target if calorie_target is not None else (goal.calories if goal else None)

    if kcal_target is not None and roast and not protein_rich and before.calories <= kcal_target < after_kcal:
        pool = "over_budget"  # this meal turned the ring red; a protein-rich meal doing so isn't scolded
    elif goal and before.protein_g < goal.protein_g <= after_protein:
        pool = "protein_goal"
    elif tier == "roast" and not roast:
        return None
    elif tier:
        pool = tier
    else:
        return None

    chosen = POOLS[pool]
    text = chosen.lines[seed % len(chosen.lines)].format(
        protein=round(meal.protein_g),
        calories=f"{round(meal.calories):,}",
        total_protein=round(after_protein),
        over=f"{round(after_kcal - kcal_target):,}" if kcal_target is not None else "0",
    )
    return Reaction(chosen.title, chosen.icon, chosen.mood, text)


def reaction_for_saved_meal(
    meals: list[Meal], meal_id: int, goal: Goal | None, roast: bool, calorie_target: float | None = None,
) -> Reaction | None:
    """React to the meal just saved. `meals` is that person's day, so another person's id finds nothing."""
    for index, meal in enumerate(meals):
        if meal.id == meal_id:
            before = services.totals_for(meals[:index])
            return react(services.totals_for([meal]), before, goal, seed=meal.id, roast=roast, calorie_target=calorie_target)
    return None


def roast_enabled(session: Session, owner: str) -> bool:
    preference = session.get(Preference, owner)
    return preference.roast if preference is not None else True


def set_roast(session: Session, owner: str, on: bool) -> None:
    preference = session.get(Preference, owner) or Preference(owner=owner)
    preference.roast = on
    session.add(preference)
    session.commit()
