#!/usr/bin/env python3
"""Tour automatizado dos 45 mapas do port PC de Silent Hill (macOS).

Para cada mapa sobe o jogo num sandbox com `map = <mapa>` no config, aciona o pad
por PSYX_PAD_AT (pular cena e andar), captura prints SÓ da janela do processo
lançado aqui (CGWindowID filtrado por PID, `screencapture -l`) e extrai do log
fps, linhas [WORLDMESH], erros e memória (RSS). Gera results.json, report.md e
contact sheets por grupo de mapas.

Subcomandos:
  run    tour (padrão)         tour.py run --binary build/SilentHillPC
  soak   caminhada longa       tour.py soak --maps map2_s00,map2_s02,map5_s01 --secs 120
  sheets contact sheets        tour.py sheets --out <dir da rodada>
  report tabela markdown       tour.py report --out <dir da rodada>

Regras: nunca compila, nunca toca no config.cfg do usuário (copia para o sandbox),
nunca mata processo que não seja o lançado aqui, nunca roda dois jogos juntos.
"""
import argparse
import atexit
import datetime
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PC_PORT = HERE.parents[1]
REPO = PC_PORT.parent
DEFAULT_BUILD = PC_PORT / "build"
QA_ROOT = DEFAULT_BUILD / "gamedata" / "qa"
BIN_DIR = QA_ROOT / ".bin"
WINLIST_SRC = HERE / "winlist.swift"
COVERAGE_JSON = PC_PORT / "tools" / "texgen" / "coverage.json"

MAPS = [
    "map0_s00", "map0_s01", "map0_s02",
    "map1_s00", "map1_s01", "map1_s02", "map1_s03", "map1_s04", "map1_s05", "map1_s06",
    "map2_s00", "map2_s01", "map2_s02", "map2_s03", "map2_s04",
    "map3_s00", "map3_s01", "map3_s02", "map3_s03", "map3_s04", "map3_s05", "map3_s06",
    "map4_s00", "map4_s01", "map4_s02", "map4_s03", "map4_s04", "map4_s05", "map4_s06",
    "map5_s00", "map5_s01", "map5_s02", "map5_s03",
    "map6_s00", "map6_s01", "map6_s02", "map6_s03", "map6_s04", "map6_s05",
    "map7_s00", "map7_s01", "map7_s02", "map7_s03",
]

# Nomes da lista comentada em config.cfg (upstream decomp).
AREA = {
    "map0_s00": "Old Silent Hill - intro", "map0_s01": "Old Silent Hill - café",
    "map0_s02": "Old Silent Hill - áreas bônus",
    "map1_s00": "Escola - 1F, pátio, porão", "map1_s01": "Escola - 2F",
    "map1_s02": "Escola Otherworld - 1F e pátio", "map1_s03": "Escola Otherworld - 2F e telhado",
    "map1_s04": "(não usado)", "map1_s05": "Escola - chefe (Split Head)",
    "map1_s06": "Escola - 1F e porão pós-chefe",
    "map2_s00": "Old Silent Hill - ruas", "map2_s01": "Igreja",
    "map2_s02": "Central Silent Hill - ruas", "map2_s03": "(não usado)",
    "map2_s04": "Delegacia (Central SH)",
    "map3_s00": "Hospital - até Kaufmann", "map3_s01": "Hospital - 1F e porão pós-Kaufmann",
    "map3_s02": "Hospital - cena da loja de antiguidades", "map3_s03": "Hospital Otherworld - 3F e 2F",
    "map3_s04": "Hospital Otherworld - 1F", "map3_s05": "Hospital Otherworld - porão",
    "map3_s06": "Hospital - 1F pós-Otherworld",
    "map4_s00": "(não usado)", "map4_s01": "Green Lion Antiques (normal + Otherworld)",
    "map4_s02": "Central SH Otherworld - ruas", "map4_s03": "Shopping e chefe",
    "map4_s04": "Hospital - 1F (cena da Lisa)", "map4_s05": "Central SH Otherworld - chefe Floatstinger",
    "map4_s06": "(não usado)",
    "map5_s00": "Esgoto - níveis baixo e alto", "map5_s01": "Resort Area",
    "map5_s02": "Annie's Bar e Indian Runner", "map5_s03": "Norman's Motel",
    "map6_s00": "Resort Area Otherworld", "map6_s01": "Barco no píer", "map6_s02": "Píer e farol",
    "map6_s03": "Esgoto até o parque", "map6_s04": "Parque - chefe Cybil, rapto da Alessa",
    "map6_s05": "(não usado)",
    "map7_s00": "Nowhere - hospital 1F, cena da Lisa", "map7_s01": "Nowhere",
    "map7_s02": "Nowhere - Alessa × Dahlia", "map7_s03": "Nowhere - chefe final",
}

