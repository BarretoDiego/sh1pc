"""Desenhos de criaturas originais para cada esqueleto do jogo (coordenadas do jogo, Y para baixo).

Cada função recebe o esqueleto de skeleton.py e devolve um sdf.Body. As formas são originais:
só as posições das juntas (e o tamanho geral das partes) vêm do jogo, para a malha acompanhar
a animação PSX. O visual não recria os designs da Konami.
"""

import numpy as np

from sdf import BONE, EYE, SKIN, TOOTH, Body, Ellipsoid, Membrane, RoundCone, Sphere, frame, norm


def J(sk, i):
    return np.asarray(sk["bones"][i]["T"], np.float64)


def C(sk, i):
    return np.asarray(sk["bones"][i]["centroid"], np.float64)


def lerp(a, b, t):
    return a + (b - a) * t


def chain(body, pts, radii, bones, mat=SKIN, k=3.0):
    for a, b, ra, rb, bone in zip(pts, pts[1:], radii, radii[1:], bones):
        body.add(RoundCone(a, b, ra, rb, bone, mat=mat, k=k))


def claw(body, base, direction, length, r, bone, curl=(0, 1, 0)):
    d = norm(direction)
    mid = base + d * length * 0.55 + np.asarray(curl, float) * length * 0.08
    tip = base + d * length + np.asarray(curl, float) * length * 0.32
    body.add(RoundCone(base, mid, r, r * 0.62, bone, mat=BONE, k=0.8),
             RoundCone(mid, tip, r * 0.62, 0.25, bone, mat=BONE, k=0.6))


def paw(body, wrist, toe_dir, bone, side, width=9.0, toes=4, scale=1.0):
    """Pata de quatro dedos com garras, assentada no chão (y≈-2)."""
    f = norm([toe_dir[0], 0, toe_dir[2]])
    s = norm(np.cross(f, [0, -1, 0]))
    ground = -2.0
    pad = np.array([wrist[0], ground - 4.0 * scale, wrist[2]]) + f * 7 * scale
    body.add(Ellipsoid(pad, frame(f), (11 * scale, width * scale, 4.8 * scale), bone, k=3.0))
    for t in range(toes):
        o = (t - (toes - 1) / 2) * 4.2 * scale
        spread = f + s * o * 0.035
        base = pad + s * o + f * 3 * scale + np.array([0, -1.0, 0])
        knuckle = base + norm(spread) * 7 * scale + np.array([0, -1.5 * scale, 0])
        tip = knuckle + norm(spread) * 5 * scale + np.array([0, 2.2 * scale, 0])
        body.add(RoundCone(base, knuckle, 2.9 * scale, 2.5 * scale, bone, k=1.6),
                 RoundCone(knuckle, tip, 2.5 * scale, 1.9 * scale, bone, k=1.2))
        claw(body, tip - norm(spread) * 0.8, spread + np.array([0, 0.35, 0]), 7.5 * scale, 1.6 * scale, bone)
    # dedo de apoio interno, mais alto
    dew = lerp(wrist, pad, 0.45) - s * side * 6 * scale
    body.add(RoundCone(dew, dew + f * 4 + np.array([0, 3, 0]), 1.8 * scale, 1.2 * scale, bone, k=1.0))


