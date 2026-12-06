"""P4c direct Families: no reflector between the Ports (free space, or a micro-lens pair).

They apply when the Target lies on the Source axis and travels the same way (collinear within 1 µm and 1 mrad).

* `direct_free`: the Source mode propagates the separation D and meets the Target mode (exact Gaussian overlap,
  general astigmatic, any roll between the Port axes). Beyond the paraxial divergence guard the same path is
  checked non-paraxially when both Ports are in each other's far zone.
* `direct_lens_pair`: an aplanatic two-asphere lens in front of each Port (as in the lens Family) turns both
  modes into slow, wide beams; the pair is chosen on the paraxial overlap between the equivalent Ports and
  accepted only by the non-paraxial check of Port → lens → lens → Port (converged, η ≥ 0.95, lens bodies inside
  the constraints).
* `direct_anamorphic` (P4d, `anamorphic.py`): the same pair plus a cylindrical telescope in the gap for an
  elliptical Port, tried when the pair stays below η 0.99.
"""

import copy
import math

import numpy as np

from . import alignment, lens as lens_module, nonparaxial
from .gaussian import DomainError

COLLINEAR_LATERAL_M = 1e-6
COLLINEAR_ANGLE_RAD = 1e-3
PAIR_OPTIONS = (0.005, 0.0075, 0.01, 0.015, 0.02, 0.03, 0.05)  # θ' per lens [rad]
PAIR_CASES = 3
GAP_MIN_M = 20e-6          # free space left between the two lenses
FREE_MIN_ETA = 0.05        # a free-space overlap below this is reported as a failure, not a candidate
FAR_ZONE = 10.0            # Rayleigh ranges for the non-paraxial ray mapping
PARAXIAL_GUARD = 0.1


def collinear(ports):
    s, t = ports.source, ports.target
    d = np.asarray(s.direction, float)
    rel = np.asarray(t.position, float) - np.asarray(s.position, float)
    along = float(rel @ d)
    lateral = float(np.linalg.norm(rel - along * d))
    angle = math.acos(max(-1.0, min(1.0, float(d @ np.asarray(t.direction, float)))))
    ok = along > 0 and lateral <= COLLINEAR_LATERAL_M and angle <= COLLINEAR_ANGLE_RAD
    return {'collinear': ok, 'separation_m': along, 'lateral_m': lateral, 'angle_rad': angle}


def _basis(port):
    d = np.asarray(port.direction, float)
    s = np.asarray(port.sagittal, float)
    t = np.cross(s, d)
    return t / np.linalg.norm(t), s / np.linalg.norm(s)


def _Q(qs, axes, frame):
    """2×2 Q (= q⁻¹ on the principal axes) of a beam with principal axes `axes`, expressed in `frame`."""
    R = np.array([[a @ f for a in axes] for f in frame])  # rows: frame vectors, columns: beam axes
    return R @ np.diag([1 / q for q in qs]) @ R.T


def overlap(Q1, Q2, k):
    """Normalized overlap of exp(−ik/2 xᵀQ₁x) with exp(−ik/2 xᵀQ₂x) (both travelling the same way)."""
    A1, A2 = 0.5j * k * Q1, 0.5j * k * Q2
    return float(4 * math.sqrt(np.linalg.det(A1.real) * np.linalg.det(A2.real)) / abs(np.linalg.det(A1 + A2.conj())))


def _divergence(port):
    return max(p['divergence_rad'] for p in port.mode.parameters())


def _rayleigh(port):
    return min(p['rayleigh_range_m'] for p in port.mode.parameters())


def _radius(q, lam):
    return math.sqrt(-lam / (math.pi * (1 / q).imag))


