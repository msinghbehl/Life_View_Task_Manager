"""The unknown-food half of ticket 34: one lookup, then a mandatory
confirmation before anything is written or remembered.

Split from `bot_ops/execute_food.py` to hold both files under this
project's ~300-line convention, following the same pattern as
`execute_creates.py` / `execute_actions.py` / `execute_voice.py`.

⚠️ **D5 — no new call site.** `_lookup_nutrition` calls the exact same
`ModelCaller` the classifier uses, threaded down from `bot.py`'s single
OpenRouter client -- never a second HTTP client, dependency, or API key.
It fires once per *unknown* food and never again, because a confirmed
lookup is cached as a food row.

⚠️ **A failed lookup returns a `Question`, never raises.** `bot.py`'s
poller isolates a raising update and advances the offset, so an exception
here reaches the user as complete silence -- and on a path used at
mealtimes several times a day, silence is indistinguishable from success.
"""
from __future__ import annotations

import re

import os

import json
import sqlite3
from datetime import date
from fractions import Fraction

from bot_ops.classifier import ModelCaller
from bot_ops.operations import FoodLookupProposal, FoodOperation
from bot_ops.receipts import PendingConfirmation, Question, Receipt
from core.food import create_food, round_half_up
from core.units import Unit

from bot_ops.execute_food_writes import combine_food_receipts, write_food_entries


# ---------------------------------------------------------------------------
# Unknown food -- one OpenRouter lookup, then a mandatory confirmation (D4/D5)
# ---------------------------------------------------------------------------


def _build_lookup_prompt(food_name: str) -> str:
    """⚠️ The quantity is deliberately NOT passed in.

    It used to be, as a closing line ("The user is logging a quantity of 4
    of it"), and the model reasonably sized its portion to the whole
    order: asked about `cookie` with quantity 4 it answered *"4 medium
    chocolate chip cookies, 560 cal"*. `write_food_entries` then multiplied
    by the quantity a second time and logged **2240 calories** for four
    small cookies (ticket 81).

    It cut both ways: `butter chicken biryani` at quantity 0.75 came back
    as *"0.75 of a restaurant serving"*, so the 0.75 was applied twice and
    the meal was UNDER-counted — and that food row now permanently means
    three-quarters of a serving, so logging one whole serving later
    recorded 0.75 of one.

    The lookup's only job is "what is ONE of this?"; scaling is the
    caller\'s, and it cannot be done twice if the model never learns the
    number.
    """
    return f"""Estimate nutrition for a personal food-logging bot. Reply with
ONLY a single JSON object of this shape:

{{"portion": str, "calories": int, "protein_mg": int}}

- "portion" MUST name a concrete, named serving size (e.g. "1 medium
  banana", "100g cooked breast") -- never a bare food name with no
  portion, since an unnamed quantity is the single largest source of
  wrong nutrition data.
- ⚠️ **If the numbers rest on an assumption, the portion must SAY the
  assumption.** For anything mixed, home-made or built to order, the
  recipe IS the answer, and a portion that hides it cannot be checked by
  the person who made it:
    BAD  "1 cup (240ml) tea with milk"        -- how much of it is milk?
    GOOD "1 x 12 oz milk tea (8 oz milk)"
    BAD  "1 bowl of curry"
    GOOD "1 bowl chicken curry (~150g chicken, 1/2 cup coconut sauce)"
  The user reads this line before tapping to confirm; it is the only
  chance they have to catch a recipe that is not theirs. "tea with milk"
  was estimated as a splash and logged 20 calories for a drink that was
  really 8 oz of milk -- 162.
- "calories" is the WHOLE-CALORIE count for exactly that one portion.
- "protein_mg" is the protein in MILLIGRAMS for exactly that one portion
  (milligrams, not grams -- more precision than the display unit, so
  later rounding happens once, not per-unit).

- ⚠️ Protein carries 4 calories per gram, so the protein you give can
  NEVER account for more energy than "calories". If your numbers imply
  otherwise, one of them is wrong -- recheck before answering.
- ⚠️ **Estimating is the job, not a fallback.** Most of what a person
  eats has no label: a home-cooked curry, half a plate of biryani, a
  restaurant bowl. Reach for the manufacturer's label when there IS one
  and a standard reference (USDA FoodData Central) for a generic
  ingredient, but a dish without either is still entirely estimable.
- **For a composite or home-style dish, decompose it.** Break it into its
  main components, size each one for the stated portion, and add them up.
  "Half a plate of butter chicken biryani" is roughly a cup of cooked
  basmati, a few ounces of chicken thigh, and a cream-and-butter
  tomato sauce -- each of those is a number you know. Reason it through,
  then report the total.
- A good estimate beats no answer. The user has said they want close
  figures, not perfect ones.
- ⚠️ Reply {{"unknown": true}} ONLY when the text names no food at all
  (a typo, a fragment, something that is not eaten). **Never** because a
  dish lacks a standard serving size or an official label -- that is the
  normal case, and the case you are here to estimate.

- ⚠️ **Describe exactly ONE of this food, always.** One cookie, one
  serving, one bowl -- never "4 cookies" and never "half a plate",
  however many the person is eating. How many they ate is applied
  afterwards, by multiplying your answer; a portion covering several
  already would be counted twice over. If a single unit is ambiguous,
  pick the ordinary one and say which in "portion".

Food: {food_name!r}
"""


