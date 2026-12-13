#!/usr/bin/env python3
"""Catalog every non-player character of SH1: chara ID, model/anim/texture
files, maps that load it, spawn counts, skeleton (from the disc's ILM + ANM)
and animation tables.

    python3 -I catalog.py DISC.bin OUT.md [--json OUT.json]

Reads the decomp sources (chara_data_info.c, map headers, chara_spawns.h,
characters/*.c) and the ILM/ANM files straight from the disc image through
sh_disc.py into a fresh scratch dir. Writes nothing else.
"""

import argparse
import importlib.util
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
TOOLS = os.path.normpath(os.path.join(HERE, ".."))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ilm_obj = _load("sh_ilm_obj", os.path.join(TOOLS, "ilm_obj.py"))
sh_disc = _load("sh_sh_disc", os.path.join(TOOLS, "sh_disc.py"))


def chara_table():
    src = open(os.path.join(ROOT, "src/bodyprog/sys/chara_data_info.c"), encoding="latin-1").read()
    rows = []
    for m in re.finditer(r"/\* (\w+)\s*\*/ \{\s*([^,]+),\s*([^,]+),\s*([^,]+),", src):
        name, anm, ilm, tim = (s.strip() for s in m.groups())
        rows.append({"chara": name, "anim": anm, "model": ilm, "texture": tim})
    for i, r in enumerate(rows):
        r["id"] = i
    return rows


def file_of(sym):
    m = re.match(r"FILE_(ANIM|CHARA)_(\w+)_(ANM|ILM|TIM)$", sym)
    if not m:
        return None
    return "%s/%s.%s" % (m.group(1), m.group(2), m.group(3))


def enum_ids():
    src = open(os.path.join(ROOT, "include/bodyprog/chara/chara.h"), encoding="latin-1").read()
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"Chara_(\w+)\s*=\s*(\d+)", src)}


def map_usage(ids):
    use = {}
    mapsdir = os.path.join(ROOT, "src/maps")
    for mp in sorted(os.listdir(mapsdir)):
        hdr = os.path.join(mapsdir, mp, mp + "_header.c")
        if not os.path.isfile(hdr):
            continue
        s = open(hdr, encoding="latin-1").read()
        funcs = {}
        m = re.search(r"\.charaUpdateFuncs\s*=\s*\{(.*?)\}", s, re.S)
        if m:
            for i, f in enumerate(x.strip() for x in m.group(1).split(",")):
                if f and f != "NULL":
                    funcs[i] = f
        groups = []
        m = re.search(r"\.charaGroupIds\s*=\s*\{([^}]*)\}", s)
        if m:
            groups = [g.strip().replace("Chara_", "") for g in m.group(1).split(",") if g.strip()]
        spawns = {}
        sp = os.path.join(mapsdir, mp, "chara_spawns.h")
        if os.path.isfile(sp):
            cur = None
            for line in open(sp, encoding="latin-1"):
                h = re.match(r"\s*// Chara_(\w+)", line)
                if h:
                    cur = h.group(1)
                    continue
                if cur and re.match(r"\s*\{ Q12", line):
                    spawns[cur] = spawns.get(cur, 0) + 1
        for cid, fn in funcs.items():
            use.setdefault(cid, []).append({"map": mp, "update": fn,
                                            "group": None, "spawns": 0})
        for g in groups:
            cid = ids.get(g)
            if cid is None:
                continue
            ent = [e for e in use.setdefault(cid, []) if e["map"] == mp]
            if not ent:
                ent = [{"map": mp, "update": None, "group": None, "spawns": 0}]
                use[cid].extend(ent)
            ent[0]["group"] = True
            ent[0]["spawns"] = spawns.get(g, 0)
    return use


def anim_tables():
    out = {}
    for d in ("src/maps/characters", "src/maps/chara_global"):
        for fn in sorted(os.listdir(os.path.join(ROOT, d))):
            if not fn.endswith(".c"):
                continue
            s = open(os.path.join(ROOT, d, fn), encoding="latin-1").read()
            for m in re.finditer(r"s_AnimInfo (\w+_ANIM_INFOS)\s*\[[^\]]*\]\s*=\s*\{(.*?)\n\};", s, re.S):
                out[m.group(1)] = len(re.findall(r"\{\s*Anim_\w+", m.group(2)))
    return out


