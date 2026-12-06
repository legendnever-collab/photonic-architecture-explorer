"""P12: physical-optics (Kirchhoff) check of one reflector near a waist.

The ray (Debye) check of nonparaxial.py needs both waists far (≥ DEBYE_MIN_RAYLEIGH z_R) from powered elements.
A single fold close to a fibre facet (a printed TIR mirror, for example) is inside that distance. Here the incident
Port mode (paraxial Gaussian, exact in position) is sampled on the exact reflector surface and radiated to the
Target plane by the scalar Kirchhoff integral, E(X) ∝ Σ E_in(P) e^{−ik|X−P|}/|X−P| dA(P); the arriving field is
overlapped with the Target mode, η = |⟨E, B⟩|² / (⟨E, E⟩⟨B, B⟩) (normalized by the arriving field, as the paraxial η).

Assumptions: scalar field, perfect reflection (the reflectance is in the loss budget), obliquity factor ≈ 1
(paraxial beams), no multiple reflections. Convergence: two mirror grids must agree to CONVERGENCE.
Cost grows with (mirror points × Target points); a mirror wider than MAX_SAMPLES samples per axis at the
required density is reported Uncomputed.
"""

import math

import numpy as np

CONVERGENCE = 1e-3
MAX_SAMPLES = 401
TARGET_SAMPLES = 61
MAX_TARGET_SAMPLES = 161
TARGET_SPAN = 4.0          # Target plane half-width in 1/e² radii
SAMPLES_PER_WAVE = 3.0     # mirror samples per 2π of the integrand phase at the Target window edge


def _unit(x):
    x = np.asarray(x, float)
    return x / np.linalg.norm(x)


def _surface(mirror, n):
    V, nn, e1, e2, k1, k2, h1, h2 = mirror[:8]
    poly = mirror[8] if len(mirror) > 8 else ()
    u = np.linspace(-h1, h1, n)
    v = np.linspace(-h2, h2, n)
    U, W = np.meshgrid(u, v, indexing='ij')
    H = (k1 * U ** 2 + k2 * W ** 2) / 2
    Hu, Hv = k1 * U, k2 * W
    for m, q, c in poly:
        H = H + c * U ** m * W ** q
        if m:
            Hu = Hu + c * m * U ** (m - 1) * W ** q
        if q:
            Hv = Hv + c * q * U ** m * W ** (q - 1)
    P = np.asarray(V) + U[..., None] * np.asarray(e1) + W[..., None] * np.asarray(e2) + H[..., None] * np.asarray(nn)
    dA = np.sqrt(1 + Hu ** 2 + Hv ** 2) * (u[1] - u[0]) * (v[1] - v[0])
    return P.reshape(-1, 3), dA.ravel()


def _mode(points, position, direction, sagittal, q_t, q_s, k):
    d = _unit(direction)
    s = _unit(sagittal)
    t = np.cross(s, d)
    rel = points - np.asarray(position, float)
    z, x, y = rel @ d, rel @ t, rel @ s
    a, b = q_t + z, q_s + z
    return 1 / np.sqrt(a * b) * np.exp(-1j * k * (x * x / (2 * a) + y * y / (2 * b)) - 1j * k * z)


def _radius(q, k):
    return math.sqrt(-2 / (k * (1 / q).imag))


def _window(source, mirror, target, k):
    """Target-plane half-widths and sample counts (t, s): the window holds both the Target mode and the paraxially
    estimated arriving beam (the overlap is normalized by the arriving field, so all of it must be inside)."""
    V, nn = np.asarray(mirror[0], float), _unit(mirror[1])
    a = float(np.linalg.norm(V - np.asarray(source[0], float)))
    c = float(np.linalg.norm(np.asarray(target[0], float) - V))
    cos = abs(float(_unit(source[1]) @ nn))
    powers = (2 * mirror[4] / max(cos, 1e-6), 2 * mirror[5] * cos)   # Coddington: tangential, sagittal
    out = []
    for q_src, power, q_mode in zip(source[3:5], powers, target[3:5]):
        q = q_src + a
        q = 1 / (1 / q - power)
        w_arr, w_mode = _radius(q + c, k), _radius(q_mode, k)
        half = TARGET_SPAN * max(w_arr, w_mode)
        samples = int(min(MAX_TARGET_SAMPLES, max(TARGET_SAMPLES, math.ceil(2 * half / (min(w_arr, w_mode) / 6)))))
        out.append((half, samples | 1))
    return out


def _eta(source, mirror, target, k, n):
    pts, dA = _surface(mirror, n)
    field = _mode(pts, *source, k) * dA
    pos, d, sag, q_t, q_s = target
    d = _unit(d)
    s = _unit(sag)
    t = np.cross(s, d)
    (ht, nt), (hs, ns) = _window(source, mirror, target, k)
    x = np.linspace(-ht, ht, nt)
    y = np.linspace(-hs, hs, ns)
    X, Y = np.meshgrid(x, y, indexing='ij')
    T = (np.asarray(pos, float) + X[..., None] * t + Y[..., None] * s).reshape(-1, 3)
    E = np.zeros(len(T), complex)
    for i in range(0, len(T), 128):
        r = np.linalg.norm(T[i:i + 128, None, :] - pts[None], axis=-1)
        E[i:i + 128] = (field[None] * np.exp(-1j * k * r) / r).sum(-1)
    B = np.exp(-1j * k * (X.ravel() ** 2 / (2 * q_t) + Y.ravel() ** 2 / (2 * q_s)))
    return float(abs((E * B.conj()).sum()) ** 2 / ((abs(E) ** 2).sum() * (abs(B) ** 2).sum()))


def check_single(source, mirror, target, k):
    """source/target: (position, direction, sagittal axis, q_t, q_s) of the Port modes (q at the Port, z from the
    waist); mirror: a nonparaxial.mirror_tuple. Returns a check record like nonparaxial.check."""
    h = max(mirror[6], mirror[7])
    distance = max(np.linalg.norm(np.asarray(mirror[0]) - np.asarray(p[0])) for p in (source, target))
    # phase of the integrand across the mirror for a Target point at the window edge (the curvature parts cancel
    # at the stationary point): gradient ≈ k·window/distance
    window = max(half for half, _ in _window(source, mirror, target, k))
    gradient = k * window / max(distance, 1e-9)
    n = int(math.ceil(2 * h * gradient / (2 * math.pi) * SAMPLES_PER_WAVE)) | 1
    n = max(n, 101)
    if 1.5 * n > MAX_SAMPLES:
        return {'status': 'Uncomputed', 'reason': f'reflector needs {int(1.5 * n)} samples per axis (> {MAX_SAMPLES})'}
    coarse = _eta(source, mirror, target, k, n)
    fine = _eta(source, mirror, target, k, int(1.5 * n) | 1)
    change = abs(fine - coarse)
    return {'status': 'Computed' if change <= CONVERGENCE else 'Unconverged', 'normalized_mode_overlap': fine,
            'grid_change': change, 'grid': int(1.5 * n) | 1, 'clipped_power_fraction': None,
            'method': (f'physical optics: Port mode on the exact reflector ({int(1.5 * n) | 1}² samples), scalar Kirchhoff '
                       'integral to a Target-plane window holding the arriving beam and the Target mode, overlap with '
                       'the Target mode (P12)'),
            'omits': 'polarization, Fresnel coefficients, obliquity factor (paraxial beams), multiple reflections'}