# Bounds for ONE portion of one food. Wide on purpose -- these exist to
# catch nonsense (a 10,000-calorie banana, a 500g-protein shake), never to
# second-guess a plausible figure.
MAX_CALORIES_PER_PORTION = 3000
MAX_PROTEIN_MG_PER_PORTION = 300_000
PROTEIN_KCAL_PER_GRAM = 4
# Rounding slack: a label rounds both numbers independently, so protein
# energy can legitimately land a little over the stated calories.
PROTEIN_ENERGY_TOLERANCE = 1.15


_LEADING_COUNT = re.compile(r"^\s*(\d+(?:\.\d+)?)")


def _portion_restates_quantity(portion: str, quantity: str) -> bool:
    """Whether the portion has folded the requested quantity into itself.

    ⚠️ The backstop for ticket 81. The prompt no longer tells the model
    how many are being eaten, which should make this impossible — but a
    prompt is one model swap away from behaving differently, and the
    failure it guards is silent: `4 x cookie` at a portion of "4 medium
    cookies" logged 2240 calories and looked exactly like a normal entry.

    ⚠️ Compares against the **requested quantity**, never "does it start
    with 1". Plenty of correct portions lead with another number — "100g
    cooked breast", "240 ml", "5" for egg whites — and a start-with-1 rule
    would reject all of them. Only a portion whose leading count equals
    the quantity the user asked for is suspicious, and only when that
    quantity is not 1.
    """
    try:
        wanted = float(quantity)
    except (TypeError, ValueError):
        return False
    if wanted == 1:
        return False
    match = _LEADING_COUNT.match(portion)
    return match is not None and float(match.group(1)) == wanted


def _validation_error(portion: str, calories: int, protein_mg: int) -> str | None:
    """Why these numbers cannot be right, or `None` if they might be.

    ⚠️ Deliberately NOT a second model call. The checks below are
    arithmetic and physics: they cost nothing, cannot themselves
    hallucinate, and catch the failure that actually matters -- a
    confident, wrong number written silently into a fold the user then
    reads as fact.

    The energy check is the load-bearing one. Protein is 4 kcal/g, so a
    food cannot contain more protein-energy than total energy. That single
    constraint rejects most invented pairs, because a model inventing one
    number rarely keeps the other consistent with it.
    """
    if not portion:
        return "no portion named"
    if calories < 0 or protein_mg < 0:
        return "a negative amount"
    if calories > MAX_CALORIES_PER_PORTION:
        return f"{calories} calories in one portion"
    if protein_mg > MAX_PROTEIN_MG_PER_PORTION:
        return f"{protein_mg / 1000:g} g of protein in one portion"
    protein_energy = (protein_mg / 1000) * PROTEIN_KCAL_PER_GRAM
    if protein_energy > calories * PROTEIN_ENERGY_TOLERANCE:
        return (
            f"{protein_mg / 1000:g} g protein is {protein_energy:.0f} calories "
            f"of energy, but the food is said to have only {calories}"
        )
    return None