def skeleton(disc_dir, ilm_rel, anm_rel):
    info = {}
    ip = os.path.join(disc_dir, ilm_rel) if ilm_rel else None
    ap = os.path.join(disc_dir, anm_rel) if anm_rel else None
    if ip and os.path.isfile(ip):
        ilm = ilm_obj.Ilm(open(ip, "rb").read())
        parts = []
        tris = 0
        for m in ilm.models:
            n = sum(len(me["prims"]) for me in m["meshes"])
            q = sum(1 for me in m["meshes"] for p in me["prims"] if not p["tri"])
            tris += n + q
            parts.append(m["name"])
        info.update(parts=parts, bones_used=sorted({ilm_obj.bone_of(p) for p in parts}),
                    tris=tris, materials=[x["name"] for x in ilm.materials])
    if ap and os.path.isfile(ap):
        a = ilm_obj.Anm(open(ap, "rb").read())
        info.update(anm_bones=a.boneCount, keyframes=a.keyframeCount,
                    parents=[b["parent"] for b in a.bind])
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("disc")
    ap.add_argument("out_md")
    ap.add_argument("--json")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="sh_monstergen_catalog_")
    disc_dir = os.path.join(tmp, "disc")
    for d in ("CHARA", "ANIM"):
        sh_disc_out = os.path.join(disc_dir, d.lower())
        rc = os.system("%s -I %s extract %s %s --dir %s > /dev/null" % (
            sys.executable, os.path.join(TOOLS, "sh_disc.py"), _q(args.disc), _q(sh_disc_out), d))
        if rc != 0:
            raise SystemExit("extract %s failed" % d)

    def disc_path(rel):
        if not rel:
            return None
        top, name = rel.split("/")
        return os.path.join(top.lower(), top, name)

    ids = enum_ids()
    use = map_usage(ids)
    tables = anim_tables()
    rows = chara_table()
    out = []
    for r in rows:
        if r["id"] in (0, 1, 44):
            continue
        ilm_rel = file_of(r["model"])
        anm_rel = file_of(r["anim"])
        tim_rel = file_of(r["texture"])
        sk = skeleton(disc_dir, disc_path(ilm_rel), disc_path(anm_rel))
        maps = use.get(r["id"], [])
        out.append(dict(r, ilm=ilm_rel, anm=anm_rel, tim=tim_rel, maps=maps, **sk))
    if args.json:
        json.dump({"characters": out, "anim_tables": tables}, open(args.json, "w"), indent=1)
    write_md(args.out_md, out, tables)


def _q(s):
    return "'" + s.replace("'", "'\\''") + "'"


KIND = {range(2, 25): "monstro/chefe", range(25, 44): "NPC/cutscene"}


def kind(cid):
    for r, k in KIND.items():
        if cid in r:
            return k
    return "?"


def write_md(path, rows, tables):
    L = []
    L.append("# Catálogo de monstros, chefes e NPCs (SH1)")
    L.append("")
    L.append("Gerado por `pc_port/tools/monstergen/catalog.py` a partir do decomp "
             "(`src/bodyprog/sys/chara_data_info.c`, `src/maps/*/…_header.c`, `chara_spawns.h`) "
             "e dos ILM/ANM lidos do disco do usuário. Nada do disco é gravado aqui além de nomes e contagens.")
    L.append("")
    L.append("Colunas: **ID** = `e_CharaId`; **Arquivos** = modelo/animação/textura; "
             "**Partes** = modelos rígidos do ILM (os 2 primeiros dígitos do nome = osso); "
             "**Ossos ANM** = `boneCount` do ANM; **Quadros** = keyframes no ANM; "
             "**Tris** = triângulos do ILM (quad = 2); **Mapas** = overlays que carregam a rotina de update "
             "(`charaUpdateFuncs`) — `*` quando o mapa também o lista em `charaGroupIds`, com nº de spawns.")
    L.append("")
    L.append("| ID | Personagem | Tipo | Arquivos | Partes | Ossos ANM | Quadros | Tris | Mapas |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        maps = []
        for m in r["maps"]:
            s = m["map"]
            if m["group"]:
                s += "*" + ("(%d)" % m["spawns"] if m["spawns"] else "")
            maps.append(s)
        files = " ".join(x for x in (r.get("ilm"), r.get("anm"), r.get("tim")) if x) or "—"
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["chara"], kind(r["id"]), files.replace("CHARA/", "").replace("ANIM/", ""),
            len(r.get("parts", [])) or "—", r.get("anm_bones", "—"), r.get("keyframes", "—"),
            r.get("tris", "—"), ", ".join(maps) or "(cutscene/código de mapa)"))
    L.append("")
    L.append("## Esqueletos")
    L.append("")
    L.append("Partes do ILM (nome → osso) e pais do ANM (`parent` por osso; -1 = raiz).")
    L.append("")
    seen = set()
    for r in rows:
        key = (r.get("ilm"), r.get("anm"))
        if key in seen or not r.get("parts"):
            continue
        seen.add(key)
        L.append("### %s — `%s` + `%s`" % (r["chara"], r.get("ilm"), r.get("anm")))
        L.append("")
        L.append("- Partes (%d): %s" % (len(r["parts"]), ", ".join("`%s`" % p for p in r["parts"])))
        if "parents" in r:
            L.append("- Pais (%d ossos): %s" % (r["anm_bones"], " ".join(
                "%d→%d" % (i, p) for i, p in enumerate(r["parents"]))))
        L.append("- Materiais: %s" % ", ".join("`%s`" % m for m in r.get("materials", [])))
        L.append("")
    L.append("## Tabelas de animação no código")
    L.append("")
    L.append("Entradas `s_AnimInfo` por tabela em `src/maps/characters` e `src/maps/chara_global` "
             "(cada animação costuma ter 2 entradas: transição + reprodução). Os demais personagens montam as "
             "tabelas no overlay do mapa.")
    L.append("")
    for k, v in sorted(tables.items()):
        L.append("- `%s`: %d entradas" % (k, v))
    L.append("")
    open(path, "w").write("\n".join(L))


if __name__ == "__main__":
    main()