def dog(sk, seed=7):
    """'Hollow hound': cão emaciado sem pelo, couro cinza-ocre rachado, espinhos ósseos no dorso,
    crânio alongado com placas e mandíbula de presas irregulares, pernas nodosas e cauda de chicote."""
    b = Body(seed)
    up = np.array([0, -1.0, 0])

    sh_r, sh_l = J(sk, 6), J(sk, 10)
    hp_l, hp_r = J(sk, 15), J(sk, 19)
    mx_c = (sh_r[0] + sh_l[0]) / 2
    mx_h = (hp_r[0] + hp_l[0]) / 2
    back_c = min(sh_r[1], sh_l[1]) - 18
    back_h = min(hp_r[1], hp_l[1]) - 34

    # --- tronco: caixa torácica funda, cintura recolhida e bacia estreita
    chest = np.array([mx_c, back_c + 47, 14.0])
    rib_ax = frame([0, 0.18, 1.0], up)
    b.add(Ellipsoid(chest, rib_ax, (54, 27, 46), 2, k=10))
    b.add(Ellipsoid([mx_c, back_c + 72, 22], frame([0, 0.15, 1]), (36, 18, 18), 2, k=16))
    b.add(Ellipsoid([mx_c, back_c + 16, 38], frame([0, 0, 1]), (36, 25, 15), 2, k=10))
    waist_a = np.array([mx_c + 1, back_c + 26, -10.0])
    waist_b = np.array([mx_h, back_h + 24, -52.0])
    b.add(RoundCone(waist_a, waist_b, 25, 20, 1, k=12))
    pelvis = np.array([mx_h, back_h + 22, -88.0])
    b.add(Ellipsoid(pelvis, frame([0, -0.1, 1]), (33, 23, 24), 1, k=10))
    for sx in (-1, 1):
        b.add(Sphere([mx_h + sx * 14, back_h + 12, -72], 4.5, 1, mat=SKIN, k=6))
        b.add(Sphere([mx_h + sx * 11, back_h + 22, -116], 5.5, 1, k=5))
        # omoplatas: placas que saem do dorso e acompanham a perna dianteira
        sh = sh_r if sx > 0 else sh_l
        bone = 6 if sx > 0 else 10
        top = np.array([lerp(mx_c, sh[0], 0.7), back_c + 6, sh[2] - 4])
        b.add(Ellipsoid(lerp(top, sh, 0.45), frame(sh - top, [sx, 0, 0]), (17, 11, 4.5), bone, k=6))

    # vértebras salientes ao longo do dorso
    for z in np.arange(66, -122, -8.5):
        t = np.clip((66 - z) / 188, 0, 1)
        y = lerp(back_c, back_h, t) + 3
        if -60 < z < -10:
            y += 6
        x = lerp(mx_c, mx_h, t)
        b.add(Sphere([x, y + 2.5, z], 3.4, 2 if z > -25 else 1, k=3.5))
    # espinhos ósseos do desenho original: crescem para trás, maiores sobre as escápulas
    for i, z in enumerate([58, 46, 34, 22, 8, -6]):
        t = (66 - z) / 188
        x = lerp(mx_c, mx_h, t)
        base = np.array([x, lerp(back_c, back_h, t) + 3, z])
        L = [13, 17, 15, 12, 9, 7][i]
        tip = base + norm([0, -1.0, -0.55]) * L
        b.add(RoundCone(base, tip, 3.4, 0.5, 2, mat=BONE, k=2.5))

    # costelas marcadas sob o couro
    def ribs(P):
        q = P - chest
        lateral = np.abs(P[:, 0] - mx_c)
        m = np.clip((lateral - 8) / 8, 0, 1) * np.clip((q[:, 2] + 34) / 10, 0, 1) * np.clip((40 - q[:, 2]) / 10, 0, 1)
        m *= np.clip((P[:, 1] - (back_c + 12)) / 10, 0, 1) * np.clip(((back_c + 76) - P[:, 1]) / 12, 0, 1)
        phase = (q[:, 2] + 0.45 * q[:, 1]) / 8.5
        ridge = np.maximum(np.cos(phase * 2 * np.pi), 0) ** 3
        return -1.5 * ridge * m + 0.55 * m
    b.details.append(ribs)
    b.details.append(lambda P: 0.55 * b.noise.fbm(P, 14.0, 3) + 0.25 * b.noise(P * np.array([1.0, 0.35, 0.35]), 2.2))

    # --- pescoço e cabeça (a cabeça pende para frente e para baixo neste quadro)
    hb = J(sk, 4)
    head_c = C(sk, 4)
    back = np.array([hb[0], hb[1] - 18, hb[2] - 10])
    axis = norm(head_c - back) * 0.35 + norm([0, 0.8, 0.6]) * 0.65
    axis = norm(axis)
    tip = back + axis * 88
    ha = frame(axis, [-1, 0, 0])  # linhas: frente, lado (x), ventral
    fwd, side, ven = ha[0], np.array([1.0, 0, 0]), norm(np.cross(axis, [1, 0, 0]))
    if ven[1] < 0:
        ven = -ven
    neck_a = np.array([mx_c, back_c + 22, 60.0])
    b.add(RoundCone(neck_a, back + ven * 6, 23, 15, 3, k=10))
    b.add(RoundCone([mx_c, back_c + 50, 62], back + ven * 16 + fwd * 8, 14, 10, 3, k=10))
    # crânio
    b.add(Ellipsoid(back + fwd * 20, np.array([fwd, side, ven]), (27, 17, 16), 4, k=7))
    # placas e arcadas
    for sx in (-1, 1):
        b.add(Ellipsoid(back + fwd * 34 - ven * 9 + side * sx * 9.5, np.array([fwd, side, ven]),
                        (8, 4.5, 4), 4, mat=BONE, k=3))
        b.add(Ellipsoid(back + fwd * 22 + ven * 7 + side * sx * 11, np.array([fwd, side, ven]),
                        (14, 5, 8), 4, k=5))
        # órbitas fundas com olhos pequenos
        sock = back + fwd * 37 - ven * 3 + side * sx * 10.5
        b.add(Sphere(sock, 5.2, 4, k=2.2, sub=True))
        b.add(Sphere(sock - side * sx * 1.6, 2.9, 4, mat=EYE, k=0.8))
    b.add(RoundCone(back + fwd * 8 - ven * 12, back + fwd * 30 - ven * 13, 3.2, 4.2, 4, mat=BONE, k=3))
    # focinho superior
    b.add(RoundCone(back + fwd * 34 - ven * 1, tip - ven * 1, 12.5, 6.2, 4, k=6))
    b.add(RoundCone(back + fwd * 38 - ven * 11, tip - fwd * 8 - ven * 6, 3.6, 2.4, 4, mat=BONE, k=3))
    # mandíbula: a parte da frente segue o osso 5 do jogo
    jaw_back = back + fwd * 26 + ven * 14
    jaw_mid = back + fwd * 52 + ven * 15
    jaw_tip = tip + ven * 10 - fwd * 5
    b.add(RoundCone(jaw_back, jaw_mid, 9.5, 7.5, 4, k=5))
    b.add(RoundCone(jaw_mid, jaw_tip, 7.5, 5.0, 5, k=4))
    # fenda da boca: separa focinho e mandíbula até o canto
    mouth_c = lerp(back + fwd * 36, tip, 0.5) + ven * 7.5
    b.add(Ellipsoid(mouth_c, np.array([fwd, side, ven]), (34, 16, 1.7), 4, k=1.2, sub=True))
    # presas irregulares
    rng = np.random.default_rng(seed)
    for sx in (-1, 1):
        for i in range(7):
            t = i / 6
            at = lerp(back + fwd * 38, tip - fwd * 4, t)
            w = lerp(8.5, 4.6, t)
            L = [5, 6, 5.5, 7, 6, 11, 9][i] * rng.uniform(0.85, 1.15)
            r = 1.5 + (0.9 if i == 5 else 0.0)
            base = at + side * sx * w + ven * 5.5
            d = norm(ven + fwd * 0.25 + side * sx * rng.uniform(-0.1, 0.15))
            b.add(RoundCone(base, base + d * L, r, 0.25, 4, mat=TOOTH, k=0.5))
            if i % 2 == 0 and t > 0.1:
                lb = lerp(jaw_mid, jaw_tip, min(1, t * 1.1)) + side * sx * (w - 1.0) - ven * 5.2
                bone = 5 if t > 0.25 else 4
                d2 = norm(-ven + fwd * 0.2)
                b.add(RoundCone(lb, lb + d2 * L * 0.75, r * 0.9, 0.25, bone, mat=TOOTH, k=0.5))

    # --- pernas dianteiras (6-9 direita, 10-13 esquerda)
    for s0, side_sign in ((6, 1), (10, -1)):
        sh, el, wr, pw = J(sk, s0), J(sk, s0 + 1), J(sk, s0 + 2), J(sk, s0 + 3)
        toe = C(sk, s0 + 3)
        b.add(RoundCone(sh + np.array([0, -6, 2]), el, 18.5, 8.0, s0, k=9))
        tri = lerp(sh, el, 0.38) + np.array([0, 0, -6.0])
        b.add(Ellipsoid(tri, frame(el - sh, [side_sign, 0, 0]), (28, 11.5, 10.5), s0, k=8))
        b.add(Sphere(el + np.array([0, -2, -4.5]), 7.2, s0 + 1, k=4))
        b.add(RoundCone(el, wr, 7.6, 5.0, s0 + 1, k=3.5))
        b.add(Ellipsoid(lerp(el, wr, 0.3) + np.array([0, 0, 2.5]), frame(wr - el, [side_sign, 0, 0]),
                        (14, 6.2, 5.6), s0 + 1, k=3.5))
        b.add(Sphere(wr, 5.8, s0 + 2, k=2.5))
        b.add(RoundCone(wr, pw, 5.0, 4.6, s0 + 2, k=2.5))
        paw(b, pw, toe - pw, s0 + 3, side_sign)

    # --- pernas traseiras (15-18 esquerda, 19-22 direita)
    for h0, side_sign in ((15, -1), (19, 1)):
        hp, kn, hk, ft = J(sk, h0), J(sk, h0 + 1), J(sk, h0 + 2), J(sk, h0 + 3)
        toe = C(sk, h0 + 3)
        b.add(RoundCone(hp + np.array([0, -10, 0]), kn, 24, 8.5, h0, k=10))
        ham = lerp(hp, kn, 0.32) + np.array([0, 0, -9.0])
        b.add(Ellipsoid(ham, frame(kn - hp, [side_sign, 0, 0]), (32, 14, 14), h0, k=9))
        quad = lerp(hp, kn, 0.4) + np.array([0, 0, 8.0])
        b.add(Ellipsoid(quad, frame(kn - hp, [side_sign, 0, 0]), (22, 9, 8), h0, k=6))
        b.add(Ellipsoid(lerp(hp, kn, 0.38) + np.array([side_sign * 12.0, 0, -1.0]),
                        frame(kn - hp, [side_sign, 0, 0]), (20, 1.6, 2.2), h0, k=2.5, sub=True))
        b.add(Sphere(kn + np.array([0, 0, 3]), 7.4, h0 + 1, k=3.5))
        b.add(RoundCone(kn, hk, 7.6, 5.0, h0 + 1, k=3.5))
        b.add(Ellipsoid(lerp(kn, hk, 0.28) + np.array([0, -1.5, 0]), frame(hk - kn, [side_sign, 0, 0]),
                        (13, 6.8, 6.2), h0 + 1, k=3.5))
        b.add(Sphere(hk + norm(hk - kn) * 2.5, 5.6, h0 + 2, mat=SKIN, k=2.5))
        b.add(RoundCone(hk, ft, 5.0, 4.5, h0 + 2, k=2.5))
        paw(b, ft, toe - ft, h0 + 3, side_sign, width=8.0, scale=0.95)

    # --- cauda de chicote (osso 14 a partir da junta)
    t0 = J(sk, 14)
    tc = C(sk, 14)
    tail = [np.array([mx_h, back_h + 22, -112.0]), t0, lerp(t0, tc, 0.55), tc, tc + (tc - t0) * 0.2 + np.array([0, 12.0, 0])]
    chain(b, tail, [11, 8.0, 5.5, 3.6, 1.4], [1, 14, 14, 14], k=6)
    return b


