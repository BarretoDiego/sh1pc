"""Campo de distância (numpy) para criaturas originais montadas sobre o esqueleto do jogo.

Unidades e eixos do jogo (1/256 m, Y para baixo). Cada primitiva pertence a um osso e a uma
classe de material; o mesmo campo dá a malha (beast.py) e os pesos de cada vértice.
"""

import numpy as np

SKIN, BONE, TOOTH, EYE = 0, 1, 2, 3


def _v(p):
    return np.asarray(p, np.float64)


def norm(v):
    v = _v(v)
    return v / np.linalg.norm(v)


def frame(forward, up_hint=(0, -1, 0)):
    """Linhas: eixo principal, lateral e o terceiro eixo (ortonormais)."""
    f = norm(forward)
    s = np.cross(f, _v(up_hint))
    if np.linalg.norm(s) < 1e-6:
        s = np.cross(f, _v((1, 0, 0)))
    s = norm(s)
    return np.array([f, s, np.cross(f, s)])


class Prim:
    def __init__(self, bone, mat=SKIN, k=4.0, sub=False):
        self.bone, self.mat, self.k, self.sub = bone, mat, k, sub

    def bbox(self):
        r = self.reach()
        return self.lo - r, self.hi + r

    def reach(self):
        return self.k + 3.0


class RoundCone(Prim):
    """Segmento a-b com raio variando de ra a rb (forma de iq)."""

    def __init__(self, a, b, ra, rb, bone, **kw):
        super().__init__(bone, **kw)
        self.a, self.b, self.ra, self.rb = _v(a), _v(b), float(ra), float(rb)
        r = max(ra, rb)
        self.lo = np.minimum(self.a, self.b) - r
        self.hi = np.maximum(self.a, self.b) + r

    def sdf(self, p):
        a, b, r1, r2 = self.a, self.b, self.ra, self.rb
        ba = b - a
        l2 = ba @ ba
        if l2 < 1e-9:
            return np.linalg.norm(p - a, axis=1) - max(r1, r2)
        rr = r1 - r2
        a2 = l2 - rr * rr
        il2 = 1.0 / l2
        pa = p - a
        y = pa @ ba
        z = y - l2
        x2v = pa * l2 - np.outer(y, ba)
        x2 = np.einsum("ij,ij->i", x2v, x2v)
        y2 = y * y * l2
        z2 = z * z * l2
        k = np.sign(rr) * rr * rr * x2
        d_mid = (np.sqrt(np.maximum(x2 * a2 * il2, 0)) + y * rr) * il2 - r1
        d_b = np.sqrt(x2 + z2) * il2 - r2
        d_a = np.sqrt(x2 + y2) * il2 - r1
        return np.where(np.sign(z) * a2 * z2 > k, d_b, np.where(np.sign(y) * a2 * y2 < k, d_a, d_mid))


class Ellipsoid(Prim):
    def __init__(self, c, axes, radii, bone, **kw):
        super().__init__(bone, **kw)
        self.c, self.R, self.r = _v(c), np.asarray(axes, np.float64), _v(radii)
        ext = np.abs(self.R.T) @ self.r
        self.lo, self.hi = self.c - ext, self.c + ext

    def sdf(self, p):
        q = (p - self.c) @ self.R.T
        k0 = np.linalg.norm(q / self.r, axis=1)
        k1 = np.linalg.norm(q / (self.r * self.r), axis=1)
        return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


class Membrane(Prim):
    """Triângulo a-b-c com meia espessura t (membrana de asa)."""

    def __init__(self, a, b, c, t, bone, **kw):
        super().__init__(bone, **kw)
        self.a, self.b, self.c, self.t = _v(a), _v(b), _v(c), float(t)
        pts = np.array([self.a, self.b, self.c])
        self.lo, self.hi = pts.min(0) - t, pts.max(0) + t

    def sdf(self, p):
        a, b, c = self.a, self.b, self.c
        ba, cb, ac = b - a, c - b, a - c
        pa, pb, pc = p - a, p - b, p - c
        nor = np.cross(ba, ac)

        def side(e, q):
            return np.sign(q @ np.cross(e, nor))

        inside = side(ba, pa) + side(cb, pb) + side(ac, pc) >= 2

        def edge(e, q):
            t = np.clip(q @ e / (e @ e), 0, 1)
            d = np.outer(t, e) - q
            return np.einsum("ij,ij->i", d, d)

        d_edge = np.minimum(np.minimum(edge(ba, pa), edge(cb, pb)), edge(ac, pc))
        d_face = (pa @ nor) ** 2 / (nor @ nor)
        return np.sqrt(np.where(inside, d_face, d_edge)) - self.t


