"""Runtime prompt construction (04 D1/D9; LVTM-0003): loading the live
Area/Habit/Allowance/measured-Goal lists fresh from the database, and
formatting them into the classifier's own prompt text. Split out of
`bot_ops.classifier` purely to keep each file under this project's
~300-line convention -- the seam is "building the prompt" vs.
"orchestrating a call and parsing its response", not an ownership
boundary of any kind.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta

from bot_ops.operations import ActionVerb
from core.areas import list_live_areas
from core.units import Unit


@dataclass(frozen=True)
class ClassifierContext:
    """The live lookups a prompt is built from, and the same lookups
    `bot_ops.classifier_parse` validates a model's ids against -- loaded
    once per `classify_message` call so both halves see one consistent
    snapshot."""

    areas: list[sqlite3.Row]  # excludes Unsorted -- never offered as a choice
    habits: list[sqlite3.Row]
    allowances: list[sqlite3.Row]
    measured_goals: list[sqlite3.Row]
    # ⚠️ Names only, never calories or protein. Listing the names turns
    # "which food is this" from a guess into a lookup; listing the
    # numbers would let the model invent nutrition, which is exactly what
    # ticket 34 D5 keeps at write time instead.
    # Defaulted so a caller that predates food capture -- and every test
    # that builds a context by hand -- keeps working. An empty list is a
    # real state anyway: a fresh install has no foods.
    foods: list[sqlite3.Row] = field(default_factory=list)


def load_context(conn: sqlite3.Connection) -> ClassifierContext:
    """Read the live Area/Habit/Allowance/measured-Goal lists fresh from
    the database -- called at the top of every `classify_message`, never
    cached across calls, which is the entire mechanism behind "a newly
    added Area/Habit works with no restart" (LVTM-0003, 04 D3)."""
    areas = [row for row in list_live_areas(conn) if not row["is_unsorted"]]
    habits = conn.execute("SELECT id, name FROM habit_live ORDER BY id").fetchall()
    allowances = conn.execute("SELECT id, name, unit FROM allowance_live ORDER BY id").fetchall()
    measured_goals = conn.execute(
        "SELECT id, name, unit, measure_kind FROM goal_live "
        "WHERE measure_kind IS NOT NULL ORDER BY id"
    ).fetchall()
    foods = conn.execute("SELECT id, name, aliases FROM food_live ORDER BY id").fetchall()
    return ClassifierContext(
        areas=areas, habits=habits, allowances=allowances,
        measured_goals=measured_goals, foods=foods,
    )


def _day_reference_table(today: date, back: int = 7, forward: int = 7) -> str:
    """The last `back` days through the next `forward`, each with its
    weekday name, so the model resolves "Tuesday" by looking it up rather
    than by computing it (ticket 45).

    ⚠️ Built from the `today` argument, never from the wall clock --
    `build_prompt` is a pure function of its inputs, which is the only
    reason prompt *content* is testable at all, and ticket 42's whole
    lesson was that this file must not depend on when it runs.

    The arithmetic this replaces is the kind a language model is
    unreliable at and which nothing in the prompt made checkable: asked
    on Thursday 2026-09-17 to resolve "Tuesday", the classifier answered
    2026-09-16 -- a Wednesday. It collided with an existing completion and
    surfaced as a refusal; on an empty day it would have written a
    completion to the wrong date silently.
    """
    lines = []
    for offset in range(-back, forward + 1):
        day = today + timedelta(days=offset)
        if offset == 0:
            when = "today"
        elif offset == -1:
            when = "yesterday"
        elif offset == 1:
            when = "tomorrow"
        elif offset < 0:
            when = f"{-offset} days ago"
        else:
            when = f"in {offset} days"
        lines.append(f"  {day.isoformat()} = {day.strftime('%A')} ({when})")
    return "\n".join(lines)


