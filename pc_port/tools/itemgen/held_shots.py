#!/usr/bin/env python3
"""Screenshots of Harry holding each weapon, for the item QA (CHECKLIST section 5).

Runs the game in a sandbox, skips the boot with PSYX_PAD_AT, gives and equips the
weapons through PSYX_CMD_AT (console commands timed from gameplay start) and,
a fixed delay after each command, saves a print of the process
it launched: the game writes its own framebuffer (PSYX_SHOT_AT), so only that
window is ever captured.

    python3 -I pc_port/tools/itemgen/held_shots.py --sandbox pc_port/build/qa-itens2 \
        --out pc_port/build/gamedata/qa/itens2/held [--steps steps.txt] [--pad SPEC]

A step is `<seconds after gameplay start>:<console command>[:<shot name>]`; the
default list cycles every gun and melee weapon. Kills only the process it started.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WINLIST = ROOT / "pc_port/build/gamedata/qa/.bin/winlist"
PAD = "8-8.3:4008,11-11.3:4008,14-14.3:4000,17-17.3:4000"
STEPS = [
    (1, "GOD 1;GIVE ALLWEAPONS", "spawn"),
    (4, "NEXTGUN", "gun1"), (8, "NEXTGUN", "gun2"), (12, "NEXTGUN", "gun3"), (16, "NEXTGUN", "gun4"),
    (20, "NEXTMELEE", "melee1"), (24, "NEXTMELEE", "melee2"), (28, "NEXTMELEE", "melee3"),
    (32, "NEXTMELEE", "melee4"), (36, "NEXTMELEE", "melee5"), (40, "NEXTMELEE", "melee6"),
    (44, "NEXTMELEE", "melee7"),
]


def window(pid):
    info = json.loads(subprocess.check_output([str(WINLIST), str(pid)], text=True))
    wins = [w for w in info if w.get("onscreen") and w.get("layer") == 0 and w.get("w", 0) > 100]
    return max(wins, key=lambda w: w["w"] * w["h"]) if wins else None


def capture(pid, dest):
    w = window(pid)
    if not w:
        return False
    subprocess.run(["screencapture", "-x", "-o", "-l%d" % w["id"], "-t", "png", str(dest)], check=True)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sandbox", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--steps")
    ap.add_argument("--pad", default=PAD)
    ap.add_argument("--delay", type=float, default=2.5, help="seconds from command to shot")
    ap.add_argument("--start", type=float, default=7.1, help="gameplay start after launch")
    a = ap.parse_args()
    steps = STEPS
    if a.steps:
        steps = []
        for line in Path(a.steps).read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                t, cmd, *name = line.split(":")
                steps.append((float(t), cmd, name[0] if name else None))
    sb, out = Path(a.sandbox).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    before = set(sb.glob("SilentHill_*.log"))
    for old in sb.glob("shot_*.bmp"):
        old.unlink()
    # The game saves its own framebuffer (PSYX_SHOT_AT, SDL ticks): the log is
    # flushed too late to time window captures from it. Gameplay starts at a
    # stable --start seconds after launch with the default pad spec.
    at = [a.start + t + a.delay for t, _, _ in steps]
    env = dict(os.environ, PSYX_PAD_AT=a.pad, PSYX_SHOT_AT=",".join("%.2f" % x for x in at),
               PSYX_CMD_AT=",".join("g%g:%s" % (t, c) for t, c, _ in steps))
    proc = subprocess.Popen([str(sb / "SilentHillPC"), "-skiptogame"], cwd=sb, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        proc.wait(timeout=max(at) + 4)
    except subprocess.TimeoutExpired:
        pass
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
    new = sorted(set(sb.glob("SilentHill_*.log")) - before)
    if new:
        text = new[-1].read_text(errors="replace")
        (out / "game.log").write_text(text)
        first = re.search(r"\[CMD_AT\] ([\d.]+)s:", text)
        if first:
            print("gameplay start %.1fs (assumed %.1fs)" % (float(first.group(1)) - steps[0][0], a.start))
    ok = 0
    for (t, cmd, name), x in zip(steps, at):
        src = sb / ("shot_%ld.bmp" % int(x * 1000.0 + 0.5))
        dest = out / ("%02d_%s.png" % (steps.index((t, cmd, name)), name or "step"))
        if src.exists():
            subprocess.run(["sips", "-f", "vertical", "-s", "format", "png", str(src), "--out", str(dest)],
                           check=True, stdout=subprocess.DEVNULL)
            src.unlink()
            ok += 1
        else:
            print("sem print:", dest.name)
    print("rc=%s shots=%d/%d" % (proc.returncode, ok, len(steps)))

if __name__ == "__main__":
    sys.exit(main())
