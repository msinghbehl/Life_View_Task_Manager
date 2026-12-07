"""Every verify-lifeview journey honours `LV_DEVICE` and `LV_SCHEME` (ticket 156 D6).

`scripts/verify-all` runs each journey on `iPhone 13` light and on `iPhone SE`
dark by setting those two variables. A journey that never reads them runs the
same thing twice and says it ran something else: `train-log-and-edit` was once
run "on iPhone SE dark" and ran iPhone 13 light. The one journey allowed to
ignore them sweeps its own sizes and both themes.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOURNEYS = ROOT / ".claude" / "skills" / "verify-lifeview" / "journeys"
SWEEPS_ITS_OWN_SIZES = "train-sheet-geometry"


def _code(path: Path) -> str:
    """The journey without its `//` comment lines, so a usage note that mentions
    LV_DEVICE cannot stand in for a read of it."""
    return "\n".join(line for line in path.read_text().splitlines() if not line.lstrip().startswith("//"))


def _journeys() -> list[Path]:
    return sorted(JOURNEYS.glob("*.mjs"))


def test_the_check_reaches_the_journeys() -> None:
    assert len(_journeys()) >= 20
    assert (JOURNEYS / f"{SWEEPS_ITS_OWN_SIZES}.mjs").is_file(), "the exception names a journey that no longer exists"


def test_every_journey_reads_both_flags_and_hands_them_to_the_harness() -> None:
    offenders: list[str] = []
    for path in _journeys():
        if path.stem == SWEEPS_ITS_OWN_SIZES:
            continue
        code = _code(path)
        for flag in ("LV_DEVICE", "LV_SCHEME"):
            if not re.search(rf"process\.env\.{flag}\b", code):
                offenders.append(f"{path.name} never reads {flag}")
        if not re.search(r"\{\s*device\s*,\s*colorScheme:\s*scheme\s*\}", code):
            offenders.append(f"{path.name} does not pass `{{ device, colorScheme: scheme }}` to journey()")
    assert not offenders, "\n".join(offenders)


def test_the_one_exception_really_sweeps_its_own_sizes() -> None:
    code = _code(JOURNEYS / f"{SWEEPS_ITS_OWN_SIZES}.mjs")
    assert "LV_DEVICE" not in code and "LV_SCHEME" not in code
    assert "for (" in code, "an exception that does not loop over sizes has no reason to ignore the flags"