def base_scene(start, end, q_axes, axes, lam, samples=24):
    """One straight segment with beam radii from q (t, s) along it."""
    start, end = np.asarray(start, float), np.asarray(end, float)
    length = float(np.linalg.norm(end - start))
    direction = (end - start) / length
    out = []
    for k in range(samples + 1):
        z = length * k / samples
        out.append({'segment': 0, 'distance_mm': z * 1e3, 'point_mm': list((start + direction * z) * 1e3),
                    'radius_t_um': _radius(q_axes[0] + z, lam) * 1e6, 'radius_s_um': _radius(q_axes[1] + z, lam) * 1e6,
                    'curvature_ts_per_m': [(1 / (q_axes[0] + z)).real, (1 / (q_axes[1] + z)).real]})
    segment = {'start_mm': list(start * 1e3), 'end_mm': list(end * 1e3), 'length_mm': length * 1e3,
               'direction': list(direction), 't_axis': list(axes[0]), 's_axis': list(axes[1])}
    return {'mirrors': [], 'path': {'points_mm': [list(start * 1e3), list(end * 1e3)], 'segments': [segment],
                                    'total_length_mm': length * 1e3},
            'beam': {'definition': '1/e² intensity radius, paraxial, per principal axis', 'samples': out}}


def _status(model_domain, matching):
    return {'input_contract': 'Pass', 'geometry': 'Pass', 'model_domain': model_domain,
            'gaussian_mode_matching': matching, 'package_feasibility': 'Uncomputed', 'physical_losses': 'Uncomputed',
            'fabrication': 'Uncomputed', 'actual_applicability': 'Uncomputed'}


def _metrics(scene, eta_paraxial, eta_nonparaxial):
    radii = [max(s['radius_t_um'], s['radius_s_um']) for s in scene['beam']['samples']]
    return {'total_path_mm': scene['path']['total_length_mm'], 'ambient_path_mm': scene['path']['total_length_mm'],
            'normalized_mode_overlap': eta_paraxial, 'nonparaxial_overlap': eta_nonparaxial,
            'corrected_nonparaxial_overlap': None,
            'mode_mismatch_db': -10 * math.log10(max(eta_paraxial, 1e-300)),
            'max_projected_beam_radius_um': max(radii), 'max_3w_footprint_curvature': None,
            'footprint_curvature_limit': 0.15, 'max_abs_curvature_per_m': 0.0, 'worst_pose_mismatch_db': None,
            'incidence_deg': [], 'radius_of_curvature_ts_mm': []}


def free_space(ports, info):
    """Source mode propagated by D against the Target mode."""
    s, t = ports.source, ports.target
    D = info['separation_m']
    k = 2 * math.pi * s.mode.index / s.mode.wavelength
    frame = _basis(t)
    Q_in = _Q(tuple(q + D for q in s.mode.q), _basis(s), frame)
    Q_t = _Q(t.mode.q, frame, frame)
    eta = overlap(Q_in, Q_t, k)
    beyond = max(_divergence(s), _divergence(t)) > PARAXIAL_GUARD
    check = None
    eta_np = eta
    if beyond:
        if D < FAR_ZONE * max(_rayleigh(s), _rayleigh(t)):
            return {'status': 'Uncomputed', 'eta': eta, 'reason': 'beyond the paraxial guard and the Ports are not '
                    'in each other\'s far zone, so neither model applies'}
        check = nonparaxial.check(*lens_module.system_args(ports)[:8], [], *lens_module.system_args(ports)[8:])
        eta_np = check['normalized_mode_overlap'] if check['status'] == 'Computed' else None
    scene = base_scene(s.position, t.position, tuple(q for q in s.mode.q), _basis(s), s.mode.wavelength / s.mode.index)
    record = {'id': 'D-free', 'family': 'direct_free', 'model': 'direct', 'review': False, 'accepted': False,
              'roles': ['direct_free'], 'role_labels': ['반사면·Lens 없음'], 'role': 'direct_free',
              'status': _status('Approximate' if beyond else 'Pass', 'Computed'),
              'metrics': _metrics(scene, eta, eta_np), 'scene': scene, 'nonparaxial_check': check,
              'parameters_mm': {'separation': D * 1e3}, 'freeform': None, 'ray_transfer_check': None}
    good = eta_np is not None and eta_np >= FREE_MIN_ETA and (check is None or check['status'] == 'Computed')
    record['accepted'] = bool(good)
    record['alignment'] = None  # nothing to place between fixed Ports
    return {'status': 'Computed' if good else 'Fail', 'eta': eta_np, 'record': record,
            'reason': None if good else f'free-space overlap {eta_np if eta_np is not None else eta:.3g} over {D * 1e3:.3f} mm'}