# Máscaras no espaço do PsyX_Pad_BuildKbWord (= bits do pad PSX digital):
# 0010 cima, 0020 direita, 0040 baixo, 0080 esquerda, 4000 cross, 2000 circle,
# 1000 TRIANGLE (não é "cima"), 8000 square, 0008 start, 0001 select.
UP, RIGHT, DOWN, LEFT = 0x10, 0x20, 0x40, 0x80
CROSS, CIRCLE, TRIANGLE, SQUARE, START, SELECT = 0x4000, 0x2000, 0x1000, 0x8000, 0x8, 0x1

ERR_RE = re.compile(r"error|reject|fail|cannot|can't|could not|crash|assert|segfault|missing|not found|"
                    r"unsupported|invalid|overflow|slow upload|exception|abort", re.I)


def log(msg):
    print(f"[tour {time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- pad
def pad_spec(boot_end=24.0, total=75.0, profile="walk"):
    """String PSYX_PAD_AT.
    Boot: pares Start+X em 6, 10, 14 e 18 s. O Start pula a cena em tempo real (ou, onde
    não há cena, abre o PAUSE) e o X, 1,2 s depois, fecha o pause (CONTINUE) / avança
    legenda. Depois X a cada 2,5 s até boot_end. Walk: cima (0010) em trechos de 7 s com
    curvas alternadas à esquerda/direita. 'none' = nenhuma entrada; 'boot' = só o boot.
    ATENÇÃO: 1000 é TRIÂNGULO = abre o MAPA, não "cima"."""
    if profile == "none":
        return ""
    seg = []

    def add(a, b, m):
        seg.append(f"{a:.2f}-{b:.2f}:{m:x}")

    for t0 in (6.0, 10.0, 14.0, 18.0):
        add(t0, t0 + 0.25, START)
        add(t0 + 1.2, t0 + 1.45, CROSS)
    t = 21.0
    while t < boot_end:
        add(t, t + 0.25, CROSS)
        t += 2.5
    if profile == "boot":
        return ",".join(seg)
    t = boot_end + 1.0
    turn = LEFT
    base = UP | (SQUARE if profile == "run" else 0)
    while t < total:
        add(t, min(t + 7.0, total), base)
        t += 7.0
        if t >= total:
            break
        add(t, min(t + 1.6, total), base | turn)
        t += 1.6
        turn = RIGHT if turn == LEFT else LEFT
    return ",".join(seg)


# ---------------------------------------------------------------- sandbox / processo
def ensure_winlist():
    exe = BIN_DIR / "winlist"
    if not exe.exists() or exe.stat().st_mtime < WINLIST_SRC.stat().st_mtime:
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["swiftc", "-O", str(WINLIST_SRC), "-o", str(exe)], check=True)
    return exe


SKIP_LINK = re.compile(r"^(qa-.*|engine-qa|config\.cfg|SilentHill_.*\.log|.*\.png|.*\.bmp|run\.out|\.DS_Store)$")


