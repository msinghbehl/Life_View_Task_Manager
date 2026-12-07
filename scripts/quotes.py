#!/usr/bin/env python3
"""Manage the Motivation library's quotes from the terminal -- retiring,
editing and re-tagging are web-only curation (LVTM-0009). The web UI's
Motivation library now retires and edits them (`api_routes/motivation.py`);
this is the terminal equivalent. Neither can tag: `tags` has no column.

    python scripts/quotes.py list
    python scripts/quotes.py add "Discipline equals freedom." --caption "Jocko"
    python scripts/quotes.py edit 4 --text "Discipline equals freedom, always."
    python scripts/quotes.py retire 4

⚠️ **A clip cannot be added here.** A clip is a Telegram `file_id`,
mintable only by sending a video/voice/photo to the bot (07 D4) -- there
is no local file to upload from a terminal, and no code path here that
talks to the Telegram Bot API. Send the media to the bot instead; it
lands in this same library automatically. `clip` below exists only to
say so on `--help` rather than leaving it a silent gap.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import add_yes_flag, base_parser, confirm, print_rows, run  # noqa: E402
from core.motivation import (  # noqa: E402
    add_quote,
    edit_motivation,
    get_motivation_or_raise,
    retire_motivation,
)

_CLIP_REFUSAL = (
    "a clip cannot be added from this tool -- a clip is a Telegram file_id, "
    "mintable only by sending a video/voice/photo message to the bot (07 D4). "
    "Send the media to the bot instead; it is captured into this library "
    "automatically."
)


def cmd_list(conn, _args) -> None:  # type: ignore[no-untyped-def]
    rows = conn.execute("SELECT * FROM motivation ORDER BY added_at, id").fetchall()
    print_rows(
        [
            {
                "id": r["id"],
                "kind": r["kind"],
                "text": r["body"] if r["kind"] == "quote" else f"[{r['clip_type']}]",
                "caption": r["caption"] or "-",
                "retired": "yes" if r["retired_at"] else "no",
            }
            for r in rows
        ],
        [("id", "id"), ("kind", "kind"), ("text", "text"), ("caption", "caption"), ("retired", "retired")],
    )


def cmd_add(conn, args) -> None:  # type: ignore[no-untyped-def]
    motivation_id = add_quote(conn, args.text, caption=args.caption)
    print(f"  added #{motivation_id}  {args.text!r}")


def cmd_edit(conn, args) -> None:  # type: ignore[no-untyped-def]
    get_motivation_or_raise(conn, args.id)
    edit_motivation(conn, args.id, body=args.text, caption=args.caption)
    after = get_motivation_or_raise(conn, args.id)
    print(f"  #{args.id}: {after['body']}")


def cmd_retire(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_motivation_or_raise(conn, args.id)
    label = row["body"] if row["kind"] == "quote" else f"[{row['clip_type']} clip]"
    if not confirm(f"retire Motivation #{args.id} {label!r}?", assume_yes=args.yes):
        print("  cancelled")
        return
    retire_motivation(conn, args.id)
    print(f"  retired #{args.id} (soft-retired -- the row is still there)")


def cmd_clip(_conn, _args) -> None:  # type: ignore[no-untyped-def]
    raise ValueError(_CLIP_REFUSAL)


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show every quote/clip, retired included").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="capture a quote")
    add.add_argument("text")
    add.add_argument("--caption")
    add.set_defaults(func=cmd_add)

    edit = sub.add_parser("edit", help="edit a quote's text/caption")
    edit.add_argument("id", type=int)
    edit.add_argument("--text")
    edit.add_argument("--caption")
    edit.set_defaults(func=cmd_edit)

    retire = sub.add_parser("retire", help="retire a quote or clip (soft-delete)")
    retire.add_argument("id", type=int)
    add_yes_flag(retire)
    retire.set_defaults(func=cmd_retire)

    clip = sub.add_parser(
        "clip",
        help="refused -- a clip is a Telegram file_id, mintable only by sending media to the bot",
    )
    clip.set_defaults(func=cmd_clip)

    run(parser)


if __name__ == "__main__":
    main()