def lens_pair(engine_document, ports, info, constraints, tolerances=None):
    """Aplanatic lens in front of each Port; the pair with the best equivalent overlap, checked non-paraxially."""
    from .freeform import surface_violation
    s, t = ports.source, ports.target
    D = info['separation_m']
    k = 2 * math.pi * s.mode.index / s.mode.wavelength
    trials, reasons = [], []
    designs = {}
    for side in ('source', 'target'):
        port = getattr(ports, side)
        material = lens_module.choose_material(port, engine_document)
        designs[side] = []
        for theta in PAIR_OPTIONS:
            if theta >= _divergence(port) / 1.5:
                continue  # a lens that hardly changes the divergence is not a converter
            try:
                l = lens_module.design(port, theta, material['index'], side)
            except DomainError as exc:
                reasons.append(f'{side} θ\' {theta}: {exc}')
                continue
            l.material = {**material, 'relative_index': l.index}
            designs[side].append((theta, l))
    frame = _basis(t)
    for theta_s, ls in designs['source']:
        for theta_t, lt in designs['target']:
            used = (ls.port_distance + ls.thickness) + (lt.port_distance + lt.thickness)
            gap = D - used
            if gap < GAP_MIN_M:
                continue
            q_s = lens_module.equivalent_q(s, ls)
            q_t = tuple(-q.conjugate() for q in lens_module.equivalent_q(t, lt))  # arriving at L2's exit vertex
            eta = overlap(_Q(tuple(q + gap for q in q_s), _basis(s), frame), _Q(q_t, frame, frame), k)
            trials.append((eta, theta_s, theta_t, ls, lt, gap))
    if not trials:
        return {'status': 'Fail', 'candidates': [], 'reason': ('no lens pair fits in the separation '
                f'{D * 1e3:.3f} mm (each lens needs ≥ 10 Rayleigh ranges from its Port plus its thickness)'),
                'reasons': reasons}
    trials.sort(key=lambda r: -r[0])
    args = lens_module.system_args(ports)
    out = []
    for eta, theta_s, theta_t, ls, lt, gap in trials[:PAIR_CASES]:
        ls, lt = copy.deepcopy(ls), copy.deepcopy(lt)
        checks = [lens_module.fit_aplanatic(ls, _divergence(s)), lens_module.fit_aplanatic(lt, _divergence(t))]
        check = nonparaxial.check(*args[:8], [*ls.surfaces(), *lt.surfaces()], *args[8:])
        pose = lens_module.pose_study(args, [ls, lt], []) if check['status'] != 'Invalid' else None
        q_s = lens_module.equivalent_q(s, ls)
        scene = base_scene(ls.curved_vertex, lt.curved_vertex, q_s, _basis(s), s.mode.wavelength / s.mode.index)
        lens_module.extend_scene(scene, ls, s)
        lens_module.extend_scene(scene, lt, t)
        constraint = None
        for entry in scene['lenses']:
            points = lens_module.body_points(entry)
            found = surface_violation(ports, constraints, points) if constraints is not None else None
            if found and constraint is None:
                constraint = found.replace('corrected surface', 'lens body')
        eta_np = check.get('normalized_mode_overlap')
        field = field_check(ports, [ls, lt])
        if field is not None and field['status'] in ('Computed', 'Unconverged', 'Invalid'):
            # P7a: the ray check maps the Port points through the lenses and cannot see the collimated beam between
            # them diffract (a waist far from the lens gap); the coaxial field check includes it, so it decides
            eta_np = field['normalized_mode_overlap'] if field['status'] == 'Computed' else None
            check = {**check, 'ray_check_overlap': check.get('normalized_mode_overlap'),
                     'normalized_mode_overlap': eta_np, 'status': field['status'], 'field_check': field}
        accepted = (check['status'] == 'Computed' and constraint is None
                    and (eta_np or 0) >= lens_module.LENS_ACCEPT_ETA)
        rec = {'id': f'D-L-{theta_s:g}-{theta_t:g}', 'family': 'direct_lens_pair', 'model': 'direct',
               'review': not accepted, 'accepted': accepted, 'review_status': check['status'],
               'roles': ['direct_lens'], 'role_labels': ['Lens 쌍 직결'], 'role': 'direct_lens',
               'status': _status('Approximate', 'Computed' if accepted else 'Approximate'),
               'metrics': _metrics(scene, eta, eta_np), 'scene': scene, 'nonparaxial_check': check,
               'parameters_mm': {'separation': D * 1e3, 'lens_gap': gap * 1e3},
               'theta_out_rad': theta_s, 'theta_out_target_rad': theta_t,
               'lenses': [lens_module.lens_record(ls, s), lens_module.lens_record(lt, t)], 'lens_checks': checks,
               'lens_constraint': constraint, 'lens_pose': pose, 'freeform': None, 'ray_transfer_check': None,
               'fit_history': [{'step': 'aplanatic lens pair', 'eta': eta_np or 0.0}]}
        try:
            rec['alignment'] = alignment.study(alignment.lens_system(args, [ls, lt], []), tolerances)
        except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
            rec['alignment'] = {'status': 'Uncomputed', 'reason': str(exc)}
        out.append(rec)
    out.sort(key=lambda c: (not c['accepted'], -(c['metrics']['nonparaxial_overlap'] or 0)))
    return {'status': 'Computed' if any(c['accepted'] for c in out) else 'Fail', 'candidates': out,
            'reason': None if any(c['accepted'] for c in out) else 'no lens pair passes the non-paraxial check',
            'reasons': reasons}