def make_sandbox(binary: Path, label: str, config: Path | None):
    """build/qa-tour-<label>/: symlinks para tudo que o binário precisa. O diretório do
    binário tem prioridade; o que faltar (gamedata, dylibs) vem de pc_port/build."""
    bdir = binary.parent
    sb = DEFAULT_BUILD / f"qa-tour-{label}"
    sb.mkdir(parents=True, exist_ok=True)
    for old in sb.iterdir():
        if old.is_symlink():
            old.unlink()
    for src_dir in (bdir, DEFAULT_BUILD):
        for ent in src_dir.iterdir():
            if SKIP_LINK.match(ent.name) or ent.name.startswith("qa-"):
                continue
            dst = sb / ent.name
            if not (dst.exists() or dst.is_symlink()):
                dst.symlink_to(ent.resolve())
    exe = sb / "SilentHillPC"
    if exe.is_symlink() or exe.exists():
        exe.unlink()
    exe.symlink_to(binary.resolve())
    cfg_src = config or (bdir / "config.cfg" if (bdir / "config.cfg").exists() else DEFAULT_BUILD / "config.cfg")
    return sb, cfg_src


def write_config(sb: Path, cfg_src: Path, mapname: str, extra: dict | None = None):
    txt = cfg_src.read_bytes().decode("latin-1")
    kv = {"map": mapname}
    kv.update(extra or {})
    for k, v in kv.items():
        pat = re.compile(rf"^{re.escape(k)}\s*=.*$", re.M)
        if pat.search(txt):
            txt = pat.sub(f"{k} = {v}", txt, count=1)
        else:
            txt += f"\n{k} = {v}\n"
    (sb / "config.cfg").write_bytes(txt.encode("latin-1"))


_children: list = []


def _reap():
    for p in _children:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()


atexit.register(_reap)
for _s in (signal.SIGINT, signal.SIGTERM):
    signal.signal(_s, lambda *_: sys.exit(130))


def rss_mb(pid):
    r = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True)
    try:
        return int(r.stdout.strip()) / 1024.0
    except ValueError:
        return None


def other_games(own_pid):
    r = subprocess.run(["pgrep", "-x", "SilentHillPC"], capture_output=True, text=True)
    return len([p for p in r.stdout.split() if p and int(p) != own_pid])


