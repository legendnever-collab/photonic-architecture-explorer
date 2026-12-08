"""P12: lens shape tolerances of a close-lens pair, on the near-field check itself.

The close-lens Family is accepted on the radial field check (P7a, `wave.coupling`). Here the selected pair's lens
shapes are perturbed and the same field check is run again (same window; ≈ 0.01–0.1 s per run), so the result
includes everything that check models (aberrations, clipping at the clear radius, near-field propagation).

Terms (each lens separately; uniform ± tolerance, independent):

* radius: relative curvature error of each curved surface, c → c(1 + δ)  (δR/R ≈ −δ)
* conic: κ → κ + Δκ of each curved surface
* form: surface figure error as a rotationally symmetric r⁴ sag deviation of amplitude e at the clear radius
  (Δz = e·(r/R)⁴; the shape is an assumption, the amplitude a PV class value)
* vertex: lens centre thickness (singlets: the face farther from the Port moves), body length (bonded lens) or GRIN
  length. A lens formed in a block face keeps its rim on the face, so it has no separate vertex term.
* gradient: relative error of the GRIN gradient g
* shrinkage (optional): isotropic shrink of the lens body about its base (z, radius ×(1 − s); c, a_i rescaled)

When a term breaks the lens before the loss reaches 1 dB (e.g. the faces of a singlet overlap), the tolerance reported
is the largest value found that still gives a valid lens, marked as a geometry limit.

Results: the loss at the tolerance edge of each term alone, the ±1 dB tolerance of each term alone (loss ∝ x²
estimate refined once on the field check), and a Monte Carlo over all terms together (loss relative to the nominal
η at the same sampling). Lens placement (decentre, tilt) is not here: see the array Monte Carlo (P8).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from . import parallel, wave
from .gaussian import DomainError

DEFAULTS = {'radius_pct': 1.0, 'conic': 0.05, 'vertex_um': 1.0, 'form_pv_um': 0.3, 'shrinkage_pct': 0.0, 'samples': 100}
SOURCES = {
    'radius_pct': ('assumed', ''),
    'conic': ('assumed', ''),
    'vertex_um': ('assumed', ''),
    'form_pv_um': ('literature', 'L. Gao et al., Opt. Precision Eng. 33, 75 (2025): moulded aspherical MLA form error PV '
                                 '0.22–0.38 µm (class value used for every process; r⁴ shape assumed)'),
    'shrinkage_pct': ('setting', '0 = shrinkage compensated in the master/mould'),
    'samples': ('setting', ''),
}
SEED = 20261206
LIMIT_FACTOR = 50.0     # ±1 dB tolerance reported as "> 50 × the assumed tolerance" beyond this
ONE_DB_STEPS = 10
ONE_DB_ACCURACY = 0.05  # dB
TERM_KO = {'radius': '곡률 반경', 'conic': 'Conic', 'form': '형상 오차(r⁴ PV)', 'vertex': '두께·높이',
           'gradient': 'GRIN 굴절률 기울기', 'shrinkage': '등방 수축'}
UNIT = {'radius': '%', 'conic': '', 'form': 'µm', 'vertex': 'µm', 'gradient': '%', 'shrinkage': '%'}


def _curved(e):
    return isinstance(e, wave.Surface) and (e.curvature != 0 or any(a != 0 for a in e.aspheric))


def terms_of(side, name, tol):
    """[(key, lens, surface index or None, tolerance in SI / fraction)] for one SideDesign."""
    out = []
    if side.form == 'none':
        return out
    if side.form == 'grin':
        if tol['radius_pct'] > 0:
            out.append(('gradient', name, 0, tol['radius_pct'] / 100))
        if tol['vertex_um'] > 0:
            out.append(('vertex', name, None, tol['vertex_um'] * 1e-6))
        return out
    curved = [i for i, e in enumerate(side.surfaces) if _curved(e)]
    for i in curved:
        if tol['radius_pct'] > 0:
            out.append(('radius', name, i, tol['radius_pct'] / 100))
        if tol['conic'] > 0:
            out.append(('conic', name, i, tol['conic']))
        if tol['form_pv_um'] > 0:
            out.append(('form', name, i, tol['form_pv_um'] * 1e-6))
    if tol['vertex_um'] > 0 and side.form != 'surface' and curved:
        out.append(('vertex', name, None, tol['vertex_um'] * 1e-6))
    if tol['shrinkage_pct'] > 0 and curved:
        out.append(('shrinkage', name, None, tol['shrinkage_pct'] / 100))
    return out


def perturb(side, changes):
    """SideDesign with [(key, surface index, value)] applied; returns (side, extra trim)."""
    if not changes:
        return side, 0.0
    surfaces = list(side.surfaces)
    trim = 0.0
    lens_surfaces = [i for i, e in enumerate(surfaces) if isinstance(e, wave.Surface)]
    for key, i, x in changes:
        if key == 'gradient':
            g = surfaces[0]
            surfaces[0] = dataclasses.replace(g, g=g.g * (1 + x))
        elif key == 'vertex' and side.form == 'grin':
            trim += x
        elif key == 'radius':
            e = surfaces[i]
            surfaces[i] = dataclasses.replace(e, curvature=e.curvature * (1 + x))
        elif key == 'conic':
            e = surfaces[i]
            surfaces[i] = dataclasses.replace(e, conic=e.conic + x)
        elif key == 'form':
            e = surfaces[i]
            asph = list(e.aspheric) or [0.0]
            asph[0] += x / e.radius ** 4
            surfaces[i] = dataclasses.replace(e, aspheric=tuple(asph))
        elif key == 'vertex':
            j = max(lens_surfaces, key=lambda k: surfaces[k].z)   # the face farther from the Port
            surfaces[j] = dataclasses.replace(surfaces[j], z=surfaces[j].z + x)
        elif key == 'axial':       # P13 edit tool: the whole lens moves along the axis (side frame z)
            for k, e in enumerate(surfaces):
                if hasattr(e, 'z'):
                    surfaces[k] = dataclasses.replace(e, z=e.z + x)
        elif key == 'shrinkage':
            f = 1 - x
            base = side.extent[0]
            for k in lens_surfaces:
                e = surfaces[k]
                surfaces[k] = dataclasses.replace(
                    e, z=base + (e.z - base) * f, curvature=e.curvature / f, radius=e.radius * f,
                    aspheric=tuple(a * f ** (1 - 2 * (n + 2)) for n, a in enumerate(e.aspheric)))
    return dataclasses.replace(side, surfaces=surfaces), trim


def _eta_job(lay, a, b, trim, q_s, q_t, widest):
    """Pool job: field-check η of one perturbed pair (None if the check cannot follow it)."""
    from .closelens import assemble
    try:
        _, stack = assemble(lay, a, b, trim)
        return wave.coupling(stack, lay.wavelength, q_s, q_t, widest)['eta']
    except (DomainError, ValueError, FloatingPointError):
        return None


def _job(base, terms, values):
    lay, a, b, trim, q_s, q_t, widest = base
    changes = {'source': [], 'target': []}
    for (key, lens, i, _), x in zip(terms, values):
        if x:
            changes[lens].append((key, i, x))
    a2, da = perturb(a, changes['source'])
    b2, db = perturb(b, changes['target'])
    return lay, a2, b2, (trim[0] + da, trim[1] + db), q_s, q_t, widest


def _loss(eta, eta0):
    return float('inf') if not eta or eta <= 0 else -10 * math.log10(eta / eta0)


def study(lay, a, b, trim, tolerances=None):
    from .closelens import _port_q, _widest
    tol = {**DEFAULTS, **(tolerances or {})}
    q_s = _port_q(lay.q_source, lay.n_source, a.n_port)
    q_t = _port_q(lay.q_target, lay.n_target, b.n_port)
    base = (lay, a, b, tuple(trim), q_s, q_t, _widest(lay, a, b, trim))
    terms = terms_of(a, 'source', tol) + terms_of(b, 'target', tol)
    if not terms:
        return {'status': 'Uncomputed', 'reason': 'no lens surface to perturb (bare Ports or every tolerance 0)'}
    eta0 = _eta_job(*base)
    if not eta0:
        raise DomainError('field check failed on the nominal pair')
    n = len(terms)
    # each term alone at ±tolerance
    edge = [_job(base, terms, [s * t[3] if j == i else 0.0 for j, t in enumerate(terms)])
            for i in range(n) for s in (-1, 1)]
    etas = parallel.pmap(_eta_job, edge)
    at_edge = [(_loss(etas[2 * i], eta0), _loss(etas[2 * i + 1], eta0)) for i in range(n)]
    # ±1 dB tolerance of each term alone: root of worst(±x) = 1 dB on the field check. The search keeps a bracket
    # (largest x below 1 dB, smallest above); the next x is the log-log secant through the bracket ends, or the
    # geometric midpoint when the secant leaves the bracket (the loss need not be monotonic or quadratic). All
    # terms of a round go to the pool together. Not converged after ONE_DB_STEPS: the largest x found below 1 dB.
    below = [(terms[i][3], max(at_edge[i])) if max(at_edge[i]) < 1 else None for i in range(n)]
    above = [None if max(at_edge[i]) < 1 else (terms[i][3], max(at_edge[i])) for i in range(n)]
    one_db, beyond, converged, checked, active = [None] * n, [False] * n, [False] * n, [None] * n, []
    invalid = [any(e is None for e in etas[2 * i:2 * i + 2]) for i in range(n)]   # the shape itself breaks (overlap)
    for i, (lm, lp) in enumerate(at_edge):
        worst = max(lm, lp)
        if not math.isfinite(worst) or worst >= 1:
            active.append((i, terms[i][3] * (math.sqrt(1 / worst) if math.isfinite(worst) and worst > 0 else 0.5)))
        elif worst > 1e-9:
            active.append((i, min(terms[i][3] * math.sqrt(1 / worst), LIMIT_FACTOR * terms[i][3])))
        else:
            beyond[i] = True
    for _ in range(ONE_DB_STEPS):
        if not active:
            break
        jobs = [_job(base, terms, [s * x if j == i else 0.0 for j in range(n)]) for i, x in active for s in (-1, 1)]
        got = parallel.pmap(_eta_job, jobs)
        nxt = []
        for k, (i, x) in enumerate(active):
            broken = got[2 * k] is None or got[2 * k + 1] is None
            worst = max(_loss(got[2 * k], eta0), _loss(got[2 * k + 1], eta0))
            worst = min(worst, 1e3) if math.isfinite(worst) else 1e3
            if abs(worst - 1) <= ONE_DB_ACCURACY and not broken:
                one_db[i], converged[i], checked[i] = x, True, worst
                continue
            if worst < 1:
                if below[i] is None or x > below[i][0]:
                    below[i] = (x, worst)
            elif above[i] is None or x < above[i][0]:
                above[i] = (x, worst)
                invalid[i] = broken
            limit = LIMIT_FACTOR * terms[i][3]
            if above[i] is None:                       # still below 1 dB: extrapolate upwards
                xl, ll = below[i]
                if xl >= limit * (1 - 1e-9):
                    beyond[i] = True
                    continue
                x_new = min(xl * (math.sqrt(1 / ll) if ll > 1e-12 else 10.0), xl * 10, limit)
            elif below[i] is None:                     # above 1 dB already at the smallest x tried: go down
                xh, lh = above[i]
                x_new = xh * max(math.sqrt(1 / lh), 0.1)
            else:
                (xl, ll), (xh, lh) = below[i], above[i]
                mid = math.sqrt(xl * xh)
                if ll > 1e-12 and lh != ll:
                    slope = (math.log(lh) - math.log(ll)) / (math.log(xh) - math.log(xl))
                    x_new = xl * math.exp(-math.log(ll) / slope) if slope > 0 else mid
                    if not xl < x_new < xh:
                        x_new = mid
                else:
                    x_new = mid
            nxt.append((i, x_new))
        active = nxt
    for i, _ in active:        # not converged: the largest x known to stay below 1 dB (conservative)
        if below[i] is not None:
            one_db[i], checked[i] = below[i]
    # Monte Carlo: all terms together
    rng = np.random.default_rng(SEED)
    samples = int(tol['samples'])
    draws = rng.uniform(-1, 1, size=(samples, n)) * np.array([t[3] for t in terms])
    mc = parallel.pmap(_eta_job, [_job(base, terms, list(row)) for row in draws])
    losses = np.array([_loss(e, eta0) for e in mc])
    finite = losses[np.isfinite(losses)]
    scale = {'radius': 100, 'gradient': 100, 'shrinkage': 100, 'conic': 1, 'form': 1e6, 'vertex': 1e6}
    rows = []
    faces = {lens: [i for i, e in enumerate(side.surfaces) if _curved(e)] for lens, side in (('source', a), ('target', b))}
    for i, (key, lens, idx, t) in enumerate(terms):
        # curved faces counted from the Port side (side frame z), e.g. 'face 1/2'
        label = None if idx is None or key == 'gradient' else f'면 {faces[lens].index(idx) + 1}/{len(faces[lens])}'
        rows.append({'term': key, 'term_ko': TERM_KO[key], 'lens': lens, 'surface': label, 'unit': UNIT[key],
                     'tolerance': t * scale[key], 'loss_db_at_tolerance': max(at_edge[i]),
                     'loss_db_minus_plus': list(at_edge[i]),
                     'one_db_tolerance': None if one_db[i] is None else one_db[i] * scale[key],
                     'one_db_beyond_limit': beyond[i], 'one_db_converged': converged[i], 'one_db_check_db': checked[i],
                     # not converged because the perturbed lens is no longer a valid shape (faces overlap, check fails)
                     'one_db_limit': 'geometry' if (not converged[i] and invalid[i]) else None})
    dominant = max(rows, key=lambda r: r['loss_db_at_tolerance'] if math.isfinite(r['loss_db_at_tolerance']) else 1e9)
    return {
        'status': 'Computed', 'nominal_eta': eta0, 'terms': rows, 'dominant': dominant,
        'tolerances': {k: {'value': tol[k], 'provenance': SOURCES[k][0], 'source': SOURCES[k][1]} for k in DEFAULTS},
        'monte_carlo': {'samples': samples, 'failed': int(samples - finite.size),
                        'median_db': float(np.median(losses)), 'p90_db': float(np.percentile(losses, 90)),
                        'p99_db': float(np.percentile(losses, 99)), 'max_db': float(np.max(losses)),
                        'yield_1db': float(np.mean(losses <= 1.0)), 'yield_0p5db': float(np.mean(losses <= 0.5))},
        'method': ('near-field check (P7a radial angular spectrum + surface slabs) on the perturbed lens shapes, '
                   'same window as the nominal; loss relative to the nominal η at the same sampling; uniform ± '
                   'tolerances, independent terms'),
        'omits': 'lens placement (P8 array Monte Carlo), non-rotational shape errors (astigmatism, coma), roughness, '
                 'index error of the lens material',
    }
