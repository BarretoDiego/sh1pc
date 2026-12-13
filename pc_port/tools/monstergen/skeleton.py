#!/usr/bin/env python3
"""Rest skeleton of one SH1 character, read from the user's disc, as JSON.

    python3 -I skeleton.py DISC.bin NAME OUT.json [--keyframe N] [--anm ANM]

NAME is the model file's stem (DOG for Groaner, BIRD for Air Screamer; see
CATALOG.md). Per bone: parent, the rest-frame world matrix exactly as the game
composes it (Q12 rotation, game units, Y down), whether the game draws a part on
it, and one point per drawn bone (the centroid of its parts at rest) so a mesh
generator knows how far an end bone (head, foot, tail tip) reaches. No geometry
leaves this tool. Disc files go to a fresh temp dir and are deleted after.
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, ".."))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ilm_obj = _load("sh_ilm_obj", os.path.join(TOOLS, "ilm_obj.py"))


def extract(disc, tmp, top, name):
    out = os.path.join(tmp, top.lower())
    subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "sh_disc.py"), "extract", disc, out,
                    "--dir", top, "--glob", name], check=True, stdout=subprocess.DEVNULL)
    p = os.path.join(out, top, name)
    return p if os.path.isfile(p) else None


def build(disc, name, keyframe, anm_name=None):
    tmp = tempfile.mkdtemp(prefix="sh_monstergen_skel_")
    try:
        ilm_path = extract(disc, tmp, "CHARA", name + ".ILM")
        if ilm_path is None:
            raise SystemExit("CHARA/%s.ILM not on the disc" % name)
        anm_stem = anm_name or ilm_obj.ILM_TO_ANM.get(name, name)
        anm_path = extract(disc, tmp, "ANIM", anm_stem + ".ANM")
        if anm_path is None:
            raise SystemExit("ANIM/%s.ANM not on the disc" % anm_stem)
        ilm = ilm_obj.Ilm(open(ilm_path, "rb").read())
        ilm_obj.resolve_pool(ilm)
        anm = ilm_obj.Anm(open(anm_path, "rb").read())
        if not anm.valid():
            raise SystemExit("%s failed the ANM sanity checks" % anm_stem)
        kf = min(max(keyframe, 0), anm.keyframeCount - 1)
        world = anm.world(kf)
        drawn = {}
        for m in ilm.models:
            b = ilm_obj.bone_of(m["name"])
            R, T = world[b] if b < len(world) else (ilm_obj.IDENTITY_R, [0, 0, 0])
            pts = [ilm_obj.bake(R, T, v) for me in m["meshes"] for v in me["verts"]]
            if not pts:
                continue
            acc = drawn.setdefault(b, [0.0, 0.0, 0.0, 0])
            for p in pts:
                acc[0] += p[0]; acc[1] += p[1]; acc[2] += p[2]
            acc[3] += len(pts)
        bones = []
        for i in range(anm.boneCount):
            R, T = world[i]
            c = drawn.get(i)
            bones.append({"index": i, "parent": anm.bind[i]["parent"], "R": list(R), "T": list(T),
                          "drawn": c is not None,
                          "centroid": [c[0] / c[3], c[1] / c[3], c[2] / c[3]] if c else None})
        return {"name": name, "anm": anm_stem, "keyframe": kf, "keyframes": anm.keyframeCount,
                "units": "game (1/256 m), Y down", "bones": bones}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("disc")
    ap.add_argument("name")
    ap.add_argument("out")
    ap.add_argument("--keyframe", type=int, default=0)
    ap.add_argument("--anm")
    a = ap.parse_args()
    sk = build(a.disc, a.name.upper(), a.keyframe, a.anm)
    json.dump(sk, open(a.out, "w"), indent=1)
    d = [b["index"] for b in sk["bones"] if b["drawn"]]
    print("%s: %d bones, %d drawn %s, keyframe %d/%d" % (sk["name"], len(sk["bones"]), len(d), d,
                                                          sk["keyframe"], sk["keyframes"]))


if __name__ == "__main__":
    main()
