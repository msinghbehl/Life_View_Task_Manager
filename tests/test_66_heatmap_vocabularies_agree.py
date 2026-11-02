"""The server's heatmap states and the web UI's must stay in step (66).

⚠️ They are two different vocabularies on purpose — the server speaks the
domain's names (`all_satisfied`), the UI speaks its shape names (`met`) —
and `web/src/lib/types.ts` translates between them.

The translation was missing entirely. `HeatmapDay.state` was typed as the
UI's `MarkState`, which was false, so TypeScript accepted `all_satisfied`
flowing straight into a `Mark`. `data-s="all_satisfied"` matched no rule
in `mark.css`, and every cell rendered at the correct 29x29px with no
background and no border. The consistency grid was invisible from the day
it shipped, and no test noticed because nothing compared the two lists.

This is that comparison. It fails if either side gains, loses or renames
a state without the other following.
"""
from __future__ import annotations

import re
from pathlib import Path

from core.economy.heatmap import MarkState

_TYPES_TS = Path(__file__).resolve().parent.parent / "web" / "src" / "lib" / "types.ts"


def _ts_union(name: str) -> set[str]:
    """The string members of an exported TS union type."""
    source = _TYPES_TS.read_text()
    match = re.search(rf"export type {name} =\s*(.+?);", source, re.S)
    assert match, f"{name} not found in types.ts"
    return set(re.findall(r"'([a-z_]+)'", match.group(1)))


def _ts_map_keys(name: str) -> set[str]:
    source = _TYPES_TS.read_text()
    match = re.search(rf"export const {name}[^=]*=\s*\{{(.+?)\}};", source, re.S)
    assert match, f"{name} not found in types.ts"
    return set(re.findall(r"^\s*([a-z_]+):", match.group(1), re.M))


def test_the_ui_knows_every_state_the_server_can_send():
    server = {s.value for s in MarkState}
    assert _ts_union("HeatmapState") == server, (
        "web/src/lib/types.ts's HeatmapState has drifted from core.economy.heatmap.MarkState"
    )


def test_every_server_state_has_a_shape_to_draw():
    """⚠️ The actual bug. A state with no entry here renders as an
    invisible cell -- correctly sized, styled by nothing."""
    server = {s.value for s in MarkState}
    assert _ts_map_keys("HEATMAP_STATE_TO_MARK") == server


def test_the_translation_targets_only_real_shapes():
    """Every value must be a shape `mark.css` actually styles, or the
    cell is invisible for the opposite reason."""
    source = _TYPES_TS.read_text()
    match = re.search(r"export const HEATMAP_STATE_TO_MARK[^=]*=\s*\{(.+?)\};", source, re.S)
    targets = set(re.findall(r":\s*'([a-z]+)'", match.group(1)))
    assert targets <= _ts_union("MarkState")

    css = (_TYPES_TS.parent.parent / "components" / "ui" / "mark.css").read_text()
    styled = set(re.findall(r"\[data-s='([a-z]+)'\]", css))
    missing = targets - styled
    assert not missing, f"mark.css styles no shape for: {sorted(missing)}"
