# The Motivation library

Quotes and clips the bot draws from when it messages you.

> Read [README.md](README.md) first if you have not.

```bash
python scripts/quotes.py list
```

```
  id  kind   text                                                       caption             retired
  1   clip   [voice]                                                    -                   yes
  3   quote  You just can't beat the person who never gives up. — Babe  fitness · verified  no
```

## Add a quote

```bash
python scripts/quotes.py add "Do the work nobody sees."
python scripts/quotes.py add "Discipline weighs ounces." --caption "consistency"
```

```
  added #84  'Do the work nobody sees.'
```

⚠️ **Put the attribution in the text**, as `— Babe Ruth`. The Check-in
renders only the quote's body — the caption is never shown in Telegram,
so an author placed there is silently lost.

The caption is for you, in the web library. The seeded quotes use it for
`theme · confidence`, which is the closest thing to a tag the schema has.

## Edit and retire

```bash
python scripts/quotes.py edit 84 --text "Do the work nobody claps for."
python scripts/quotes.py retire 82
```

```
  retired #82 (soft-retired -- the row is still there)
```

Retired rows stay in the table and stop being drawn. There is no
un-retire: add it again if you change your mind.

## Clips cannot be added here

```bash
python scripts/quotes.py clip
```

```
  refused: a clip cannot be added from this tool -- a clip is a Telegram
  file_id, mintable only by sending a video/voice/photo message to the bot
  (07 D4). Send the media to the bot instead; it is captured into this
  library automatically.
```

This is structural, not a missing feature. A clip is stored as a Telegram
`file_id`, which only exists once media has been uploaded **to your
specific bot** — no video ever touches this machine's disk. There is no
URL-to-`file_id` path, so no tool can fabricate one.

**To add a clip:** send the video from Photos to the bot. Send it as
video, **not "as file"** — a document has no `file_id` this system
recognises and is silently ignored. Whatever caption you attach when
sending is the only label it gets.

## When you will actually see these

Less often than you would expect, and deliberately.

The Check-in prefers a line drawn from **your own history** and falls
back to the library only when there isn't one
([notifier_ops/motivation_rotation.py](../../notifier_ops/motivation_rotation.py)).
So while you are setting personal bests, you get:

```
🔥 Calories: 6 periods running -- your best ever.
```

and the quote waits. Once a streak breaks and nothing is at its peak, the
library takes over — arguably exactly when a quote is worth reading.

Quotes feed the **Check-in**; clips feed the **Last Call**. They draw
from separate pools, so an empty clip library never blocks a quote.
