#!/usr/bin/env python3
"""
hud/shoot.py - lança o jogo num sandbox, aplica overrides de config, aciona o pad/console por relógio
(PSYX_PAD_AT / PSYX_CMD_AT) e tira prints SÓ da janela do processo lançado (CGWindowID por PID).

  python3 tools/hud/shoot.py --sandbox build/qa-hud2 --out build/gamedata/qa/hud2/ctl \
      --shots 20,24,28 --secs 32 --cfg language=ja --cfg width=1920 \
      --pad "8-8.3:0008,11-11.3:4008" --cmd "12:GOD 1" [--args -skiptogame]

Só mata o PID que ele mesmo criou. O sandbox segue a receita de tools/CHECKLIST.md.
"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "qa"))
import tour  # noqa: E402  (ensure_winlist, capture)


def apply_cfg(cfg: Path, overrides):
    raw = cfg.read_bytes().decode("latin-1")
    for kv in overrides:
        key, _, val = kv.partition("=")
        pat = re.compile(r"^" + re.escape(key) + r"\s*=.*$", re.M)
        if pat.search(raw):
            raw = pat.sub(lambda m: "%s = %s" % (key, val), raw, count=1)
        else:
            raw += "\n%s = %s\n" % (key, val)
    cfg.write_bytes(raw.encode("latin-1"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sandbox", required=True)
    ap.add_argument("--out", required=True, help="prefixo dos PNG (pasta/nome)")
    ap.add_argument("--shots", required=True, help="segundos, separados por vírgula")
    ap.add_argument("--secs", type=float, default=0, help="duração total (padrão: último print + 2 s)")
    ap.add_argument("--cfg", action="append", default=[], help="chave=valor aplicado ao config do sandbox")
    ap.add_argument("--base-cfg", default=None, help="config de partida (padrão: build/config.cfg)")
    ap.add_argument("--pad", default="")
    ap.add_argument("--cmd", default="")
    ap.add_argument("--args", nargs=argparse.REMAINDER, default=[])
    a = ap.parse_args()

    sb = Path(a.sandbox).resolve()
    base = Path(a.base_cfg) if a.base_cfg else sb.parent / "config.cfg"
    shutil.copyfile(base, sb / "config.cfg")
    apply_cfg(sb / "config.cfg", a.cfg)

    shots = sorted(float(x) for x in a.shots.split(","))
    secs = a.secs or (shots[-1] + 2)
    winlist = tour.ensure_winlist()
    env = dict(os.environ)
    if a.pad:
        env["PSYX_PAD_AT"] = a.pad
    if a.cmd:
        env["PSYX_CMD_AT"] = a.cmd
    before = set(p.name for p in sb.glob("SilentHill_*.log"))
    proc = subprocess.Popen(["./SilentHillPC"] + a.args, cwd=sb, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    out = Path(a.out)
    got = []
    try:
        pending = list(shots)
        while time.time() - t0 < secs and proc.poll() is None:
            now = time.time() - t0
            if pending and now >= pending[0]:
                t = pending.pop(0)
                r = tour.capture(winlist, proc.pid, Path("%s_t%g.png" % (out, t)))
                got.append((t, r["win"] if r else None))
            time.sleep(0.2)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
    new = sorted(p for p in sb.glob("SilentHill_*.log") if p.name not in before)
    print("pid", proc.pid, "shots", got, "log", new[-1].name if new else None)


if __name__ == "__main__":
    main()