def Sphere(c, r, bone, **kw):
    return Ellipsoid(c, np.eye(3), (r, r, r), bone, **kw)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


class ValueNoise:
    """Ruído de valor 3D suave (interpolação quíntica numa grade aleatória fixa)."""

    def __init__(self, seed, n=64):
        self.t = np.random.default_rng(seed).random((n, n, n)) * 2 - 1
        self.n = n

    def __call__(self, p, scale):
        q = p / scale
        i = np.floor(q).astype(np.int64)
        f = q - i
        f = f * f * f * (f * (f * 6 - 15) + 10)
        n = self.n
        out = 0.0
        for dx in (0, 1):
            wx = f[:, 0] if dx else 1 - f[:, 0]
            for dy in (0, 1):
                wy = f[:, 1] if dy else 1 - f[:, 1]
                for dz in (0, 1):
                    wz = f[:, 2] if dz else 1 - f[:, 2]
                    out = out + wx * wy * wz * self.t[(i[:, 0] + dx) % n, (i[:, 1] + dy) % n, (i[:, 2] + dz) % n]
        return out

    def fbm(self, p, scale, octaves=3):
        s, a, out = scale, 1.0, 0.0
        for _ in range(octaves):
            out = out + a * self(p, s)
            s, a = s * 0.5, a * 0.5
        return out


class Body:
    """Lista de primitivas + deslocamentos de detalhe (funções de p -> delta)."""

    def __init__(self, seed=7):
        self.prims, self.details = [], []
        self.noise = ValueNoise(seed)

    def add(self, *prims):
        self.prims.extend(prims)

    def bounds(self, pad=6.0):
        lo = np.min([p.lo for p in self.prims if not p.sub], axis=0) - pad
        hi = np.max([p.hi for p in self.prims if not p.sub], axis=0) + pad
        return lo, hi

    def grid(self, h):
        lo, hi = self.bounds()
        n = np.ceil((hi - lo) / h).astype(int) + 1
        d = np.full(tuple(n), 1e3, np.float32)
        for pr in self.prims:
            blo, bhi = pr.bbox()
            i0 = np.clip(np.floor((blo - lo) / h).astype(int), 0, n - 1)
            i1 = np.clip(np.ceil((bhi - lo) / h).astype(int) + 1, 0, n)
            sl = tuple(slice(a, b) for a, b in zip(i0, i1))
            ax = [lo[k] + h * np.arange(i0[k], i1[k]) for k in range(3)]
            P = np.stack(np.meshgrid(*ax, indexing="ij"), -1).reshape(-1, 3)
            s = pr.sdf(P).reshape(tuple(i1 - i0))
            cur = d[sl].astype(np.float64)
            d[sl] = (smax(cur, -s, pr.k) if pr.sub else smin(cur, s, pr.k)).astype(np.float32)
        if self.details:
            near = np.abs(d) < 6.0
            idx = np.argwhere(near)
            P = lo + idx * h
            delta = sum(f(P) for f in self.details)
            d[near] = d[near] + delta.astype(np.float32)
        return d, lo, h

    def classify(self, P, sigma=2.0):
        """Pesos por osso e classe de material para pontos na superfície."""
        bones = sorted({p.bone for p in self.prims if not p.sub})
        D = np.full((len(P), len(bones)), 1e3)
        M = np.full(len(P), 1e3)
        mat = np.zeros(len(P), np.int32)
        bi = {b: k for k, b in enumerate(bones)}
        for pr in self.prims:
            if pr.sub:
                continue
            s = pr.sdf(P)
            k = bi[pr.bone]
            D[:, k] = np.minimum(D[:, k], s)
            better = s < M - (0.6 if pr.mat == SKIN else -0.3)
            mat = np.where(better, pr.mat, mat)
            M = np.minimum(M, s)
        dmin = D.min(1, keepdims=True)
        W = np.exp(-(D - dmin) / sigma)
        return bones, W, mat
