# /// script
# requires-python = ">=3.10"
# ///
"""
Update everything that is generated from the vault, in order, and print what ran.

Run from the vault root after adding or editing soft magnetic compounds:
    uv run tools/update_all.py

Each step is its own script, run with `uv run` (so each keeps its own dependencies). A failing
step is reported and the rest still run. At the end it lists every file the run created or changed.

To add a step (e.g. a new figure), add a line to STEPS. Figure folders that exist but are not in
STEPS or SKIPPED are reported, so a new figure is not silently left out.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

VAULT = Path(__file__).resolve().parent.parent

# (label, script relative to the vault root, extra arguments), run top to bottom.
STEPS = [
    ("Soft magnetic compounds -> polymer notes", "tools/sync_polymer_notes.py", ["--write"]),
    ("Figure 01: saturation vs permeability", "figures/01_soft_magnetic_bsat_vs_mu/make.py", []),
    ("Figure 02: compound search Sankey", "figures/02_soft_magnetic_search_sankey/make.py", []),
    ("Figure 03: conductive feedstocks (03a-03d, 03e ranking, 03f hybrids builds)", "figures/03_conductive_feedstocks/make.py", []),
    ("Figure 04: polymer scores", "figures/04_polymer_scores/make.py", []),
    ("Figure 05: printability tree", "figures/05_printability_tree/make.py", []),
    ("Figure 06: low-melt alloy hybrids timeline", "figures/06_hybrids_timeline/make.py", []),]

# Scripts deliberately not run, with the reason (printed every run as a reminder).
SKIPPED: dict[str, str] = {}

# Where outputs land; files here modified during the run are listed at the end.
WATCHED = [VAULT / "figures", VAULT / "notes" / "hardware" / "materials" / "unfilled material categories"]


def snapshot() -> dict[Path, float]:
    return {p: p.stat().st_mtime for d in WATCHED if d.exists() for p in d.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}


def run_step(label: str, script: str, args: list[str]) -> tuple[bool, float]:
    print(f"\n=== {label}\n    uv run {script} {' '.join(args)}".rstrip())
    start = time.time()
    if not (VAULT / script).exists():
        print(f"    MISSING: {script}")
        return False, 0.0
    result = subprocess.run(["uv", "run", script, *args], cwd=VAULT)
    return result.returncode == 0, time.time() - start


def unlisted_figures() -> list[str]:
    known = {s for _, s, _ in STEPS} | set(SKIPPED)
    return sorted(p.relative_to(VAULT).as_posix() for p in (VAULT / "figures").glob("[0-9]*/make.py")
                  if p.relative_to(VAULT).as_posix() not in known)


def main():
    sys.stdout.reconfigure(line_buffering=True)  # step headers appear before each script's own output
    before = snapshot()
    results = [(label, script, *run_step(label, script, args)) for label, script, args in STEPS]
    after = snapshot()

    print("\n" + "=" * 70 + "\nSummary\n")
    for label, script, ok, secs in results:
        print(f"  {'OK    ' if ok else 'FAILED'} {secs:5.1f} s  {script}   ({label})")
    for script, why in SKIPPED.items():
        print(f"  SKIP           {script}   ({why})")
    for script in unlisted_figures():
        print(f"  NOT IN STEPS   {script}   (add it to STEPS in tools/update_all.py to run it)")

    changed = sorted(p for p, t in after.items() if before.get(p) != t)
    print(f"\nFiles created or changed ({len(changed)}):")
    for p in changed:
        print(f"  {'new ' if p not in before else '    '}{p.relative_to(VAULT).as_posix()}")

    if not all(ok for *_, ok, _ in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
