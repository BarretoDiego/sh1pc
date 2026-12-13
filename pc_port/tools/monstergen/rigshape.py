"""Capsules along a game skeleton (game units, Y down), shared by the mesh
generator (creature.py, inside Blender) and the binder (build_rig.py), so the
weights follow the same bones the body was built around. Pure Python."""

import math


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def capsules(sk, leaf_reach=1.5, torso_reach=1.7):
    """bone -> (a, b, ra, rb, parent_drawn, kids). a/b are segment ends."""
    bones = sk["bones"]
    drawn = [b["index"] for b in bones if b["drawn"]]

    def drawn_parent(i):
        p = bones[i]["parent"]
        while 0 <= p < len(bones) and p not in drawn:
            p = bones[p]["parent"]
        return p if 0 <= p < len(bones) else None

    kids = {i: [c for c in drawn if drawn_parent(c) == i] for i in drawn}
    out = {}
    order = []
    seen = set()

    def visit(i):
        if i in seen:
            return
        p = drawn_parent(i)
        if p is not None:
            visit(p)
        seen.add(i)
        order.append(i)

    for i in drawn:
        visit(i)
    for i in order:
        J = [float(x) for x in bones[i]["T"]]
        C = bones[i]["centroid"] or J
        d = _sub(C, J)
        torso = len(kids[i]) >= 2
        if kids[i] and not torso:
            tip = [sum(bones[c]["T"][k] for c in kids[i]) / len(kids[i]) for k in range(3)]
        else:
            s = torso_reach if torso else leaf_reach
            tip = [J[k] + d[k] * s for k in range(3)]
        L = _len(_sub(tip, J))
        p = drawn_parent(i)
        pr = out[p][2] if p in out else None
        if torso:
            spread = max([_len(_sub(bones[c]["T"], J)) for c in kids[i]] + [L])
            ra = 0.28 * max(L, spread * 0.6) + 4.0
            rb = ra * 0.85
        elif kids[i]:
            ra = 0.15 * L + 3.0
            rb = ra * 0.75
        else:
            ra = 0.22 * L + 2.0
            if pr is not None:
                ra = min(ra, 0.7 * pr)
            rb = ra * 0.45
        if pr is not None and not torso:
            ra = min(ra, 0.9 * pr) if p in out and len(kids[p]) < 2 else ra
        ra = max(ra, 5.0)
        rb = max(rb, 3.5)
        out[i] = (J, tip, ra, rb, p, kids[i])
    return out


def nearest_on(a, b, p):
    ab = _sub(b, a)
    L2 = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2]
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, (
        (p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1] + (p[2] - a[2]) * ab[2]) / L2))
    return [a[0] + ab[0] * t, a[1] + ab[1] * t, a[2] + ab[2] * t], t


def capsule_ratio(cap, p):
    """Distance to the segment over the capsule's radius there (1 = on its skin)."""
    a, b, ra, rb = cap[0], cap[1], cap[2], cap[3]
    q, t = nearest_on(a, b, p)
    r = ra + (rb - ra) * t
    return _len(_sub(p, q)) / max(r, 1e-3)