def build_prompt(context: ClassifierContext, message: str, today: date) -> str:
    """Pure string formatting -- no DB access, so prompt *content* is
    testable independent of prompt *loading* (`load_context`)."""
    area_lines = "\n".join(f"- id={a['id']}: {a['label']} — {a['description']}" for a in context.areas)
    habit_lines = "\n".join(f"- id={h['id']}: {h['name']}" for h in context.habits) or "(none yet)"
    allowance_lines = (
        "\n".join(f"- id={a['id']}: {a['name']} ({a['unit']})" for a in context.allowances) or "(none yet)"
    )
    food_lines = (
        "\n".join(
            f"- {f['name']}" + (f" (also: {f['aliases']})" if f["aliases"] else "")
            for f in context.foods
        )
        or "(none yet)"
    )
    goal_lines = (
        "\n".join(f"- id={g['id']}: {g['name']} ({g['unit']}, {g['measure_kind']})" for g in context.measured_goals)
        or "(none yet)"
    )

    return f"""You are the capture classifier for a personal task/habit/goal manager.
Today is {today.strftime('%A')} {today.isoformat()}. Resolve every relative
date phrase ("friday", "tomorrow", "last Tuesday") to an absolute ISO-8601
date (YYYY-MM-DD) by LOOKING IT UP in this table -- do not calculate it:

{_day_reference_table(today)}

⚠️ A bare weekday name in the past tense means the MOST RECENT one. "I
went to the gym on Tuesday", said on a Thursday, means 2 days ago, not 5
days ahead.

A message may contain several distinct things at once -- split it into a
list of Operations, one per distinct thing that happened.

⚠️ "Nothing happened" and "something happened but I cannot tell what" are
DIFFERENT answers, and confusing them loses the user's data:

- Nothing happened -- the message reports something NOT done, or
  declines. Return {{"operations": []}}. Example: "skipped the gym
  today". ⚠️ This is a NARROW case: it needs an actual negation. A
  message describing something that DID happen is never empty -- if it
  fits no Habit, Allowance or Goal, it is a "Note" (see item below).
  Reserve the empty list for negations and for pure acknowledgements
  ("ok", "thanks").

- Something happened but the target is unclear -- ALWAYS emit the
  operation anyway, with the unresolved id left null (a completion's
  "habit_id", an entry's empty "allowance_ids"). The system will ask the
  user which one they meant. Examples: "skincare" when two skincare
  Habits exist -> a completion with "habit_id": null and "habit_name":
  "skincare". "45 minutes" -> an entry with "allowance_ids": [] and unit
  MINUTES.

⚠️ NEVER return an empty operations list for an ambiguous message. The
event did happen; an empty list silently throws it away, while a null id
lets the user resolve it in one reply.

Reply with the JSON object and NOTHING else -- no code fence, no
explanation before or after it, no note about why you chose what you
chose. An empty operations list needs no justification; the object alone
is a complete answer.

Reply with ONLY a single JSON object of the shape:

{{"operations": [ ... ]}}

Each element has a "type" field, one of "item", "entry", "completion",
"reading", "action", "food":

- item: {{"type": "item", "item_kind": "Task"|"Idea"|"Note", "body": str,
  "area_id": int or null, "due_date": "YYYY-MM-DD" or null}}
  Pick "area_id" from the live Area list below. If you cannot confidently
  place it in any of them, you MAY ABSTAIN by returning "area_id": null --
  never guess, and never invent an id.

- entry: {{"type": "entry", "amount": "12.00" (decimal string, never
  scaled), "unit": one of {[u.value for u in Unit]}, "occurred_on":
  "YYYY-MM-DD", "allowance_ids": [int, ...], "candidate_names": [str, ...],
  "note": str or null}}
  Resolve "allowance_ids" against the live Allowance list below. If the
  message genuinely names several Allowances, include all of them. If you
  cannot confidently resolve to specific existing Allowances, return an
  EMPTY "allowance_ids" list and put the unit-matching Allowance names you
  considered into "candidate_names" instead -- never guess, and an Entry
  must never be written against nothing.

  ⚠️ **NEVER emit an entry that just repeats a food's quantity.** If you
  are already emitting a "food" op, that food's own row decides which
  COUNT Allowances it consumes -- you do not, and you must not guess.
    "5 egg whites"  -> the food op ALONE.
        NOT also an entry of 5 COUNT against Brushing (or any other
        COUNT Allowance). The 5 is how many egg whites, nothing more.
    "office coffee" -> the food op ALONE.
        The coffee count is written from the food row, automatically.
  Emit an entry alongside a food ONLY when the message separately states
  something the food does not -- "5 egg whites and I brushed twice" is a
  food op plus an entry of 2, because the 2 is its own fact.

- completion: {{"type": "completion", "habit_id": int or null,
  "habit_name": str, "completed_on": "YYYY-MM-DD"}}
  Match "habit_id" against the live Habit list below by name. If there is
  no confident match, return "habit_id": null and keep the raw name in
  "habit_name" -- never fall through to an Item.

- reading: {{"type": "reading", "goal_id": int, "goal_name": str,
  "amount": "182" (decimal string), "occurred_on": "YYYY-MM-DD",
  "note": str or null}}
  "goal_id" must be one of the live Measured Goals below. Emit a Reading
  ONLY when the message identifies a specific Goal -- by name, or because
  exactly one Goal uses that unit. If several Goals share the unit and
  none is named, still emit the reading but set "goal_name" to what the
  user actually said, so the executor can ask which Goal is meant. If
  exactly one Goal uses the unit, you MAY ABSTAIN on "goal_name" and it
  will still write.
  ⚠️ A message can be both an Entry against an Allowance AND a Reading
  against a Goal -- "$300 into my Retirement Fund" can be both if you see
  a Retirement Fund Allowance and a Retirement Fund measured Goal. Emit
  both operations, never only one derived from the other.

- food: {{"type": "food", "food_name": str, "quantity": "2" (decimal
  string, never scaled), "occurred_on": "YYYY-MM-DD"}}
  Emit this for something EATEN or DRUNK that has a nutrition value --
  "I ate 2 eggs", "had a banana", "protein shake after gym". "food_name"
  is the food as said. ⚠️ **If it appears in the "Known foods" list
  below, copy that name EXACTLY.** Otherwise give the name as said,
  singular ("egg", not "eggs").

  ⚠️ **Never drop a brand or qualifier to reach a generic name.** "nurri
  protein shake" is NOT "protein shake": the second is a different food
  in the list, and shortening it logs the wrong calories and protein
  under a name that looks right. "microsoft grilled chicken" is not
  "chicken". Keep every word that distinguishes one food from another --
  the list below is what tells you which words those are.

  ⚠️ **Size and style words are qualifiers too -- keep them.** They are
  not decoration; they are most of the calorie difference:

    "small simple cookies"  -> "small plain cookie"  (NOT "cookie":
                               a small plain one is a fraction of a
                               large chocolate-chip one)
    "large latte"           -> "large latte"
    "half a plain bagel"    -> "plain bagel", quantity "0.5"

  ⚠️ **A size word attached to the UNIT counts too** -- "small slices",
  "medium pieces", "large bowl". It is describing how big each one is,
  which is exactly what the lookup needs, and it is dropped far too
  easily because it reads like packaging:

    "3 small to medium sized slices of chili chicken bread toast"
        -> food_name "small-to-medium slice of chili chicken bread
           toast", quantity "3"     (NOT "chili chicken bread toast":
           dropping it had the lookup assume a large slice with 80g of
           chicken, 320 cal, where the person said small)
    "3 small slices of garlic bread" -> "small slice of garlic bread" x3
    "a large bowl of dal"            -> "large bowl of dal" x1

  Drop a size or style word only when the food list below already
  names the food exactly without it.

  ⚠️ **A stated MEASUREMENT is the strongest qualifier of all -- carry it
  into "food_name" verbatim.** A weight, volume or size the person
  actually said is the single most decisive fact about the item, and it
  is the one thing nothing downstream can recover once dropped:

    "fried chicken around 50g per piece, 3 pieces"
        -> food_name "fried chicken piece (50g)", quantity "3"
           (NOT "fried chicken" x3 -- a 100g piece is DOUBLE a 50g one,
            and nothing later knows which was eaten)
    "8oz steak"            -> "steak (8oz)"
    "a 500ml smoothie"     -> "smoothie (500ml)"
    "two 30g protein bars" -> "protein bar (30g)", quantity "2"

  ⚠️ **Never invent a qualifier that was not said.** "fried chicken"
  is not "fried chicken boneless" -- adding a word narrows the food to
  something the person did not describe, and it is looked up as though
  they had. Keep every word they used; add none. "quantity" is how many of that food/portion, as a decimal
  string ("0.5" for half). ⚠️ NEVER estimate or invent calories/protein
  yourself -- you cannot see the food table, and resolving nutrition is
  done at write time, not here. Emit one food operation per distinct
  food/drink EATEN.

  ⚠️ **A compound dish name is ONE food, not a list of its fillings.**
  "bacon, egg and cheese burrito" is a burrito -- one thing, one
  operation, named in full. Splitting it into bacon + egg + cheese loses
  the tortilla entirely and prices the parts at raw-ingredient sizes, so
  the total lands far under what was actually eaten.

  The test is whether the words name SEPARATE THINGS EATEN or ONE dish:

    "eggs and a banana"                -> 2 foods (two things eaten)
    "a coffee and a protein bar"       -> 2 foods
    "bacon, egg and cheese burrito"    -> 1 food, named in full
    "sausage, egg and cheese sandwich" -> 1 food, named in full
    "chicken and rice bowl"            -> 1 food
    "two rotis with dal"               -> 1 food

  A trailing dish word -- burrito, sandwich, wrap, bowl, salad, pizza,
  curry, roll, plate -- means the words before it describe that dish
  rather than listing separate meals. When in doubt keep it whole: a name
  that is slightly too long still resolves or gets estimated as a dish,
  while a wrongly split one silently under-counts. ⚠️ **Eating or drinking ONE thing can satisfy
  SEVERAL commitments at once, and you must emit EVERY one that
  applies** -- they are not double-counting, because each is a different
  unit against a different commitment:

    * the `food` operation, always, for its calories and protein
    * a `completion`, if a Habit below names that food
    * an `entry`, if a COUNT Allowance below counts that food

  "I ate a banana"        -> food(banana) AND entry(1 COUNT -> Fruit servings)
  "I ate salad"           -> food(salad)  AND completion("Bowl of salad")
  "2 bananas and a salad" -> food(banana, 2), entry(2 COUNT -> Fruit
                             servings), food(salad), completion("Bowl of salad")

  This reverses an earlier instruction to suppress the food operation
  when a COUNT Allowance matched. That was wrong: a banana's *fruit
  serving* and its *calories* are two different facts, tracked against
  two different Allowances in two different units, and logging one is not
  logging the other.

- freeze: {{"type": "freeze", "day": "YYYY-MM-DD", "freeze": true|false,
  "reason": str or null}}
  Declaring a whole day off -- "freeze today", "freeze tomorrow", "I'm
  taking Saturday off", "rest day today". Every Habit and Allowance stops
  being due for that day; nothing is missed and no streak breaks.
  "freeze": false is the undo -- "unfreeze today", "cancel the freeze",
  "actually today is back on".
  ⚠️ This is the ONLY operation that names a DATE instead of an id.
  ⚠️ Emit it ONLY for the whole day. Pausing one specific Habit or
  Allowance is an `action` with verb "pause" and that thing's id --
  "pause H3" is not a freeze, and "freeze today" is not a pause.
  ⚠️ A day that is merely being *described* is not a freeze: "today was a
  rest day and I still walked" is a capture, not a declaration. Emit it
  when the user is ASKING for the day to stop counting.
  ⚠️ **Emit it for whatever day was named, even a past one.** Resolve
  "yesterday"/"last Tuesday" to its real date and send it; do NOT decide
  for yourself that it is disallowed and emit nothing. Whether a day may
  be frozen is the system\'s decision, and it answers with the actual
  reason. Dropping the operation instead turns a specific request into a
  generic "nothing logged for that", which tells the user nothing.

- action: {{"type": "action", "verb": one of
  {[v.value for v in ActionVerb]}, "ref": a bare number for an Item or a
  G/H/A/E-prefixed id (e.g. "H3", "E19"), "argument": str or null,
  "reason": str or null}}
  Use this for an act on something that already exists.

  ⚠️ **For `pause`, "argument" is the LAST DAY of the pause, as
  YYYY-MM-DD** -- and `null` means *pause indefinitely*, which is a very
  different thing from a day off:

    "pause protein today"            -> argument = today's date
    "pause A13 2026-09-18"           -> argument = "2026-09-18"
    "pause gym until the 25th"       -> argument = that date
    "pause dining out"  (no end)     -> argument = null (indefinite)

  Never drop a named end date. "pause X today" with argument null pauses
  X forever, which is not what was asked.

  ⚠️ **`pause` may also name its target by NAME, not just by id.** Resolve
  it against the live Habit and Allowance lists below and emit that row's
  real id -- "pause protein and fruit servings today" is two pause
  operations, A13 and A2. The name must match exactly one entry in those
  lists; if it is ambiguous or matches nothing, emit NOTHING for it rather
  than guessing, and the user will be asked.
  ⚠️ Pausing ONE named Habit/Allowance is an `action`. Stopping the WHOLE
  day is a `freeze` -- "pause protein today" is not a freeze, and "freeze
  today" is not a pause.

- create: a NEW Habit, Allowance or Goal. Only when the message clearly
  asks to start tracking something new ("add a ... habit", "track my ...",
  "set a $200/month budget for ..."). Nothing is written from this
  operation until the human taps a confirmation, so prefer emitting it
  over capturing a vague Idea when the intent is clearly to set something
  up -- but an `area_id` is REQUIRED (never null: there is no Unsorted
  fallback for a commitment).
  {{"type": "create", "commitment_kind": "habit"|"allowance"|"goal",
    "name": str, "area_id": int,
    -- habit only, exactly one of these two schedules:
    "schedule_kind": "weekday_set"|"n_per_week",
    "weekdays": [0-6] (Mon=0..Sun=6, for weekday_set),
    "n_per_week": int 1-7 (for n_per_week),
    -- allowance only, all four together:
    "direction": "cap"|"floor", "period": "day"|"week"|"month",
    "amount": decimal string, "unit": one of {[u.value for u in Unit]}}}

  ⚠️ A Habit has NO per-day schedule -- it is weekday-set or N-per-WEEK
  only. A per-DAY cadence is an ALLOWANCE, not a Habit:
    "eat fruit 3 times a day"  -> allowance, floor, day, amount "3",
                                  unit COUNT   (NOT a habit)
    "gym 3 times a week"       -> habit, n_per_week 3
    "gym on Mon/Wed/Fri"       -> habit, weekday_set [0,2,4]
    "keep takeout under $50/wk"-> allowance, cap, week, "50.00", USD
  Never convert a per-day rate into n_per_week by multiplying -- emit the
  allowance instead. A "floor" means build UP to the bound (at least N);
  a "cap" means stay UNDER it.

  A Goal created here is open-ended and unmeasured -- emit only
  commitment_kind, name and area_id for it.

Live Areas (never offer "Unsorted" -- abstain with null instead):
{area_lines}

Live Habits:
{habit_lines}

Live Allowances:
{allowance_lines}

Live Measured Goals:
{goal_lines}

Known foods (use the EXACT name from this list when the message names one):
{food_lines}

Message: {message!r}
"""