def field_check(ports, lenses):
    """P7a coaxial field check of Port → lenses → Port (P10: elliptical modes per principal axis)."""
    from . import wave
    s, t = ports.source, ports.target
    d = np.asarray(s.direction, float)
    origin = np.asarray(s.position, float)
    n0 = s.mode.index
    surfaces = []
    for l in lenses:
        for el in l.surfaces():
            _, vertex, axis, c, kappa, asph, n1, n2, radius = el[:9]
            surfaces.append(wave.Surface(float((np.asarray(vertex) - origin) @ d), c, kappa, asph, n1 * n0, n2 * n0,
                                         radius, 'absent'))
    length = float((np.asarray(t.position, float) - origin) @ d)
    try:
        return wave.check(wave.Stack(length, n0, surfaces), s.mode.wavelength, s.mode.q, t.mode.q,
                          2 * max(l.radius for l in lenses))
    except DomainError as exc:
        return {'status': 'Uncomputed', 'reason': str(exc)}


def study(engine_document, constraints, problem, tolerances=None):
    """Both direct Families for collinear Ports (air only); None when the Ports are not collinear."""
    from .external import adapt_ports
    if problem.get('block') is not None:
        return None
    ports = adapt_ports(engine_document)
    info = collinear(ports)
    if not info['collinear']:
        return None
    free = free_space(ports, info)
    pair = lens_pair(engine_document, ports, info, constraints, tolerances)
    best = max(((c['metrics']['nonparaxial_overlap'] or 0) for c in pair['candidates'] if c['accepted']), default=0)
    anamorphic_study = None
    if best < 0.99:  # P4d: an elliptical Port keeps its aspect ratio through rotational lenses
        from . import anamorphic
        anamorphic_study = anamorphic.study(engine_document, ports, info, constraints, tolerances)
    return {'geometry': info, 'free': free, 'pair': pair, 'anamorphic': anamorphic_study}
