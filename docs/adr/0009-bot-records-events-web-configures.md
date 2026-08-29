# LVTM-0009 — The bot records events; the web UI configures

Decided 2026-08-27 in
[04 — Telegram bot evolution](../../updates/shipped/04-telegram-bot-evolution.md)
(D5, with D6 and D10 as corollaries). **Narrows
[02 D8](../../updates/shipped/02-categorization-life-domain-taxonomy.md).**

**Telegram writes what happened. The web UI defines what is tracked.**

| In chat — happens away from a screen | Web only — set up once, deliberately |
|---|---|
| capture · log an `Entry` · check off a `Habit` · log `Goal` progress | create a `Goal` / `Habit` / `Allowance` |
| `void` · `done` · `promote` · `delete` | bounds · units · periods · schedules |
| `area N` · `title N` · `due N` · `pause` / `resume` | adding, renaming, merging **Areas** |
| `achieved` / `extend` / `missed` on a Goal it nudged you about | draining `Unsorted`; bulk re-tag sweeps |

## Why a boundary and not a verb list

The originating ticket asked "what new capture *verbs* does the bot need?"
That question has no stable answer — every entity added since has suggested
two more verbs, and the list only grows. Asking instead *what class of thing
does the bot write* produces a line that settles cases nobody has raised
yet, which is the property a verb list can never have.

The map's working phrasing — "the bot is for capture, the web UI is for
viewing and managing" — was the right instinct but decides nothing at the
margin. It does not tell you where `void E19` goes. **Events versus
configuration** does, and it agrees with a split
[01](../../updates/shipped/01-domain-model-task-goal-habit.md) had already
arrived at independently for `Promote`: *"Capture stays fast in Telegram;
the web UI supplies the schedule or target date the new entity needs."*

The underlying asymmetry is about **where you are when the thing happens**.
You log a $12 lunch at the till, check off the gym at the gym, and notice a
fat-fingered `$120` seconds after typing it —
[03](../../updates/shipped/03-backend-data-architecture.md) D7 says outright
that a mis-logged Entry "must be fixable from the phone, since that is where
it was logged." You define an Allowance's bound and period once, thinking
about it, and a form beats a chat message for that every time.

## The nudge-answer clause

**The bot may accept answers to questions it asked.** An Overdue Goal pins to
the dashboard with a daily nudge (01); a daily nudge you can only answer by
opening a laptop is a nudge you train yourself to ignore, and a nudge you
ignore is worse than no nudge — it spends attention and buys nothing.

This is a genuine extension of "events only", admitted deliberately. It is
bounded by its own condition: the bot answers what the bot asked. It is not a
licence to put arbitrary state changes in chat.
[07](../../updates/backlog/07-notifications-motivational-nudges.md) still owns
*what* is pushed and *when*.

## What this narrows

02 D8 reads: *"Re-tagging is web UI only. The bot captures; it does not
curate."* Two things overtook it.

1. **Correcting before the write is unavoidable.** 04 D1 has the bot propose
   its classification and 04 D10 has new rows land with a 🛠 Fix affordance.
   The proposed **Area** is on screen either way; there is no coherent design
   in which you cannot correct it.
2. **The verb already exists.** Task_IQ ships `category N finance` today, so
   enforcing D8 strictly is not declining to add something — it is removing a
   capability, which needs a stronger argument than "capture should be fast."

D8 is kept where its reasoning holds. **Correction is capture; curation is
web.** Fixing the Area of the thing in front of you is part of capturing it.
Re-tagging in *bulk* is different in kind — it requires **scanning** first,
and Telegram is a poor list surface. So bulk sweeps (02 D5's add flow), Area
merge/retire reassignment, and draining `Unsorted` stay web-only, which is
where D8's real content always lived.

`Unsorted` remains machine-reachable only (02 D7) on **both** surfaces. The
bot never offers it as a choice; it only ever falls back to it.

## The corollary: what lands, and what waits

The same boundary sets write timing (04 D10):

- **New rows land immediately** — `Item`, `Entry`, `Completion`,
  `Reading` — each with a receipt stating the resulting figure.
  (04 called this last one `GoalProgress`; renamed by
  [13](../../updates/shipped/13-measured-goal-reading-log.md) D8 to match the
  entity and clear a clash with the widget of that name.)
- **Operations naming an existing id wait for a ✅ Run tap** — `done`,
  `delete`, `void`, `promote`, `extend`, the edit verbs.

This generalises behaviour Task_IQ already had rather than inventing one:
new Items were stored immediately with fix buttons, while actions on existing
rows waited. That encodes something true — an id mix-up in `done 4,5,6` feels
unrecoverable in a way a wrongly-filed Task does not.

Entries and Completions inherit "new row" even though they move numbers,
because three things hold together: 04 D2 intercepts uncertain Entries by
**asking** before writing; the receipt shows the resulting gauge, so a wrong
Entry is visible in the reply rather than discovered days later; and `void`
exists for the rest. Putting a tap on every gym check-off would tax the most
frequent daily action hardest.

## For the next engineer

- **The failure mode this prevents** is a bot that slowly grows a second,
  worse copy of the web UI — conversational flows for editing schedules and
  bounds, each one a form rendered in a medium with no form controls. If you
  find yourself designing a multi-turn chat flow to set a value, you are on
  the wrong side of this line.
- **"Can I do it in chat?" is answered by asking where you are when it
  happens**, not by how hard it is to build. Some configuration is easy to
  express in chat; that is not the test.
- **Do not read this as "the bot never reads."** 04 D7 keeps write receipts
  carrying the resulting gauge and adds `/remaining`, because
  [LVTM-0005](./0005-single-vps-sqlite-tailscale.md) puts the web UI behind
  Tailscale — Telegram is the only surface that survives Tailscale being off.
  Rich reads still belong to the views.
- **This ADR is coupled to single-user scope**, like LVTM-0005. If a second
  person ever captures into this system, "the web UI configures" stops being
  a convenience and starts needing permissions — at which point this is
  reopened, not extended.