def bird(sk, seed=11):
    """'Carrion glider': planador de couro com asas de membrana rasgada sobre três dedos ósseos,
    tronco estreito de costelas, pescoço longo, crânio sem olhos com bico serrilhado,
    pernas de garra e cauda com barbatana."""
    b = Body(seed)
    rng = np.random.default_rng(seed)

    # --- tronco: peito alto na frente, quadril mais baixo atrás
    chest = np.array([-3.0, -190, 52])
    b.add(Ellipsoid(chest, frame([0, -0.25, 1]), (52, 19, 24), 1, k=8))
    hip = np.array([-1.0, -138, -14])
    b.add(Ellipsoid(hip, frame([0, -0.6, 1]), (30, 17, 19), 16, k=8))
    b.add(RoundCone([-2, -176, 18], hip + np.array([0, -6, 6.0]), 17, 15, 16, k=10))
    for sx in (-1, 1):
        # musculatura de voo do ombro
        b.add(Ellipsoid([sx * 17 - 3, -205, 88], frame([sx, 0, 0.4]), (20, 9, 12), 12 if sx < 0 else 14, k=7))

    def ribs(P):
        q = P - chest
        m = np.clip((np.abs(P[:, 0] + 3) - 6) / 6, 0, 1) * np.clip((q[:, 2] + 38) / 10, 0, 1)
        m *= np.clip((36 - q[:, 2]) / 10, 0, 1) * np.clip((P[:, 1] + 206) / 8, 0, 1)
        ridge = np.maximum(np.cos((q[:, 2] - 0.5 * q[:, 1]) / 7.0 * 2 * np.pi), 0) ** 3
        return -1.2 * ridge * m + 0.4 * m
    b.details.append(ribs)
    b.details.append(lambda P: 0.45 * b.noise.fbm(P, 12.0, 3))

    # vértebras e pequenas cristas no dorso
    for z in np.arange(100, -20, -9.0):
        t = (100 - z) / 120
        b.add(Sphere([-3, lerp(-212, -158, t) - 1, z], 2.8, 1 if z > 10 else 16, k=3))
    for z in (90, 76, 62, 48):
        base = np.array([-3, -211.0 + (100 - z) * 0.3, z])
        b.add(RoundCone(base, base + norm([0, -1, -0.7]) * 8, 2.4, 0.4, 1, mat=BONE, k=2))

    # --- asas (12-13 esquerda, 14-15 direita)
    for a0, sx in ((12, -1), (14, 1)):
        S, E, Ct = J(sk, a0), J(sk, a0 + 1), C(sk, a0 + 1)
        W = lerp(E, Ct, 0.38)
        reach = np.linalg.norm(Ct - E) * 1.55
        out = norm(Ct - E)
        back = np.array([0, 0, -1.0])
        f1 = W + norm(out + back * 0.1) * reach * 1.0 + np.array([0, 10.0, 0])
        f2 = W + norm(out + back * 1.1) * reach * 0.95 + np.array([0, 16.0, 0])
        f3 = W + norm(out * 0.25 + back) * reach * 0.85 + np.array([0, 18.0, 0])
        t_el = E + np.array([sx * 4.0, 12, -112])
        flank = np.array([sx * 14 - 3.0, -168, -30])
        b.add(RoundCone(S, E, 7.5, 4.8, a0, k=5))
        b.add(Sphere(E, 5.6, a0 + 1, k=3))
        b.add(RoundCone(E, W, 4.8, 3.6, a0 + 1, k=3))
        b.add(Sphere(W, 4.4, a0 + 1, k=2.5))
        for f in (f1, f2, f3):
            mid = lerp(W, f, 0.5) + np.array([0, -4.0, 0])
            b.add(RoundCone(W, mid, 3.2, 2.2, a0 + 1, k=2),
                  RoundCone(mid, f, 2.2, 0.8, a0 + 1, mat=BONE, k=1.5))
        thumb = W + norm(out * 0.3 + np.array([0, 0, 1.0])) * 13
        claw(b, thumb, thumb - W + np.array([0, 4.0, 0]), 10, 2.0, a0 + 1, curl=(0, 1, 0))
        b.add(RoundCone(W, thumb, 3.0, 2.2, a0 + 1, k=2))
        th = 1.5
        panels = [(S, E, t_el, a0), (S, t_el, flank, a0), (E, W, f3, a0 + 1), (E, f3, t_el, a0 + 1),
                  (W, f1, f2, a0 + 1), (W, f2, f3, a0 + 1)]
        for pa, pb, pc, bone in panels:
            b.add(Membrane(pa, pb, pc, th, bone, k=2.0))
        # borda de fuga côncava entre as pontas (esfera grande além da borda) e alguns rasgos
        trail = [(f1, f2, W, a0 + 1, 0.42), (f2, f3, W, a0 + 1, 0.4), (f3, t_el, E, a0 + 1, 0.32),
                 (t_el, flank, S, a0, 0.22)]
        for pa, pb, anchor, bone, depth in trail:
            mid = lerp(pa, pb, 0.5)
            L = np.linalg.norm(pb - pa)
            away = norm(mid - anchor)
            r = L * 0.62
            b.add(Sphere(mid + away * (r - L * depth * 0.5), r, bone, k=3.0, sub=True))
            for t in rng.uniform(0.2, 0.8, 2):
                c = lerp(pa, pb, t) - away * L * depth * 0.45
                b.add(Sphere(c, rng.uniform(2.5, 4.5), bone, k=1.2, sub=True))
        for _ in range(4):
            u, v = rng.uniform(0.15, 0.45, 2)
            pa, pb, pc, bone = panels[rng.integers(1, 6)]
            c = pa + (pb - pa) * u + (pc - pa) * v
            b.add(Ellipsoid(c, frame(pb - pa), (rng.uniform(5, 9), 2.2, 4), bone, k=1.2, sub=True))

    # --- pescoço e cabeça
    hj = J(sk, 10)
    back_h = hj + np.array([-1.0, -10, -4])
    tip = np.array([1.0, -92, 236])
    fwd = norm(tip - back_h)
    side = np.array([1.0, 0, 0])
    ven = norm(np.cross(fwd, side))
    if ven[1] < 0:
        ven = -ven
    hf = np.array([fwd, side, ven])
    b.add(RoundCone([-3, -208, 100], J(sk, 9), 12, 9, 9, k=7))
    b.add(RoundCone(J(sk, 9), back_h + ven * 4, 9, 8, 9, k=6))
    b.add(Ellipsoid(back_h + fwd * 14, hf, (19, 12.5, 12), 10, k=6))
    for sx in (-1, 1):
        b.add(Ellipsoid(back_h + fwd * 22 - ven * 6 + side * sx * 8, hf, (9, 4, 4), 10, mat=BONE, k=3))
        b.add(Sphere(back_h + fwd * 26 - ven * 1 + side * sx * 9, 4.6, 10, k=2, sub=True))
        b.add(Sphere(back_h + fwd * 31 - ven * 2 + side * sx * 8, 2.6, 10, k=1.5, sub=True))
    b.add(RoundCone(back_h + fwd * 4 - ven * 10, back_h + fwd * 26 - ven * 10, 3.0, 2.2, 10, mat=BONE, k=3))
    upper_a, upper_b = back_h + fwd * 26, tip
    b.add(RoundCone(upper_a, upper_b - ven * 1, 9.5, 1.6, 10, k=5))
    b.add(RoundCone(upper_a - ven * 6, lerp(upper_a, upper_b, 0.8) - ven * 4, 3.0, 1.2, 10, mat=BONE, k=2.5))
    jaw_a = back_h + fwd * 24 + ven * 10
    jaw_b = tip + ven * 7 - fwd * 10
    b.add(RoundCone(jaw_a, lerp(jaw_a, jaw_b, 0.45), 7.5, 5.5, 10, k=4))
    b.add(RoundCone(lerp(jaw_a, jaw_b, 0.45), jaw_b, 5.5, 1.6, 11, k=3))
    b.add(Ellipsoid(lerp(upper_a, upper_b, 0.45) + ven * 6.5, hf, (36, 12, 1.4), 10, k=1, sub=True))
    for sx in (-1, 1):
        for i in range(9):
            t = 0.08 + i * 0.1
            at = lerp(upper_a, upper_b, t)
            w = lerp(7.5, 2.4, t)
            L = rng.uniform(3.0, 5.0) * (1.4 if i in (2, 5) else 1.0)
            base = at + side * sx * w + ven * 5.0
            b.add(RoundCone(base, base + norm(ven + fwd * 0.3) * L, 1.2, 0.2, 10, mat=TOOTH, k=0.4))
            if i % 2:
                lb = lerp(jaw_a, jaw_b, min(1.0, t * 1.05)) + side * sx * (w - 0.8) - ven * 4.5
                b.add(RoundCone(lb, lb + norm(-ven + fwd * 0.3) * L * 0.8, 1.1, 0.2,
                                11 if t > 0.4 else 10, mat=TOOTH, k=0.4))

    # --- pernas (3-5 esquerda, 6-8 direita)
    for l0, sx in ((3, -1), (6, 1)):
        hp, kn, an = J(sk, l0), J(sk, l0 + 1), J(sk, l0 + 2)
        toe = C(sk, l0 + 2)
        b.add(RoundCone(hp + np.array([0, -6, 0]), kn, 11.5, 5.5, l0, k=7))
        b.add(Ellipsoid(lerp(hp, kn, 0.3), frame(kn - hp, [sx, 0, 0]), (18, 7.5, 7.5), l0, k=5))
        b.add(Sphere(kn, 5.2, l0 + 1, k=3))
        b.add(RoundCone(kn, an, 4.6, 3.2, l0 + 1, k=3))
        b.add(Sphere(an, 3.8, l0 + 2, k=2))
        f = norm([toe[0] - an[0], 0, toe[2] - an[2]]) if np.linalg.norm(toe - an) > 1 else np.array([0, 0, 1.0])
        sd = norm(np.cross(f, [0, -1, 0]))
        foot = np.array([an[0], -6.0, an[2]]) + f * 2
        b.add(RoundCone(an, foot, 3.4, 3.6, l0 + 2, k=2.5))
        for k, ang in enumerate((-0.45, 0.0, 0.45)):
            d = norm(f + sd * ang)
            tip_t = foot + d * 13 + np.array([0, 3.0, 0])
            b.add(RoundCone(foot, tip_t, 2.6, 1.6, l0 + 2, k=1.5))
            claw(b, tip_t - d, d + np.array([0, 0.6, 0]), 8, 1.4, l0 + 2)
        hb = foot - f * 7 + np.array([0, 1.0, 0])
        b.add(RoundCone(foot, hb, 2.4, 1.8, l0 + 2, k=1.5))
        claw(b, hb, -f + np.array([0, 0.5, 0]), 6, 1.2, l0 + 2)

    # --- cauda com barbatana
    t0 = J(sk, 2)
    tail = [hip + np.array([0, 6.0, -22]), t0, np.array([-2.0, -114, -110]), np.array([-2.0, -122, -168])]
    chain(b, tail, [8, 6, 3.6, 1.2], [16, 2, 2], k=5)
    fin_a, fin_b = np.array([-2.0, -118, -128]), np.array([-2.0, -122, -170])
    b.add(Membrane(fin_a, fin_b, fin_a + np.array([0, -14.0, -8]), 1.0, 2, k=1.5))
    b.add(Membrane(fin_a, fin_b, fin_a + np.array([0, 12.0, -10]), 1.0, 2, k=1.5))
    return b