def footprint_mb(pid):
    """Memória física real (inclui páginas comprimidas/swap); o RSS do macOS despenca sob pressão de memória."""
    try:
        r = subprocess.run(["footprint", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        return None
    m = re.search(r"Footprint:\s+([\d.]+)\s*(KB|MB|GB)", r.stdout)
    if not m:
        return None
    return float(m.group(1)) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[m.group(2)]


def game_window(winlist: Path, pid):
    r = subprocess.run([str(winlist), str(pid)], capture_output=True, text=True)
    try:
        wins = json.loads(r.stdout or "[]")
    except json.JSONDecodeError:
        return None
    wins = [w for w in wins if w["onscreen"] and w["w"] > 200 and w["h"] > 150]
    return max(wins, key=lambda w: w["w"] * w["h"]) if wins else None


def capture(winlist: Path, pid, dest: Path):
    w = game_window(winlist, pid)
    if not w:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["screencapture", "-x", "-o", f"-l{w['id']}", "-t", "png", str(dest)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not dest.exists() or dest.stat().st_size < 1000:
        return None
    try:
        from PIL import Image
        im = Image.open(dest)
        # a captura inclui a barra de título (~32 px): corta para ficar só com o quadro do jogo
        extra = im.height - round(im.width * 9 / 16)
        if 8 <= extra <= 80 and im.width / im.height > 1.6:
            im.crop((0, extra, im.width, im.height)).save(dest)
    except Exception:
        pass
    return {"file": dest.name, "win": [w["w"], w["h"]]}


def black_or_frozen(png: Path):
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None
    im = Image.open(png).convert("L").resize((96, 54))
    st = ImageStat.Stat(im)
    return {"mean": round(st.mean[0], 1), "std": round(st.stddev[0], 1)}


# ---------------------------------------------------------------- log
def newest_log(sb: Path, before: set):
    new = [p for p in sb.glob("SilentHill_*.log") if p.name not in before]
    return max(new, key=lambda p: p.stat().st_mtime) if new else None


PERF_RE = re.compile(r"\[PERF\] avg=([\d.]+)ms \(([\d.]+) fps\) worst=(\d+)ms vblanks/frame=([\d.]+) over (\d+) frames")
WM_STAT_RE = re.compile(r"\[WORLDMESH\] (\d+) emits, (\d+) draws, (\d+) tris.*?(\d+) resident, (\d+) textures for (\d+) maps")
SLOW_RE = re.compile(r"\[SLOWFRAME\] total=(\d+)ms")


def parse_log(path: Path):
    res = {"log": path.name if path else None}
    if not path:
        return res
    text = path.read_bytes().decode("latin-1")
    lines = text.splitlines()
    perf = [(float(m[1]), float(m[2]), int(m[3]), float(m[4]), int(m[5])) for m in map(PERF_RE.search, lines) if m]
    res["perf_lines"] = len(perf)
    if perf:
        frames = sum(p[4] for p in perf)
        res["frames"] = frames
        res["ms_avg"] = round(sum(p[0] * p[4] for p in perf) / frames, 1)
        res["fps_avg"] = round(1000.0 / res["ms_avg"], 1)
        res["worst_ms"] = max(p[2] for p in perf)
        res["fps_min_window"] = round(min(p[1] for p in perf), 1)
        steady = perf[1:] or perf
        res["worst_ms_steady"] = max(p[2] for p in steady)
        res["vblanks"] = round(statistics.mean(p[3] for p in perf), 2)
    slows = [int(m[1]) for m in map(SLOW_RE.search, lines) if m]
    res["fmv_played"] = sum(1 for l in lines if "[FMV]" in l and "playback complete" in l)
    res["slowframes"] = len(slows)
    res["slowframe_max_ms"] = max(slows) if slows else 0
    wm = [tuple(map(int, m.groups())) for m in map(WM_STAT_RE.search, lines) if m]
    res["wm"] = {
        "stat_lines": len(wm),
        "resident_max": max((w[3] for w in wm), default=0),
        "resident_last": wm[-1][3] if wm else 0,
        "textures_max": max((w[4] for w in wm), default=0),
        "tris_max": max((w[2] for w in wm), default=0),
        "decoded": len({m.group(1) for l in lines if (m := re.search(r"\[WORLDMESH\] decoded (\w+):", l))}),
        "active": sorted({m.group(1) for l in lines if (m := re.search(r"\[WORLDMESH\] active BG/(\w+):", l))}),
        "evicts": sum(1 for l in lines if "[WORLDMESH] evict" in l),
    }
    res["wm"]["active_n"] = len(res["wm"]["active"])
    del res["wm"]["active"]
    errs = {}
    for l in lines:
        if ERR_RE.search(l) and "[PERF]" not in l:
            key = re.sub(r"\d+", "#", l.strip())[:160]
            e = errs.setdefault(key, [0, l.strip()[:200]])
            e[0] += 1
    res["errors"] = sorted(([c, s] for c, s in errs.values()), reverse=True)[:12]
    res["error_lines"] = sum(c for c, _ in errs.values())
    res["worldmesh_rejects"] = sum(1 for l in lines if "[WORLDMESH]" in l and re.search(r"reject|fail|slow upload", l, re.I))
    res["loaded_hint"] = next((l.strip()[:120] for l in lines if re.search(r"map[0-7]_s0\d", l) and "config" not in l.lower()), None)
    return res


# ---------------------------------------------------------------- execução de um mapa
def run_map(a, mapname, sb, cfg_src, winlist, outdir, secs, shot_times, profile, tag=""):
    mdir = outdir / (mapname + tag)
    mdir.mkdir(parents=True, exist_ok=True)
    write_config(sb, cfg_src, mapname, dict(kv.split('=', 1) for kv in (a.set or [])))
    env = dict(os.environ)
    env["PSYX_PAD_AT"] = a.pad_spec if a.pad_spec is not None else pad_spec(a.boot, secs, profile)
    before = {p.name for p in sb.glob("SilentHill_*.log")}
    out = (mdir / "stdout.txt").open("wb")
    t0 = time.time()
    proc = subprocess.Popen([str(sb / "SilentHillPC"), "-skiptogame"], cwd=sb, env=env, stdout=out, stderr=subprocess.STDOUT)
    _children.append(proc)
    pid = proc.pid
    rec = {"map": mapname, "area": AREA.get(mapname, "?"), "pid": pid, "profile": profile,
           "pad": env["PSYX_PAD_AT"], "shots": [], "rss": [], "status": "ok", "others_max": 0}
    pending = list(shot_times)
    first_win = None
    while True:
        t = time.time() - t0
        if proc.poll() is not None:
            rec["status"] = f"saiu cedo (rc={proc.returncode}) em {t:.0f}s"
            break
        if t >= secs:
            break
        r = rss_mb(pid)
        if r:
            rec["rss"].append([round(t, 1), round(r)])
        if int(t) % 5 == 0:
            fp = footprint_mb(pid)
            if fp:
                rec.setdefault("fp", []).append([round(t, 1), round(fp)])
            rec["others_max"] = max(rec.get("others_max", 0), other_games(pid))
        if first_win is None and game_window(winlist, pid):
            first_win = round(t, 1)
        while pending and t >= pending[0]:
            n = len(rec["shots"]) + 1
            shot = capture(winlist, pid, mdir / f"shot{n}_t{int(pending[0])}.png")
            pending.pop(0)
            if shot:
                shot["t"] = round(t, 1)
                shot["stat"] = black_or_frozen(mdir / shot["file"])
                rec["shots"].append(shot)
            else:
                rec["shots"].append({"file": None, "t": round(t, 1)})
        time.sleep(1.0)
    rec["window_at"] = first_win
    rec["secs_run"] = round(time.time() - t0, 1)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    out.close()
    time.sleep(0.5)
    lg = newest_log(sb, before)
    if lg:
        shutil.copy2(lg, mdir / lg.name)
    rec.update(parse_log(lg))
    if first_win is None and rec["status"] == "ok":
        rec["status"] = "sem janela"
    elif rec["status"] == "ok" and not rec.get("perf_lines"):
        rec["status"] = "sem quadros no log"
    elif rec["status"] == "ok" and any(s.get("stat") and s["stat"]["std"] < 3 for s in rec["shots"] if s.get("file")):
        rec["status"] = "ok (print preto/uniforme)"
    if rec["status"] == "ok" and rec.get("fmv_played"):
        rec["status"] = "ok (tocou FMV)"
    rec["rss_max_mb"] = max((x[1] for x in rec["rss"]), default=None)
    rec["fp_max_mb"] = max((x[1] for x in rec.get("fp", [])), default=None)
    (mdir / "result.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    return rec


def parse_maps(spec):
    if not spec or spec == "all":
        return list(MAPS)
    out = []
    for part in spec.split(","):
        part = part.strip()
        if re.fullmatch(r"map\d", part):
            out += [m for m in MAPS if m.startswith(part + "_")]
        elif part in MAPS:
            out.append(part)
        else:
            sys.exit(f"mapa desconhecido: {part}")
    return out


def setup(a):
    binary = Path(a.binary).resolve()
    if not binary.exists():
        sys.exit(f"binário não existe: {binary}")
    label = a.label or re.sub(r"\W+", "-", binary.parent.name)
    winlist = ensure_winlist()
    sb, cfg_src = make_sandbox(binary, label, Path(a.config).resolve() if a.config else None)
    return binary, label, winlist, sb, cfg_src


def cmd_run(a):
    binary, label, winlist, sb, cfg_src = setup(a)
    stamp = a.stamp or datetime.datetime.now().strftime("%Y%m%d_%H%M")
    outdir = Path(a.out).resolve() if a.out else QA_ROOT / "tour" / f"{stamp}_{label}"
    outdir.mkdir(parents=True, exist_ok=True)
    maps = parse_maps(a.maps)
    shot_times = [float(x) for x in a.shots_at.split(",")] if a.shots_at else \
        [(a.boot - 4) + i * (a.secs - 5 - (a.boot - 4)) / max(a.shots - 1, 1) for i in range(a.shots)]
    log(f"binário={binary} sandbox={sb} config={cfg_src} saída={outdir}")
    log(f"{len(maps)} mapas, {a.secs}s cada, prints em {[int(s) for s in shot_times]}")
    all_res = []
    rfile = outdir / "results.json"
    if rfile.exists() and a.resume:
        all_res = json.loads(rfile.read_text())["maps"]
    done = {r["map"] for r in all_res}
    for m in maps:
        if m in done:
            continue
        log(f"=== {m} ({AREA.get(m)})")
        r = run_map(a, m, sb, cfg_src, winlist, outdir, a.secs, shot_times, a.profile or "walk")
        log(f"    {r['status']} | fps={r.get('fps_avg')} worst={r.get('worst_ms')}ms | resident={r.get('wm', {}).get('resident_max')} "
            f"| rss={r.get('rss_max_mb')}MB | err={r.get('error_lines')} | prints={sum(1 for s in r['shots'] if s.get('file'))}")
        all_res.append(r)
        rfile.write_text(json.dumps({"binary": str(binary), "config": str(cfg_src), "label": label,
                                     "date": stamp, "secs": a.secs, "maps": all_res}, indent=1, ensure_ascii=False))
    make_sheets(outdir)
    write_report(outdir)
    log(f"pronto: {outdir}/report.md")


# ---------------------------------------------------------------- soak (seção 10)
def lin_slope(pts):
    n = len(pts)
    if n < 3:
        return None
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    den = sum((p[0] - mx) ** 2 for p in pts)
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / den if den else None


def cmd_soak(a):
    binary, label, winlist, sb, cfg_src = setup(a)
    stamp = a.stamp or datetime.datetime.now().strftime("%Y%m%d_%H%M")
    outdir = Path(a.out).resolve() if a.out else QA_ROOT / "soak" / f"{stamp}_{label}"
    outdir.mkdir(parents=True, exist_ok=True)
    res = []
    for m in parse_maps(a.maps):
        log(f"=== soak {m} {a.secs}s")
        shots = [a.boot + 6, a.secs * 0.5, a.secs - 4]
        r = run_map(a, m, sb, cfg_src, winlist, outdir, a.secs, shots, a.profile or "run", tag="")
        # série do residente ao longo do tempo: ordem das linhas de estatística do log
        lgp = outdir / m / (r.get("log") or "x")
        series = []
        if lgp.exists():
            for l in lgp.read_bytes().decode("latin-1").splitlines():
                mm = WM_STAT_RE.search(l)
                if mm:
                    series.append([int(mm[4]), int(mm[5]), int(mm[6])])
        r["wm_series"] = series
        pts = [(t, v) for t, v in (r.get("fp") or r["rss"]) if t > a.warmup]
        sl = lin_slope(pts)
        r["rss_slope_mb_per_min"] = round(sl * 60, 1) if sl is not None else None
        r["rss_first_mb"] = pts[0][1] if pts else None
        r["rss_last_mb"] = pts[-1][1] if pts else None
        (outdir / m / "result.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
        res.append(r)
        log(f"    footprint max={r.get('fp_max_mb')}MB rss max={r['rss_max_mb']}MB slope={r['rss_slope_mb_per_min']}MB/min resident_max={r['wm']['resident_max']} "
            f"decoded={r['wm']['decoded']} fps={r.get('fps_avg')}")
        (outdir / "soak.json").write_text(json.dumps({"binary": str(binary), "maps": res}, indent=1, ensure_ascii=False))
    lines = ["| mapa | footprint pico (MB) | RSS pico (MB) | footprint após aquecimento, início→fim (MB) | tendência (MB/min) | residentes pico | chunks decodificados | evicts | fps | pior quadro | suspeita |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        sl = r["rss_slope_mb_per_min"]
        susp = "crescimento contínuo (checar)" if (sl or 0) > 60 else ("sobe levemente" if (sl or 0) > 20 else "estável")
        lines.append(f"| {r['map']} | {r.get('fp_max_mb')} | {r['rss_max_mb']} | {r['rss_first_mb']}→{r['rss_last_mb']} | {r['rss_slope_mb_per_min']} | "
                     f"{r['wm']['resident_max']} | {r['wm']['decoded']} | {r['wm']['evicts']} | {r.get('fps_avg')} | {r.get('worst_ms')}ms | {susp} |")
    (outdir / "soak.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


# ---------------------------------------------------------------- contact sheets
def make_sheets(outdir: Path):
    from PIL import Image, ImageDraw, ImageFont
    rf = outdir / "results.json"
    if not rf.exists():
        return
    maps = json.loads(rf.read_text())["maps"]
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
    except OSError:
        font = ImageFont.load_default()
    groups = {}
    for r in maps:
        groups.setdefault(r["map"][:4], []).append(r)
    tw, th = 480, 270
    sheets = outdir / "sheets"
    sheets.mkdir(exist_ok=True)
    for g, rs in sorted(groups.items()):
        cols = 4
        W = cols * tw + 190
        H = len(rs) * (th + 4)
        sheet = Image.new("RGB", (W, H), (24, 24, 24))
        d = ImageDraw.Draw(sheet)
        for row, r in enumerate(rs):
            y = row * (th + 4)
            d.text((6, y + 6), r["map"], fill=(255, 255, 255), font=font)
            d.text((6, y + 28), (r.get("area") or "")[:24], fill=(200, 200, 120), font=font)
            d.text((6, y + 50), f"{r.get('fps_avg', '-')} fps", fill=(160, 220, 160), font=font)
            d.text((6, y + 72), r["status"][:24], fill=(230, 140, 140) if r["status"] != "ok" else (160, 160, 160), font=font)
            shots = [s for s in r["shots"] if s.get("file")]
            for c in range(cols):
                if c < len(shots):
                    p = outdir / r["map"] / shots[c]["file"]
                    try:
                        im = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
                        sheet.paste(im, (190 + c * tw, y))
                    except Exception:
                        pass
        sheet.save(sheets / f"sheet_{g}.jpg", quality=88)
    log(f"contact sheets em {sheets}")


# ---------------------------------------------------------------- relatório
_COV = None


def coverage_for(outdir: Path, r):
    """% da área (m²) com textura nova, ponderada pelos chunks GLB que o log mostrou como
    decodificados neste mapa (coverage.json é por chunk, não por mapa). None sem coverage.json.
    Chunks que o motor desenha em stock (sem GLB) não aparecem no log e ficam fora da conta."""
    global _COV
    if _COV is None:
        try:
            _COV = json.loads(COVERAGE_JSON.read_text()).get("chunks", {}) if COVERAGE_JSON.exists() else {}
        except Exception:
            _COV = {}
    if not _COV:
        return None
    lg = outdir / r["map"] / (r.get("log") or "x")
    if not lg.exists():
        return None
    names = {m.group(1) for l in lg.read_bytes().decode("latin-1").splitlines()
             if (m := re.search(r"\[WORLDMESH\] decoded (\w+):", l))}
    rows = [_COV[n] for n in names if n in _COV and _COV[n].get("area_m2")]
    area = sum(c["area_m2"] * 1 for c in rows)
    if not area:
        return None
    # o agente TEXTURAS regenera GLBs a qualquer hora: se algum GLB do mapa é mais novo que a
    # execução, o print mostra a textura ANTIGA e coverage.json já descreve a nova.
    m = re.search(r"SilentHill_(\d{8})_(\d{6})", r.get("log") or "")
    started = time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")) if m else None
    bg = DEFAULT_BUILD / "gamedata" / "load" / "BG"
    stale = bool(started) and any((bg / f"{n}.glb").exists() and (bg / f"{n}.glb").stat().st_mtime > started for n in names)
    r["tex_cov_stale"] = stale
    return round(sum(c["area_m2"] * c["pct_new"] for c in rows) / area, 1)


def write_report(outdir: Path):
    rf = outdir / "results.json"
    d = json.loads(rf.read_text())
    L = [f"# Tour dos mapas — {d['label']} ({d['date']})", "",
         f"Binário: `{d['binary']}`  \nConfig-base: `{d['config']}`  \nTempo por mapa: {d['secs']} s.", "",
         "| mapa | área | status | fps médio | pior quadro (estável) | residentes | texturas | RSS pico | erros | outros jogos | cobertura tex. | prints |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in d["maps"]:
        wm = r.get("wm", {})
        cov = coverage_for(outdir, r)
        if cov is not None:
            r["tex_cov_pct"] = cov
        shots = [s["file"] for s in r["shots"] if s.get("file")]
        L.append(f"| {r['map']} | {r.get('area')} | {r['status']} | {r.get('fps_avg', '-')} | "
                 f"{r.get('worst_ms', '-')} ms ({r.get('worst_ms_steady', '-')}) | {wm.get('resident_max', '-')} | {wm.get('textures_max', '-')} | "
                 f"{r.get('rss_max_mb', '-')} MB | {r.get('error_lines', '-')} | {r.get('others_max', '-')} | {(str(cov) + '%' + (' (GLB novo, print antigo)' if r.get('tex_cov_stale') else '')) if cov is not None else '⬜'} | "
                 f"`{r['map']}/{shots[0] if shots else '-'}` (+{max(len(shots) - 1, 0)}) |")
    L += ["", "## Erros/avisos por mapa (amostra)", ""]
    for r in d["maps"]:
        if r.get("errors"):
            L.append(f"- **{r['map']}** ({r['error_lines']} linhas): " + "; ".join(f"{c}× `{s[:110]}`" for c, s in r["errors"][:3]))
    rf.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    (outdir / "report.md").write_text("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "soak", "sheets", "report"])
    ap.add_argument("--binary", default=str(DEFAULT_BUILD / "SilentHillPC"), help="caminho do SilentHillPC (qualquer build)")
    ap.add_argument("--config", help="config base (padrão: config.cfg do diretório do binário, senão build/config.cfg)")
    ap.add_argument("--label", help="nome do sandbox/saída (padrão: nome do diretório do binário)")
    ap.add_argument("--maps", default="all", help="all | map2 | map2_s00,map5_s01")
    ap.add_argument("--secs", type=float, default=75.0, help="duração por mapa")
    ap.add_argument("--boot", type=float, default=24.0, help="até quando apertar X para pular cena/legenda")
    ap.add_argument("--shots", type=int, default=4)
    ap.add_argument("--shots-at", help="segundos dos prints, ex.: 10,20,30")
    ap.add_argument("--profile", choices=["walk", "run", "boot", "none"], default=None, help="entrada do pad (run = andar segurando Quadrado/correr; padrão: walk no tour, run no soak)")
    ap.add_argument("--pad-spec", help="PSYX_PAD_AT literal (substitui o perfil), ex.: 8-8.3:4008,28-45:10")
    ap.add_argument("--set", action="append", metavar="CHAVE=VALOR", help="sobrescreve chave do config só no sandbox (repetível)")
    ap.add_argument("--warmup", type=float, default=60.0, help="soak: ignora os primeiros s na tendência de RSS")
    ap.add_argument("--out", help="pasta de saída")
    ap.add_argument("--stamp", help="sufixo de data da pasta de saída")
    ap.add_argument("--resume", action="store_true", help="run: pula mapas já presentes em results.json")
    a = ap.parse_args()
    if a.cmd == "run":
        cmd_run(a)
    elif a.cmd == "soak":
        if a.secs == 75.0:
            a.secs = 120.0
        cmd_soak(a)
    elif a.cmd == "sheets":
        make_sheets(Path(a.out))
    elif a.cmd == "report":
        write_report(Path(a.out))


if __name__ == "__main__":
    main()
