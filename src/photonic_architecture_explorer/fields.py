"""P10: sampled Port fields and grating-coupler Ports.

The design engine works with Gaussian Ports (q per principal axis). A Port can now be given

* as a sampled complex field (`field`: a 2D grid across the Port, rows along the sagittal axis, columns along the
  tangential axis, spacing in µm), e.g. exported from a mode solver; or
* as a grating coupler (`grating`): period, effective index, field decay length, grating length and the mode width
  across; the emission angle follows the grating equation and the near field on the grating is an exponentially
  decaying (uniform grating) profile along the waveguide times a Gaussian across. `position_mm` is the centre of the
  coupled beam on the grating; a Target grating is described by the arriving beam (the reverse of its emission).

Either is reduced to the Gaussian that overlaps it best (waist and wavefront curvature per axis, lateral offset and
tilt); the Port is redefined on that Gaussian (position, direction, MFD, curvature), and the fraction of the field
in it (`content` = max |⟨E, G⟩|² / (⟨E, E⟩⟨G, G⟩)) is carried to the loss budget as a separate item. The design then
couples the fitted Gaussians; what the higher-order part of a field does is not followed (for an exactly Gaussian
field the content is 1 and nothing changes).
"""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import minimize

MAX_SAMPLES = 512 * 512
GRATING_SAMPLES = 257


class FieldError(ValueError):
    pass


def overlap(E, G, area):
    num = abs(np.sum(E * np.conj(G)) * area) ** 2
    return float(num / (np.sum(abs(E) ** 2) * area * np.sum(abs(G) ** 2) * area))


def _gaussian(t, s, k, p):
    wt, ws, ct, cs, t0, s0, at, as_ = p
    dt, ds = t - t0, s - s0
    return np.exp(-(dt / wt) ** 2 - (ds / ws) ** 2 - 1j * k * (0.5 * ct * dt ** 2 + 0.5 * cs * ds ** 2 + at * t + as_ * s))


