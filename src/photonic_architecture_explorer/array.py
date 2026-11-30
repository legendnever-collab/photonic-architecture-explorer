"""P6a: multi-channel arrays (e.g. a fibre array unit, FAU, to a PIC edge-coupler array).

The single-channel design is the centre channel. Channel j sits at offset (j − (N−1)/2)·pitch along the array
axis of each Port (default: the Port sagittal axis; the Target axis defaults to the same world direction, so that
the whole array is a translation of the centre channel). Two ways to build the optics are evaluated with the same
non-paraxial overlap as the single-channel check (`nonparaxial.overlap`, clipped power reported separately):

* **shared** — one set of reflectors / lenses for all channels, widened along the array axis. Off-axis channels
  meet the curved surfaces off-centre (tilt, astigmatism), so η varies across the array.
* **per-channel** — one copy of the optics per channel, each translated with its channel (an array of identical
  elements). η is that of the centre channel, provided each element fits within one pitch; elements wider than the
  pitch are truncated to ±pitch/2 and the lost power is counted (it spills towards the neighbour channel).

Crosstalk is the overlap of a channel's beam with the neighbouring Target mode (shared optics), or the spill of a
truncated element into the neighbour (upper bound, per-channel). Polarisation, coatings and fibre-core position
errors of the array are not modelled.
"""

from __future__ import annotations

import math

import numpy as np

from . import nonparaxial
from .gaussian import DomainError

ARRAY_GRID = 97          # direction grid per channel (the single-channel check converges at 129–257)
GAP_M = 2e-6             # kept between neighbouring per-channel elements
MAX_CHANNELS = 32


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def offsets(spec, ports):
    """[(source offset, target offset)] in metres for every channel, and the two array axes."""
    n = int(spec['channels'])
    p_s = spec['pitch_um'] * 1e-6
    p_t = (spec.get('target_pitch_um') or spec['pitch_um']) * 1e-6
    a_s = _unit(spec['source_axis']) if spec.get('source_axis') else _unit(ports.source.sagittal)
    a_t = _unit(spec['target_axis']) if spec.get('target_axis') else a_s
    centre = (n - 1) / 2
    return [((j - centre) * p_s * a_s, (j - centre) * p_t * a_t) for j in range(n)], a_s, a_t


def _widened(elements, axis, span):
    """Shared optics: every element widened by `span` on both sides along the array axis."""
    out = []
    for e in elements:
        if isinstance(e[0], str):  # refracting surface
            e = list(e)
            profile = e[9] if len(e) > 9 else None
            if profile is None:
                e[8] = e[8] + span
            else:
                along = abs(float(np.dot(profile, axis)))
                e[8] = e[8] + span * along
                e[10] = (e[10] or e[8]) + span * math.sqrt(max(0.0, 1 - along ** 2))
            out.append(tuple(e))
        else:  # reflector (vertex, n, e1, e2, κ1, κ2, h1, h2, poly)
            h1 = e[6] + span * abs(float(np.dot(e[2], axis)))
            h2 = e[7] + span * abs(float(np.dot(e[3], axis)))
            out.append((*e[:6], h1, h2, *e[8:]))
    return out


def _clipped(elements, axis, half):
    """Per-channel optics: every element truncated to ±half along the array axis (where it is wider)."""
    out = []
    widest = []
    for e in elements:
        if isinstance(e[0], str):
            e = list(e)
            profile = e[9] if len(e) > 9 else None
            if profile is None:
                widest.append(e[8])
                e[8] = min(e[8], half)  # a round lens cut to the pitch: conservative (a square cut keeps more)
            else:
                along = abs(float(np.dot(profile, axis)))
                if along > 0.7:
                    widest.append(e[8])
                    e[8] = min(e[8], half)
                else:
                    widest.append(e[10] or e[8])
                    e[10] = min(e[10] or e[8], half)
            out.append(tuple(e))
        else:
            c1, c2 = abs(float(np.dot(e[2], axis))), abs(float(np.dot(e[3], axis)))
            extent = e[6] * c1 + e[7] * c2  # half-width of the patch along the array axis
            widest.append(extent)
            h1 = min(e[6], half / c1) if c1 > 1e-6 else e[6]
            h2 = min(e[7], half / c2) if c2 > 1e-6 else e[7]
            out.append((*e[:6], h1, h2, *e[8:]))
    return out, max(widest) if widest else 0.0