ASH = {
    "dark": (0.02, 0.019, 0.02), "base": (0.06, 0.056, 0.056), "pale": (0.15, 0.142, 0.135),
    "bruise": (0.045, 0.035, 0.042), "crack": (0.006, 0.005, 0.005), "raw": (0.2, 0.04, 0.015),
    "bone_dark": (0.12, 0.1, 0.08), "bone": (0.3, 0.27, 0.22), "tooth": (0.38, 0.33, 0.26),
    "eye": (0.01, 0.004, 0.003), "dirt": (0.025, 0.023, 0.022),
    "vein": (0.03, 0.02, 0.022), "scar": (0.12, 0.115, 0.11),
}


def child(sk, seed=5):
    """'Ash homunculus': humanoide pequeno e emaciado, pele de carvão rachada com fissuras em brasa,
    crânio alongado sem rosto (só órbitas fundas e uma fenda vertical), dedos longos com garras."""
    b = Body(seed)
    b.palette = ASH
    hip, chest, head = J(sk, 1), J(sk, 2), J(sk, 3)
    neck_top = head
    up_axis = norm(neck_top - hip)
    # tronco
    pel = C(sk, 1) + np.array([0, -2.0, 0])
    b.add(Ellipsoid(pel, frame(up_axis, [1, 0, 0]), (17, 11, 16), 1, k=7))
    for l0 in (10, 13):
        b.add(Ellipsoid(lerp(pel, J(sk, l0), 0.7), frame(up_axis), (10, 8, 8), l0, k=6))
    mid = lerp(hip, neck_top, 0.45)
    b.add(RoundCone(pel, mid, 11.5, 10.5, 1, k=7))
    rib_c = lerp(hip, neck_top, 0.72)
    b.add(RoundCone(mid, rib_c, 10.5, 15, 2, k=7))
    b.add(Ellipsoid(rib_c, frame(up_axis, [1, 0, 0]), (22, 12, 18), 2, k=7))
    trap = lerp(J(sk, 7), J(sk, 4), 0.5) + (neck_top - rib_c) * 0.25
    b.add(Ellipsoid(trap, frame(J(sk, 4) - J(sk, 7), [0, -1, 0]), (24, 6, 5), 2, k=8))
    # coluna saliente nas costas (lado -z do tronco)
    back = norm(np.cross(up_axis, [1, 0, 0]))
    if back[2] > 0:
        back = -back
    for t in np.linspace(0.2, 0.85, 9):
        c = lerp(hip, neck_top, t) + back * (10.5 if t > 0.55 else 8.5)
        b.add(Sphere(c, 2.4, 2 if t > 0.45 else 1, k=2.5))

    def ribs(P):
        q = (P - rib_c) @ up_axis
        lat = np.abs(P[:, 0] - rib_c[0])
        m = np.clip((lat - 4) / 4, 0, 1) * np.clip((18 - np.abs(q)) / 5, 0, 1)
        ridge = np.maximum(np.cos(q / 6.5 * 2 * np.pi), 0) ** 3
        return -0.45 * ridge * m + 0.15 * m
    b.details.append(ribs)
    b.details.append(lambda P: 0.55 * b.noise.fbm(P, 8.0, 3) + 0.3 * b.noise(P * np.array([0.4, 1.0, 0.4]), 1.8))

    # pescoço e cabeça (osso 3)
    b.add(RoundCone(lerp(rib_c, neck_top, 0.5), neck_top, 6.5, 5.5, 3, k=5))
    hc = C(sk, 3)
    fwd = norm(np.array([hc[0] - head[0], 0.0, hc[2] - head[2]]) + np.array([0, -0.2, 0]))
    skull = head + norm(hc - head) * 18
    hf = frame(fwd, [0, -1, 0])  # linhas: frente, lado, cima
    b.add(Ellipsoid(skull - fwd * 2 + hf[2] * 3, hf, (20, 11.5, 15), 3, k=6))
    b.add(Ellipsoid(skull + fwd * 8 - hf[2] * 9, hf, (12, 7.5, 9), 3, k=6))
    face = skull + fwd * 15
    b.add(Ellipsoid(face + hf[2] * 4.5, hf, (3.5, 9.5, 2.6), 3, mat=BONE, k=3))
    for sx in (-1, 1):
        b.add(Sphere(face + hf[1] * sx * 5 + hf[2] * 1.5, 3.6, 3, k=1.8, sub=True))
        b.add(Sphere(face + hf[1] * sx * 5 + hf[2] * 1.5 - fwd * 2.2, 1.6, 3, mat=EYE, k=0.6))
        b.add(Ellipsoid(face - fwd * 3 + hf[1] * sx * 7.5 - hf[2] * 3, hf, (4, 3, 3), 3, k=3))
    b.add(Ellipsoid(face - hf[2] * 10 + fwd * 0.5, hf, (2.0, 5.5, 0.9), 3, k=1.0, sub=True))
    b.add(Sphere(face - hf[2] * 3.5 + fwd * 1.2, 1.3, 3, k=0.8, sub=True))

    # braços e mãos de dedos longos
    for s0 in (4, 7):
        sh, el, wr = J(sk, s0), J(sk, s0 + 1), J(sk, s0 + 2)
        hcen = C(sk, s0 + 2)
        b.add(Sphere(sh, 4.6, s0, k=5))
        b.add(RoundCone(sh, el, 5.2, 3.6, s0, k=4))
        b.add(Sphere(el, 3.8, s0 + 1, k=2.5))
        b.add(RoundCone(el, wr, 3.6, 2.8, s0 + 1, k=3))
        hd = norm(hcen - wr)
        side = norm(np.cross(hd, [0, 0, 1])) if abs(hd[2]) < 0.9 else np.array([1.0, 0, 0])
        palm = wr + hd * 6
        b.add(Ellipsoid(palm, frame(hd, side), (7, 2.6, 5), s0 + 2, k=2.5))
        for f in (-1, 0, 1):
            base = palm + hd * 5 + side * f * 3.2
            tip = base + norm(hd + side * f * 0.12) * 20
            b.add(RoundCone(base, tip, 1.5, 1.0, s0 + 2, k=1.2))
            claw(b, tip, hd + side * f * 0.1, 9, 1.0, s0 + 2, curl=tuple(-np.cross(side, hd)))

    # pernas
    for l0 in (10, 13):
        hp, kn, an = J(sk, l0), J(sk, l0 + 1), J(sk, l0 + 2)
        toe = C(sk, l0 + 2)
        b.add(RoundCone(hp, kn, 7.5, 4.6, l0, k=5))
        b.add(Sphere(kn, 4.6, l0 + 1, k=2.5))
        b.add(RoundCone(kn, an, 4.4, 2.8, l0 + 1, k=3))
        b.add(Ellipsoid(lerp(kn, an, 0.3) + back * 1.5, frame(an - kn), (10, 3.4, 3.2), l0 + 1, k=2.5))
        fd = norm(toe - an)
        tip = an + fd * 22
        b.add(RoundCone(an, tip, 3.0, 2.2, l0 + 2, k=2.5))
        sd = norm(np.cross(fd, [0, -1, 0]))
        for t in (-1, 0, 1):
            tb = tip + sd * t * 2.2
            b.add(RoundCone(tb, tb + norm(fd + sd * t * 0.15) * 4, 1.2, 0.9, l0 + 2, k=1))
    return b


DESIGNS = {"DOG": dog, "BIRD": bird, "CLD2": child}