LOOKUP_MAX_ATTEMPTS = 2


def _nutrition_model(fallback: ModelCaller) -> ModelCaller:
    """The configured nutrition model, or the caller's own if none is set.

    Built here rather than threaded from `bot.py` so every path that
    estimates a food -- typed capture, voice, /retry -- gets the same
    model without four call sites having to remember."""
    import httpx

    from telegram_client import OPENROUTER_FOOD_MODEL_ENV_VAR, make_model_caller

    if not os.environ.get(OPENROUTER_FOOD_MODEL_ENV_VAR):
        return fallback
    return make_model_caller(httpx.Client(), model_env_var=OPENROUTER_FOOD_MODEL_ENV_VAR)


def _lookup_nutrition(
    food_name: str, quantity: str, call_model: ModelCaller
) -> dict[str, object] | None:
    """Up to `LOOKUP_MAX_ATTEMPTS` model calls out, `None` once all have
    failed -- matching `bot_ops.classifier.classify`'s own retry shape
    rather than inventing a second one.

    ⚠️ Returns `None` instead of raising. `bot.py`'s poller isolates a
    raising update (`except Exception` around `_dispatch_update`) and
    advances the offset, which means an exception here reaches the user
    as **complete silence** -- no receipt, no error, nothing. For a
    capture path used several times a day at mealtimes, silence is
    indistinguishable from success, and the user would reasonably assume
    the food was logged. So a failed lookup must come back as a Question
    the caller can voice (04 D2's "ask instead of guessing"), never as an
    exception.
    """
    # ⚠️ Uses the food model when one is configured, falling back to the
    # caller's own. Scoped to this function so the upgrade touches only
    # nutrition estimation and never the per-message classifier.
    call_model = _nutrition_model(call_model)
    complaint: str | None = None
    for attempt in range(LOOKUP_MAX_ATTEMPTS):
        try:
            prompt = _build_lookup_prompt(food_name)
            if complaint:
                # ⚠️ Retry with the reason attached. Re-asking the same
                # question unchanged mostly re-earns the same answer; a
                # model told which number contradicted which usually
                # fixes the pair rather than repeating it.
                prompt += f"\nYour previous answer was rejected: {complaint}. Correct it."
            raw = call_model(prompt)
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("food lookup response was not a JSON object")
            if payload.get("unknown"):
                # ⚠️ Push back ONCE before accepting it. An over-cautious
                # refusal is its own failure: "butter chicken biryani"
                # came back unknown three spellings running, not because
                # it is unrecognisable but because it has no label and no
                # standard serving -- which is true of most of what
                # anyone actually eats.
                #
                # A second ask that names the way out (decompose it)
                # rescues those without weakening the honest case:
                # something that genuinely is not food says unknown again
                # and becomes a Question, which is still the right
                # answer for it.
                if attempt + 1 >= LOOKUP_MAX_ATTEMPTS:
                    return None
                complaint = (
                    "you replied `unknown`. Unless the text names no food at all, "
                    "that is not an acceptable answer -- a dish with no label and no "
                    "standard serving is the NORMAL case. Decompose it into its main "
                    "components, size each for the stated portion, add them up, and "
                    "report the total"
                )
                continue
            portion = str(payload["portion"]).strip()
            calories = int(payload["calories"])
            protein_mg = int(payload["protein_mg"])
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            complaint = None
            continue
        if _portion_restates_quantity(portion, quantity):
            # ⚠️ Re-ask rather than silently divide the numbers down. The
            # portion text is what gets stored and shown on the ✅ prompt,
            # so a quietly-rescaled figure under a portion that still
            # reads "4 medium cookies" would be a different lie, not a
            # fix -- and the food row would keep that wrong identity for
            # every future log of it.
            complaint = (
                f"your portion {portion!r} describes {quantity} of them. Describe "
                "exactly ONE, with its own calories and protein; how many were "
                "eaten is applied afterwards"
            )
            continue
        complaint = _validation_error(portion, calories, protein_mg)
        if complaint is not None:
            continue
        return {"portion": portion, "calories": calories, "protein_mg": protein_mg}
    return None