def _eta(args, elements, ds, dt, grid=ARRAY_GRID):
    a = list(args)
    a[2] = np.asarray(args[2], float) + ds
    a[6] = np.asarray(args[6], float) + dt
    r = nonparaxial.overlap(*a[:8], elements, *a[8:], grid=grid)
    return r['eta'], r['clipped_power_fraction']


def _landing(args, elements, ds):
    """World position and transverse direction (target basis) where the chief ray of a shifted Source lands."""
    p_s, d_s = np.asarray(args[2], float) + ds, np.asarray(args[3], float)
    p_t, a_t, d_t = np.asarray(args[6], float), np.asarray(args[5], float), np.asarray(args[7], float)
    ray = nonparaxial.trace_bundle(p_s, d_s[None, :], elements, p_t, a_t, d_t)
    if not ray['alive'][0]:
        return None
    return p_t + a_t @ ray['x'][0], ray['u'][0]


def _db(x):
    return -10 * math.log10(max(x, 1e-300))


def study(system, spec, ports):
    """Shared and per-channel evaluation of an array built around one designed candidate (its alignment System)."""
    pairs, a_s, a_t = offsets(spec, ports)
    n = len(pairs)
    args = system.args
    nominal = system.elements()
    span = float(np.linalg.norm(pairs[-1][0]))
    try:
        eta0, clip0 = _eta(args, nominal, np.zeros(3), np.zeros(3))
    except DomainError as exc:
        return {'status': 'Uncomputed', 'reason': str(exc)}
    shared_elements = _widened(nominal, a_s, span)
    targets = [dt for _, dt in pairs]
    # where the shared optics image each channel: chief-ray landing on the Target plane
    imaging = []
    for j, (ds, dt) in enumerate(pairs):
        hit = _landing(args, shared_elements, ds)
        if hit is None:
            imaging.append(None)
            continue
        point, u = hit
        imaging.append({'channel': j + 1, 'landing_um': float(np.dot(point - np.asarray(args[6]), a_t) * 1e6),
                        'specified_um': float(np.dot(dt, a_t) * 1e6),
                        'chief_angle_mrad': float(np.linalg.norm(u) * 1e3)})
    good = [m for m in imaging if m]
    # each Source channel goes to the nearest Target channel (an imaging relay may reverse the order)
    rows = []
    for j, (ds, _) in enumerate(pairs):
        m = imaging[j]
        k = j if m is None else int(np.argmin([abs(m['landing_um'] - np.dot(t, a_t) * 1e6) for t in targets]))
        try:
            eta, clip = _eta(args, shared_elements, ds, targets[k])
        except DomainError:
            eta, clip = 0.0, 1.0
        rows.append({'channel': j + 1, 'target_channel': k + 1, 'offset_um': float(np.dot(ds, a_s) * 1e6), 'eta': eta,
                     'clipped': clip, 'eta_total': eta * (1 - clip), 'loss_db': _db(eta * (1 - clip))})
    worst = min(r['eta_total'] for r in rows)
    mapped = [r['target_channel'] for r in rows]
    order = 'same' if mapped == list(range(1, n + 1)) else 'reversed' if mapped == list(range(n, 0, -1)) else 'mixed'
    # crosstalk: the outermost and the centre channel into the Target channel next to their own
    crosstalk = []
    for j in sorted({0, n // 2}):
        own = rows[j]['target_channel'] - 1
        k = own + 1 if own + 1 < n else own - 1
        if k < 0 or k == own:
            continue
        try:
            eta, clip = _eta(args, shared_elements, pairs[j][0], targets[k], grid=65)
            crosstalk.append({'from': j + 1, 'to': k + 1, 'coupling': eta * (1 - clip), 'db': -_db(eta * (1 - clip))})
        except DomainError:
            crosstalk.append({'from': j + 1, 'to': k + 1, 'coupling': 0.0, 'db': None})
    magnification = None
    if len(good) >= 2:
        xs = np.array([np.dot(pairs[m['channel'] - 1][0], a_s) * 1e6 for m in good])
        ys = np.array([m['landing_um'] for m in good])
        magnification = float(np.polyfit(xs, ys, 1)[0])
    matched = []  # η if the Target array were placed where the chief rays land (same Port direction)
    for j, (ds, dt) in enumerate(pairs):
        m = imaging[j]
        if m is None:
            matched.append(0.0)
            continue
        try:
            eta, clip = _eta(args, shared_elements, ds, a_t * m['landing_um'] * 1e-6)
            matched.append(eta * (1 - clip))
        except DomainError:
            matched.append(0.0)
    for row, value, m in zip(rows, matched, imaging):
        row['eta_matched'] = value
        if m:
            row.update({'landing_um': m['landing_um'], 'chief_angle_mrad': m['chief_angle_mrad']})
    shared = {'channels': rows, 'worst_eta': worst, 'best_eta': max(r['eta_total'] for r in rows),
              'uniformity_db': _db(worst) - min(r['loss_db'] for r in rows), 'crosstalk': crosstalk,
              'widened_by_um': span * 1e6, 'magnification': magnification,
              'implied_target_pitch_um': abs(magnification) * spec['pitch_um'] if magnification is not None else None,
              'image_inverted': bool(magnification is not None and magnification < 0), 'channel_order': order,
              'worst_eta_matched': min(matched), 'max_chief_angle_mrad': max((m['chief_angle_mrad'] for m in good), default=None)}
    # per-channel: valid when the Target array is a translation of the Source array
    translation = all(np.allclose(ds, dt, atol=1e-9) for ds, dt in pairs)
    pitch = spec['pitch_um'] * 1e-6
    half = pitch / 2 - GAP_M
    clipped_elements, widest = _clipped(nominal, a_s, half)
    per = {'valid': translation, 'pitch_um': spec['pitch_um'], 'widest_element_um': 2 * widest * 1e6,
           'fits': 2 * widest <= pitch - 2 * GAP_M}
    if not translation:
        per['reason'] = 'Target array is not a translation of the Source array (pitch or axis differs)'
    else:
        try:
            eta, clip = _eta(args, clipped_elements, np.zeros(3), np.zeros(3))
        except DomainError:
            eta, clip = 0.0, 1.0
        per.update({'eta': eta * (1 - clip), 'clip_loss_db': _db((1 - clip) / max(1 - clip0, 1e-300)),
                    'spill_to_neighbour': max(0.0, clip - clip0) / 2,
                    'spill_db': -_db(max(clip - clip0, 1e-300) / 2) if clip > clip0 else None})
    options = {'shared': worst, 'shared_matched': min(matched), 'per_channel': per.get('eta', 0) if per.get('valid') else 0}
    best = max(options, key=options.get)
    return {'status': 'Computed', 'channels': n, 'pitch_um': spec['pitch_um'],
            'target_pitch_um': spec.get('target_pitch_um') or spec['pitch_um'],
            'source_axis': a_s.tolist(), 'target_axis': a_t.tolist(), 'centre_eta': eta0 * (1 - clip0),
            'shared': shared, 'per_channel': per, 'better': best, 'grid': ARRAY_GRID,
            'meaning': ('Centre channel = the designed candidate. shared: one set of optics widened along the array axis, '
                        'each channel traced off-axis. per_channel: one copy of the optics per channel, each element '
                        'truncated to ±pitch/2 (spill counted). Scalar overlap with clipping; polarisation, coatings and '
                        'array position errors are not modelled.')}
