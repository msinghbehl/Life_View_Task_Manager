# LVTM-0029 — The bot may create a commitment, behind a confirmation gate

Decided 2026-09-05, in use rather than in a wayfinder ticket — the first
decision here taken from dogfooding the built system instead of specifying
it. ⚠️ **Amends [LVTM-0009](./0009-bot-records-events-web-configures.md)**,
which put creating a Goal/Habit/Allowance in the "web only" column.

**The bot may now create a Habit, Allowance or Goal — but a creation never
lands on the model's say-so. It is always proposed, never written, until a
human taps ✅ on a prompt that names every permanent field in full.**

```
capture / entry / completion / reading  ->  lands immediately    (unchanged)
action on an existing row               ->  confirmation gate    (unchanged)
CREATE a commitment                     ->  confirmation gate    (new)
                                            + the prompt must spell out
                                              every permanent field
```

## What LVTM-0009 got right, and what it got wrong

It got the **asymmetry** right: you log a $12 lunch at the till and define
an Allowance's bound once, thinking about it. That is still true, and this
ADR does not touch where *editing* happens — an Allowance's bound is still
changed in a form, via Supersede or Correct.

What it got wrong was treating "a form beats a chat message" as a property
of the *surface* rather than of the *friction*. The thing a form actually
buys, for a permanent field, is the
[LVTM-0024](./0024-anything-the-closed-period-fold-reads-is-versioned.md)
warning: `direction`, `period` and a Habit's `schedule_kind` can never be
edited — getting one wrong means archive-and-recreate. `CreateEntityForm`
delivers that as a banner plus an "I understand" checkbox that gates Save.

A Telegram confirmation prompt can carry exactly the same information, and
the ✅ tap *is* the acknowledgment checkbox. The friction survives the move;
only the surface changes. LVTM-0009 read the surface as load-bearing when
the friction was.

## What forced the amendment

Dogfooding. Told to *"add eating fruits 3 times a day as a habit under
fitness"*, the shipped bot captured an Idea and replied with a link — and
the link was a bare relative path (`/create?from=12&kind=habit`), because
`bot.py` has never known its own web address. So the "web UI configures"
half of LVTM-0009 was, in practice, a dead end: the bot pointed at a door
it could not open.

Two ways out. Fix the bridge, or move the gate. Fixing the bridge keeps a
correct-but-slow path: phone → link → browser → form → back to chat, to
create the thing you already fully described in one sentence. Moving the
gate keeps the friction where it matters (the permanent fields) and drops
it where it never did (the surface).

## The rules that make this safe

1. **A creation is never executed inline.** `execute_operations` returns a
   `PendingConfirmation` for it, exactly as it already does for a `delete`
   or an `extend`. No model output writes a commitment on its own.
2. **The prompt states every permanent field, and says it is permanent.**
   Not a summary — the schedule, the direction, the period, the bound. This
   is the load-bearing half of the amendment; a create prompt that reads
   *"Create Habit 'Gym'?"* would be LVTM-0009's objection landing correctly.
3. **Every field is still enum-enforced at the boundary.** `ScheduleKind`,
   `Direction`, `AllowancePeriod`, `Unit`, and the Area id against the live
   offerable set — the same discipline `bot_ops.classifier_parse` already
   applies to every other operation. An off-list value is a parse failure
   and lands in `Unclassified`, never in storage.
4. **An Area is required, never defaulted.** An unplaced *capture* falls
   back to `Unsorted` (LVTM-0003); an unplaced *commitment* does not, for
   the same reason an Entry has no fallback — `Unsorted` is a triage queue,
   and a Habit parked there would be a permanent resident of it.
5. **Refuse rather than guess on a cadence the model cannot express.** A
   Habit schedules by weekday-set or N-per-**week**; there is no N-per-day.
   *"3 times a day"* is an **Allowance** with `direction=floor`,
   `period=day`, `unit=COUNT`, `bound=3` — a different entity, not a
   different phrasing. The prompt teaches that mapping, and the parser
   refuses `n_per_week > 7` rather than let a per-day rate be smuggled in
   as a weekly one.

## What stays web-only

Editing anything. Adding, renaming or merging **Areas**. Draining
`Unsorted`. Sweeps. The asymmetry LVTM-0009 identified holds for all of
them — none is a thing you do at the till or in the gym, and none has a
one-sentence spoken form the way *"add a 3x-a-week gym habit under
fitness"* does.

⚠️ **This is not a general licence to move configuration into chat.** The
test that admitted creation is: *can the whole configuration be stated in
one sentence, and can its irreversible parts be read back for confirmation
in one screen?* A multi-turn chat flow that interrogates you field by field
fails that test, and LVTM-0009's original objection to it stands unamended.