def fit_gaussian(E, step_t, step_s, wavelength, index):
    """Best-overlap Gaussian of a sampled field E[s, t] (complex, rows = sagittal) with grid spacings in metres.
    Returns waist radii at the plane (w_t, w_s), wavefront curvature 1/R (t, s), centroid offset (t, s),
    tilt angles (t, s) and the content. Phase convention e^{−ikz}: a tilt θ toward +t is e^{−ikθt}."""
    E = np.asarray(E, complex)
    if E.ndim != 2 or E.size > MAX_SAMPLES or min(E.shape) < 8:
        raise FieldError(f'field must be a 2D grid of at least 8 × 8 and at most {MAX_SAMPLES} samples')
    ns, nt = E.shape
    t = (np.arange(nt) - (nt - 1) / 2) * step_t
    s = (np.arange(ns) - (ns - 1) / 2) * step_s
    T, S = np.meshgrid(t, s)
    area = step_t * step_s
    I = abs(E) ** 2
    P = I.sum()
    if not P > 0:
        raise FieldError('field has no power')
    k = 2 * math.pi * index / wavelength
    t0, s0 = (I * T).sum() / P, (I * S).sum() / P
    wt = 2 * math.sqrt(max((I * (T - t0) ** 2).sum() / P, (step_t / 2) ** 2))
    ws = 2 * math.sqrt(max((I * (S - s0) ** 2).sum() / P, (step_s / 2) ** 2))
    # local wave vector from the field (no phase unwrapping): k_t = −Im(E* ∂E/∂t)/|E|² = k(c_t (t − t0) + a_t)
    with np.errstate(invalid='ignore', divide='ignore'):
        gt = -np.imag(np.conj(E) * np.gradient(E, step_t, axis=1)) / np.maximum(I, 1e-300)
        gs = -np.imag(np.conj(E) * np.gradient(E, step_s, axis=0)) / np.maximum(I, 1e-300)
    w = I / P
    keep = w > 1e-6 * w.max()
    def linfit(x, y):
        x, y, ww = x[keep], y[keep], w[keep]
        xm, ym = (ww * x).sum() / ww.sum(), (ww * y).sum() / ww.sum()
        var = (ww * (x - xm) ** 2).sum()
        slope = (ww * (x - xm) * (y - ym)).sum() / var if var > 0 else 0.0
        return slope, ym - slope * xm
    st_, it_ = linfit(T, gt)
    ss_, is_ = linfit(S, gs)
    ct, cs = st_ / k, ss_ / k
    at, as_ = (it_ + st_ * t0) / k, (is_ + ss_ * s0) / k   # k(c(t − t0) + a) = k c t + (k a − k c t0)
    p0 = np.array([wt, ws, ct, cs, t0, s0, at, as_])
    scale = np.array([wt, ws, 1 / max(wt, ws) ** 2 * 1e-3 + abs(ct) + 1e-3, 1 / max(wt, ws) ** 2 * 1e-3 + abs(cs) + 1e-3,
                      wt, ws, 1e-3, 1e-3])
    scale[2] = scale[3] = max(scale[2], scale[3], wavelength / (math.pi * index * max(wt, ws) ** 2))
    def cost(x):
        p = p0 + x * scale
        if p[0] <= 0 or p[1] <= 0:
            return 1.0
        return -overlap(E, _gaussian(T, S, k, p), area)
    # coarse fit on a decimated grid (≤ 128 samples per axis), then polish on the full grid
    ft, fs = max(1, nt // 128), max(1, ns // 128)
    Ec, Tc, Sc = E[::fs, ::ft], T[::fs, ::ft], S[::fs, ::ft]
    def coarse(x):
        p = p0 + x * scale
        if p[0] <= 0 or p[1] <= 0:
            return 1.0
        return -overlap(Ec, _gaussian(Tc, Sc, k, p), area * ft * fs)
    x = np.zeros(8)
    if ft > 1 or fs > 1:
        x = minimize(coarse, x, method='Nelder-Mead',
                     options={'xatol': 1e-6, 'fatol': 1e-10, 'maxiter': 4000, 'adaptive': True}).x
    run = minimize(cost, x, method='Nelder-Mead',
                   options={'xatol': 1e-7, 'fatol': 1e-11, 'maxiter': 1500 if ft * fs > 1 else 6000, 'adaptive': True})
    p = p0 + run.x * scale
    content = -run.fun
    if not content > 0:
        raise FieldError('no Gaussian overlaps the field')
    return {'waist_radius_m': (float(p[0]), float(p[1])), 'curvature_per_m': (float(p[2]), float(p[3])),
            'offset_m': (float(p[4]), float(p[5])), 'tilt_rad': (float(p[6]), float(p[7])), 'content': float(content),
            'moments_radius_m': (float(wt), float(ws)), 'samples': [int(nt), int(ns)]}


def grating_angle(period, n_eff, wavelength, n_cover, order=-1):
    """Emission angle from the surface normal (positive toward the waveguide's propagation direction):
    n_cover sin θ = n_eff + m λ / Λ."""
    sin = (n_eff + order * wavelength / period) / n_cover
    if abs(sin) >= 1:
        raise FieldError(f'grating order {order} does not radiate into the cover (sin θ = {sin:.3f})')
    return math.asin(sin)


def grating_field(theta, decay, length, mfd_across, step=None):
    """Near field of a uniform grating projected onto the plane transverse to the emitted beam: along the waveguide
    E ∝ exp(−u / L_d) for 0 ≤ u ≤ L_g (field decay length L_d), t = u cos θ; across a Gaussian of the given MFD.
    Returns (E[s, t], step_t, step_s)."""
    c = math.cos(theta)
    span = length * c
    w = mfd_across / 2
    step_t = step or min(span / (GRATING_SAMPLES - 1), decay * c / 40)   # ≥ 40 samples per decay length
    margin = 0.15 * span
    t = np.arange(-margin, span + margin + 0.5 * step_t, step_t)
    step_s = 2.5 * w / 40
    s = np.arange(-60, 61) * step_s
    u = t / c
    along = np.where((u >= 0) & (u <= length), np.exp(-u / decay), 0.0)
    E = np.outer(np.exp(-(s / w) ** 2), along)
    # centre the grid on the emitted beam (the fit reports the centroid offset from the grating start)
    return E, step_t, step_s, float(t[0] + (len(t) - 1) / 2 * step_t)


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _num(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi


def _vec3(v):
    return isinstance(v, list) and len(v) == 3 and all(_num(x, -1e9, 1e9) for x in v) and sum(x * x for x in v) > 1e-12


def validate(document):
    """Issues of the P10 `field` / `grating` Port specifications (before they are resolved)."""
    issues = []
    for name, p in ((document.get('ports') or {}) if isinstance(document.get('ports'), dict) else {}).items():
        if not isinstance(p, dict):
            continue
        path = f'ports.{name}'
        if p.get('field') is not None and p.get('grating') is not None:
            issues.append({'path': path, 'message': 'field와 grating 중 하나만 줍니다'})
        f = p.get('field')
        if f is not None:
            if not isinstance(f, dict) or set(f) - {'re', 'im', 'step_t_um', 'step_s_um', 'source'}:
                issues.append({'path': f'{path}.field', 'message': 're, im(선택), step_t_um, step_s_um, source(선택)'})
                continue
            for key in ('step_t_um', 'step_s_um'):
                if not _num(f.get(key), 1e-4, 1e3):
                    issues.append({'path': f'{path}.field.{key}', 'message': '0.0001~1000 µm'})
            try:
                re = np.asarray(f.get('re'), float)
                im = np.asarray(f['im'], float) if f.get('im') is not None else np.zeros_like(re)
                ok = re.ndim == 2 and re.shape == im.shape and min(re.shape) >= 8 and re.size <= MAX_SAMPLES \
                    and np.isfinite(re).all() and np.isfinite(im).all()
            except (TypeError, ValueError):
                ok = False
            if not ok:
                issues.append({'path': f'{path}.field.re', 'message': f'같은 크기의 2D 수 배열(행 = Sagittal, 열 = Tangential), 8×8 이상 {MAX_SAMPLES} 이하'})
        g = p.get('grating')
        if g is not None:
            keys = {'period_um', 'n_eff', 'decay_length_um', 'length_um', 'mfd_across_um', 'surface_normal',
                    'waveguide_direction', 'order', 'source'}
            if not isinstance(g, dict) or set(g) - keys:
                issues.append({'path': f'{path}.grating', 'message': f'허용 항목: {", ".join(sorted(keys))}'})
                continue
            for key, lo, hi in (('period_um', 0.05, 20), ('n_eff', 1.0, 4.0), ('decay_length_um', 0.5, 1000),
                                ('length_um', 1, 2000), ('mfd_across_um', 0.5, 200)):
                if not _num(g.get(key), lo, hi):
                    issues.append({'path': f'{path}.grating.{key}', 'message': f'{lo}~{hi}'})
            for key in ('surface_normal', 'waveguide_direction'):
                if not _vec3(g.get(key)):
                    issues.append({'path': f'{path}.grating.{key}', 'message': '0이 아닌 3차원 벡터'})
            if 'order' in g and g['order'] not in (-1, -2, 1):
                issues.append({'path': f'{path}.grating.order', 'message': '-1, -2 또는 1'})
    return issues


def resolve(document):
    """Replace `field` / `grating` Ports by their best-overlap Gaussian. Returns (document copy, info per Port)."""
    import copy
    ports = document.get('ports') or {}
    if not any(isinstance(p, dict) and (p.get('field') or p.get('grating')) for p in ports.values()):
        return document, {}
    doc = copy.deepcopy(document)
    wavelength = doc['wavelength_nm'] * 1e-9
    info = {}
    for name, p in doc['ports'].items():
        spec_f, spec_g = p.pop('field', None), p.pop('grating', None)
        if not (spec_f or spec_g):
            continue
        block = doc.get('medium_block')
        n = block['index'] if p.get('medium') == 'block' and block else doc['ambient_index']
        record = {'kind': 'grating' if spec_g else 'field'}
        if spec_g:
            normal, wg = _unit(spec_g['surface_normal']), _unit(spec_g['waveguide_direction'])
            wg = _unit(wg - (wg @ normal) * normal)
            theta = grating_angle(spec_g['period_um'] * 1e-6, spec_g['n_eff'], wavelength, n, spec_g.get('order', -1))
            direction = math.cos(theta) * normal + math.sin(theta) * wg
            sag = _unit(np.cross(normal, wg))
            tan = _unit(np.cross(sag, direction))     # in the plane of the normal and the waveguide
            E, st, ss, centre = grating_field(theta, spec_g['decay_length_um'] * 1e-6, spec_g['length_um'] * 1e-6,
                                              spec_g['mfd_across_um'] * 1e-6)
            fit = fit_gaussian(E, st, ss, wavelength, n)
            # `position_mm` is the centre of the coupled beam on the grating; the grating starts u_centre before it
            u_centre = (centre + fit['offset_m'][0]) / math.cos(theta)
            if direction @ normal < 0:
                raise FieldError(f'{name}: emitted beam goes into the substrate')
            # a Target Port is described by the arriving beam: the reverse of what the grating emits (reciprocity)
            arriving = -direction if name == 'target' else direction
            record.update({'emission_angle_deg': math.degrees(theta), 'emission_direction': direction.tolist(),
                           'grating_start_before_centre_um': u_centre * 1e6, 'tangential_axis': tan.tolist()})
            p['direction'] = arriving.tolist()
            p['sagittal_axis'] = sag.tolist()
            tilt = 0.0
        else:
            E = np.asarray(spec_f['re'], float) + 1j * np.asarray(spec_f.get('im') or np.zeros_like(spec_f['re']), float)
            fit = fit_gaussian(E, spec_f['step_t_um'] * 1e-6, spec_f['step_s_um'] * 1e-6, wavelength, n)
            d = _unit(p['direction'])
            sag = _unit(p['sagittal_axis'])
            tan = _unit(np.cross(sag, d))
            pos = np.asarray(p['position_mm'], float) * 1e-3 + fit['offset_m'][0] * tan + fit['offset_m'][1] * sag
            p['position_mm'] = (pos * 1e3).tolist()
            tilt = math.hypot(*fit['tilt_rad'])
            if tilt > 1e-6:   # the fitted beam axis: tilt toward +t / +s
                d_new = _unit(d + fit['tilt_rad'][0] * tan + fit['tilt_rad'][1] * sag)
                p['direction'] = d_new.tolist()
                p['sagittal_axis'] = _unit(sag - (sag @ d_new) * d_new).tolist()
        p['mfd_um'] = [2 * fit['waist_radius_m'][0] * 1e6, 2 * fit['waist_radius_m'][1] * 1e6]
        # Gaussian wavefront curvature 1/R at the Port plane (positive: diverging, as wavefront_curvature_per_m)
        p['wavefront_curvature_per_m'] = [fit['curvature_per_m'][0], fit['curvature_per_m'][1]]
        record.update({'content': fit['content'], 'content_db': -10 * math.log10(fit['content']),
                       'mfd_um': p['mfd_um'], 'wavefront_curvature_per_m': p['wavefront_curvature_per_m'],
                       'offset_um': [v * 1e6 for v in fit['offset_m']], 'tilt_mrad': [v * 1e3 for v in fit['tilt_rad']],
                       'tilt_applied_mrad': tilt * 1e3, 'samples': fit['samples'],
                       'position_mm': p['position_mm'], 'direction': p['direction']})
        p.setdefault('label', f'{name} ({record["kind"]})')
        info[name] = record
    return doc, info