def build_unknown_food_confirmation(
    op: FoodOperation, call_model: ModelCaller | None, transcript: str = "", proposed_date: date | None = None
) -> PendingConfirmation | Question:
    """D4: an unknown food is proposed, never written on the model's own
    say-so. Performs the ONE lookup call this proposal needs (D5) and
    shows the numbers, the assumed portion, and that it came from a
    lookup -- never anything a ✅ tap has not first seen in full.

    Returns a **Question** when the lookup fails outright, so the capture
    still gets an answer the user can act on instead of vanishing.

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    if call_model is None:
        raise ValueError("an unknown food capture needs a model caller to look it up")
    lookup = _lookup_nutrition(op.food_name, op.quantity, call_model)
    if lookup is None:
        return Question(
            f'❓ I could not look up "{op.food_name}". Tell me its calories and '
            f"protein per portion and I will remember it.",
            op,
        )
    proposal = FoodLookupProposal(
        food_name=op.food_name,
        quantity=op.quantity,
        occurred_on=op.occurred_on,
        portion=str(lookup["portion"]),
        calories=int(lookup["calories"]),
        protein_mg=int(lookup["protein_mg"]),
    )
    calories_amount, protein_amount = _resolve_lookup_amounts(proposal)
    per_portion_protein_g = round_half_up(Fraction(int(lookup["protein_mg"]), 1000))
    heard = transcript.strip()
    spoken = f'🎤 "{heard}"\n\n' if heard else ""
    prompt = (
        spoken
        + f'🍽 "{op.food_name}" ({op.quantity}×) — not in your food table.\n'
        f"  Looked up (per {lookup['portion']}): {lookup['calories']} cal, "
        f"{per_portion_protein_g} g protein\n"
        f"  Total for {op.quantity}×: {Unit.CALORIES.format(calories_amount)} cal, "
        f"{Unit.GRAMS.format(protein_amount)} g protein\n"
        "  Log it, and remember it for next time?"
    )
    return PendingConfirmation(proposal, prompt, proposed_date=proposed_date)


def _resolve_lookup_amounts(proposal: FoodLookupProposal) -> tuple[int, int]:
    """The same multiply-then-round-once math `core.food.
    resolve_food_to_entries` performs against a stored row (D3), applied
    here against a not-yet-stored lookup result -- kept in lock-step by
    both calling the same `core.food.round_half_up`."""
    qty = Fraction(proposal.quantity)
    calories_amount = round_half_up(Fraction(proposal.calories) * qty)
    protein_amount = round_half_up((Fraction(proposal.protein_mg) * qty) / 1000)
    return (calories_amount, protein_amount)


def confirm_food_lookup(conn: sqlite3.Connection, proposal: FoodLookupProposal, today: date) -> Receipt:
    """The ✅ half of D4: writes the Entries AND inserts the food row, so
    the same name never triggers a second lookup (D4/D5's whole cost
    argument)."""
    calories_amount, protein_amount = _resolve_lookup_amounts(proposal)
    # ⚠️ The new row's id is threaded through rather than passing None.
    # A food created this instant has no links, so this is a no-op TODAY --
    # but reasoning "no links can exist yet, so skip it" is exactly the
    # kind of cross-function assumption CLAUDE.md names as a tripwire: the
    # day links are seeded at creation, the omission would be silent.
    new_food_id = create_food(
        conn,
        name=proposal.food_name,
        portion=proposal.portion,
        calories=proposal.calories,
        protein_mg=proposal.protein_mg,
    )
    receipts = write_food_entries(
        conn, proposal.food_name, proposal.quantity, calories_amount, protein_amount,
        date.fromisoformat(proposal.occurred_on), today, food_id=new_food_id,
    )
    return combine_food_receipts(receipts)
