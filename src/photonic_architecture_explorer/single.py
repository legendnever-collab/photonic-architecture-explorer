"""P4c single-reflector Family: one curved reflector where the two Port axes meet.

The two axes must intersect (within 1 µm) ahead of the Source and before the Target; the reflector sits at the
intersection with its normal on the bisector, so the geometry is fixed and only the two principal curvatures
are free. With the beam Q_in arriving at the reflector and Q_req the Target mode propagated back to it, a real
mirror power P changes only Re Q, so the best power is P = Re(Q_in − Q_req) on each principal axis and

    η = Π 2√(I_in I_req)/(I_in + I_req),  I = −Im Q   (exact when the beam sizes at the reflector match),

with tangential curvature κ_t = P_t cos θ / 2 and sagittal κ_s = P_s / (2 cos θ). Rolled elliptical Ports use the
general astigmatic overlap with the diagonal (fold-axis) mirror power. The frozen guards apply (divergence 0.1 rad
for the paraxial model, 3w·|κ| ≤ 0.15, incidence ≤ 70°), the candidate is checked non-paraxially and its
reflector is corrected with the P4 3rd/4th-order terms like the two-reflector relays.
"""

import math

import numpy as np

from . import alignment, freeform, nonparaxial
from .direct import _Q, overlap
from .gaussian import DomainError

INTERSECT_M = 1e-6
APERTURE_FACTOR = 4.0
FOOTPRINT_LIMIT = 0.15
INCIDENCE_LIMIT_DEG = 70.0 - 1.0  # frozen 70°, less the pose-study margin used by the search
DIVERGENCE_GUARD = 0.1


def intersection(ports):
    s, t = ports.source, ports.target
    p1, d1 = np.asarray(s.position, float), np.asarray(s.direction, float)
    p2, d2 = np.asarray(t.position, float), np.asarray(t.direction, float)
    cross = np.cross(d1, d2)
    if np.linalg.norm(cross) < 1e-9:
        return None  # parallel axes: no single fold point
    # closest points p1 + a d1 and p2 - c d2
    A = np.array([[d1 @ d1, d1 @ d2], [d1 @ d2, d2 @ d2]])
    b = np.array([d1 @ (p2 - p1), d2 @ (p2 - p1)])
    a, c_neg = np.linalg.solve(A, b) * np.array([1, -1])
    c = -c_neg  # p2 - c d2  ⇔  p2 + c_neg d2
    q1, q2 = p1 + a * d1, p2 - c * d2
    return {'a_m': float(a), 'c_m': float(c), 'gap_m': float(np.linalg.norm(q1 - q2)), 'point': (q1 + q2) / 2}


def _axes(d_in, d_out):
    normal = d_out - d_in
    normal /= np.linalg.norm(normal)
    s_axis = np.cross(d_in, d_out)
    s_axis /= np.linalg.norm(s_axis)
    return normal, s_axis


def design(ports, constraints=None):
    s, t = ports.source, ports.target
    hit = intersection(ports)
    if hit is None:
        return {'status': 'Fail', 'reason': 'the Port axes are parallel: no single fold point'}
    if hit['gap_m'] > INTERSECT_M:
        return {'status': 'Fail', 'reason': f"the Port axes miss each other by {hit['gap_m'] * 1e6:.1f} µm (skew)"}
    if hit['a_m'] <= 0 or hit['c_m'] <= 0:
        return {'status': 'Fail', 'reason': 'the axes meet behind a Port'}
    if max(max(p['divergence_rad'] for p in port.mode.parameters()) for port in (s, t)) > DIVERGENCE_GUARD:
        return {'status': 'Fail', 'reason': 'Gaussian divergence exceeds 0.1 rad (single reflector without lenses)'}
    d_in, d_out = np.asarray(s.direction, float), np.asarray(t.direction, float)
    cos2 = float(np.clip(d_in @ d_out, -1, 1))
    theta = 0.5 * math.acos(cos2)  # incidence angle
    if math.degrees(theta) > INCIDENCE_LIMIT_DEG:
        return {'status': 'Fail', 'reason': f'incidence {math.degrees(theta):.1f}° exceeds the limit'}
    normal, s_axis = _axes(d_in, d_out)
    t_in = np.cross(s_axis, d_in)
    t_out = np.cross(s_axis, d_out)
    lam_n = s.mode.wavelength / s.mode.index
    k = 2 * math.pi / lam_n
    a, c = hit['a_m'], hit['c_m']
    # beam just before the reflector (in the incoming fold axes) and Target mode just after it (outgoing fold axes);
    # a reflection maps (t_in, s) to (t_out, s) with the same Q entries for the axes used here
    Q_in = _Q(tuple(q + a for q in s.mode.q), _basis(s), (t_in, s_axis))
    Q_req = _Q(tuple(q - c for q in t.mode.q), _basis(t), (t_out, s_axis))
    P = np.diag(np.diag((Q_in - Q_req).real))
    eta = overlap(Q_in - P, Q_req, k)
    cos = math.cos(theta)
    kappa = (float(P[0, 0] * cos / 2), float(P[1, 1] / (2 * cos)))
    footprint = tuple(math.sqrt(-lam_n / (math.pi * (np.linalg.inv(Q_in)[i, i] ** -1).imag)) for i in range(2))
    surface = (footprint[0] / cos, footprint[1])
    footprint_curvature = max(3 * w * abs(kk) for w, kk in zip(surface, kappa))
    if footprint_curvature > FOOTPRINT_LIMIT:
        return {'status': 'Fail', 'reason': f'3w projected footprint/curvature {footprint_curvature:.3f} exceeds 0.15',
                'eta': eta}
    from .geometry import Reflector
    mirror = Reflector(tuple(hit['point']), tuple(-normal if normal @ d_in > 0 else normal), kappa,
                       tuple(APERTURE_FACTOR * w for w in surface))
    if constraints is not None:
        from .search import constraint_violation
        found = constraint_violation(ports, constraints, [tuple(hit['point'])], [mirror])
        if found:
            return {'status': 'Fail', 'reason': found, 'eta': eta}
    return {'status': 'Computed', 'eta': eta, 'mirror': mirror, 'sagittal': tuple(s_axis), 'a': a, 'c': c,
            'incidence_deg': math.degrees(theta), 'footprint_ts': footprint, 'surface_ts': surface,
            'footprint_curvature': footprint_curvature, 'Q_in': Q_in, 'q_axes': tuple(q + 0 for q in s.mode.q)}


def _corrected(args, tuple_, m, wavelength):
    try:
        fit = freeform.correct(args, [tuple_], [tuple(a / APERTURE_FACTOR for a in m.half_aperture)], wavelength)
    except DomainError:
        return None, ()
    if fit.get('check', {}).get('status') == 'Computed':
        return fit['check']['normalized_mode_overlap'], (fit['poly'][0] if fit.get('poly') else ())
    return None, ()


def _basis(port):
    d = np.asarray(port.direction, float)
    s = np.asarray(port.sagittal, float)
    t = np.cross(s, d)
    return t / np.linalg.norm(t), s / np.linalg.norm(s)


def _radius(q, lam):
    return math.sqrt(-lam / (math.pi * (1 / q).imag))


def record(ports, found, tolerances=None, nonparaxial_check=True):
    """API candidate record (scene, metrics, non-paraxial check, P4 correction, alignment study)."""
    from .lens import system_args
    from .scene import _surface_grid
    s, t = ports.source, ports.target
    m, sag = found['mirror'], found['sagittal']
    lam_n = s.mode.wavelength / s.mode.index
    points = [np.asarray(s.position, float), np.asarray(m.vertex, float), np.asarray(t.position, float)]
    segments, samples, travelled = [], [], 0.0
    # paraxial beam: Source mode to the reflector, then the reflected beam forward to the Target (P12: the mode viewer
    # compares what arrives with the Target mode; before P12 the Target mode was drawn backwards after the reflector)
    q_after = None
    if found.get('Q_in') is not None:
        cos = math.cos(math.radians(found['incidence_deg']))
        P = np.diag([2 * m.curvatures[0] / cos, 2 * m.curvatures[1] * cos])
        q_after = np.linalg.inv(found['Q_in'] - P)      # q matrix just after the reflector, (t_out, s) frame
    for j, (start, end) in enumerate(zip(points, points[1:])):
        length = float(np.linalg.norm(end - start))
        direction = (end - start) / length
        t_axis = np.cross(sag, direction)
        segments.append({'start_mm': list(start * 1e3), 'end_mm': list(end * 1e3), 'length_mm': length * 1e3,
                         'direction': list(direction), 't_axis': list(t_axis), 's_axis': list(sag)})
        for kk in range(25):
            z = length * kk / 24
            qz = ([q + z for q in s.mode.q] if j == 0 else [q - (length - z) for q in t.mode.q] if q_after is None
                  else [q_after[0, 0] + z, q_after[1, 1] + z])
            radii = [_radius(q, lam_n) for q in qz]
            samples.append({'segment': j, 'distance_mm': (travelled + z) * 1e3, 'point_mm': list((start + direction * z) * 1e3),
                            'radius_t_um': radii[0] * 1e6, 'radius_s_um': radii[1] * 1e6,
                            'curvature_ts_per_m': [(1 / q).real for q in qz]})
        travelled += length
    tuple_ = nonparaxial.mirror_tuple(m.vertex, m.normal, sag, m.curvatures, m.half_aperture)
    args = system_args(ports)
    if not nonparaxial_check:  # the caller checks the whole relay (lenses included)
        check, corrected, poly = {'status': 'Uncomputed'}, None, ()
    else:
        check = nonparaxial.check(*args[:8], [tuple_], *args[8:])
        if check['status'] == 'Outside domain':   # P12: the mirror is near a waist: physical optics instead
            from . import physical_optics
            k = 2 * math.pi * s.mode.index / s.mode.wavelength
            po = physical_optics.check_single((s.position, s.direction, s.sagittal, *s.mode.q), tuple_,
                                              (t.position, t.direction, t.sagittal, *t.mode.q), k)
            check = {**po, 'ray_check': check}
        corrected, poly = _corrected(args, tuple_, m, s.mode.wavelength)
    mirror_scene = {'id': 'M1', 'vertex_mm': list(np.asarray(m.vertex) * 1e3), 'normal': list(m.normal),
                    't_axis': list(np.cross(sag, m.normal)), 's_axis': list(sag),
                    'curvature_ts_per_m': list(m.curvatures),
                    'radius_of_curvature_ts_mm': [None if abs(kk) < 1e-12 else 1e3 / kk for kk in m.curvatures],
                    'half_aperture_ts_mm': [a * 1e3 for a in m.half_aperture],
                    'beam_footprint_radius_ts_um': [w * 1e6 for w in found['surface_ts']],
                    'incidence_deg': found['incidence_deg'], 'surface_grid_mm': _surface_grid(m, sag),
                    'surface_grid_corrected_mm': None, 'max_sag_change_um': None}
    scene = {'mirrors': [mirror_scene],
             'path': {'points_mm': [list(p * 1e3) for p in points], 'segments': segments, 'total_length_mm': travelled * 1e3},
             'beam': {'definition': '1/e² intensity radius, paraxial, per principal axis', 'samples': samples}}
    eta = found['eta']
    eta_np = check.get('normalized_mode_overlap') if check['status'] == 'Computed' else None
    final = tuple_ if not poly else nonparaxial.mirror_tuple(m.vertex, m.normal, sag, m.curvatures, m.half_aperture, poly)
    rec = {'id': f"R1-a{found['a'] * 1e3:.4f}-c{found['c'] * 1e3:.4f}", 'family': 'single_reflector', 'model': 'single',
           'review': False, 'accepted': True, 'roles': ['single_reflector'], 'role_labels': ['반사면 1개'],
           'role': 'single_reflector',
           'status': {'input_contract': 'Pass', 'geometry': 'Pass', 'model_domain': 'Pass',
                      'gaussian_mode_matching': 'Computed' if eta > 1 - 1e-9 else 'Approximate',
                      'package_feasibility': 'Uncomputed', 'physical_losses': 'Uncomputed', 'fabrication': 'Uncomputed',
                      'actual_applicability': 'Uncomputed'},
           'metrics': {'total_path_mm': travelled * 1e3, 'ambient_path_mm': travelled * 1e3,
                       'normalized_mode_overlap': eta, 'nonparaxial_overlap': eta_np,
                       'corrected_nonparaxial_overlap': corrected,
                       'mode_mismatch_db': -10 * math.log10(max(eta, 1e-300)),
                       'max_projected_beam_radius_um': max(max(x['radius_t_um'], x['radius_s_um']) for x in samples),
                       'max_3w_footprint_curvature': found['footprint_curvature'], 'footprint_curvature_limit': FOOTPRINT_LIMIT,
                       'max_abs_curvature_per_m': max(abs(kk) for kk in m.curvatures), 'worst_pose_mismatch_db': None,
                       'incidence_deg': [found['incidence_deg']],
                       'radius_of_curvature_ts_mm': [mirror_scene['radius_of_curvature_ts_mm']]},
           'scene': scene, 'nonparaxial_check': check, 'parameters_mm': {'a': found['a'] * 1e3, 'c': found['c'] * 1e3},
           'freeform': None, 'ray_transfer_check': None}
    try:
        study = alignment.study(alignment.System(args, [alignment.mirror_body('M1', final)]), tolerances)
        rec['alignment'] = study
        rec['metrics']['worst_pose_mismatch_db'] = max(x['loss_db'] for x in study['single'])
    except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
        rec['alignment'] = {'status': 'Uncomputed', 'reason': str(exc)}
    return rec


LENS_OPTIONS = (0.005, 0.0075, 0.01, 0.015, 0.02, 0.03)
LENS_CASES = 2


def with_lenses(engine_document, ports, constraints, tolerances=None):
    """Lens + single reflector: an aplanatic lens on each Port brings the divergence (and with it 3w·|κ|, which
    for one refocusing reflector is about 3–4 × the Port divergence) inside the guards; the reflector is designed
    between the equivalent Ports and the whole relay is fitted and accepted non-paraxially like the lens Family."""
    import copy
    from . import lens as lens_module
    from .external import adapt_ports
    from .freeform import surface_violation
    out, reasons = [], []
    for theta in LENS_OPTIONS:
        lenses = []
        try:
            for side in ('source', 'target'):
                port = getattr(ports, side)
                if theta >= max(p['divergence_rad'] for p in port.mode.parameters()) / 1.5:
                    continue
                material = lens_module.choose_material(port, engine_document)
                l = lens_module.design(port, theta, material['index'], side)
                l.material = {**material, 'relative_index': l.index}
                lenses.append(l)
        except DomainError as exc:
            reasons.append(f"θ' {theta}: {exc}")
            continue
        if not lenses:
            continue
        equivalent = copy.deepcopy(engine_document)
        for l in lenses:
            equivalent[l.side] = lens_module.equivalent_port_record(getattr(ports, l.side), l, ports.source.mode.wavelength, l.side)
        eq_ports = adapt_ports(equivalent)
        hit = intersection(eq_ports)
        if hit is None or hit['a_m'] <= 0 or hit['c_m'] <= 0:
            reasons.append(f"θ' {theta}: the lenses reach past the fold point")
            continue
        found = design(eq_ports, lens_module.lensed_constraints(constraints, lenses, ports))
        if found['status'] != 'Computed':
            reasons.append(f"θ' {theta}: {found['reason']}")
            continue
        m, sag = found['mirror'], found['sagittal']
        quadric = nonparaxial.mirror_tuple(m.vertex, m.normal, sag, m.curvatures, m.half_aperture)
        fitted = [copy.deepcopy(l) for l in lenses]
        try:
            fit = lens_module.fit_system(ports, fitted, [quadric], [tuple(a / APERTURE_FACTOR for a in m.half_aperture)])
        except DomainError as exc:
            reasons.append(f"θ' {theta}: {exc}")
            continue
        rec = record(eq_ports, found, tolerances, nonparaxial_check=False)
        for l in fitted:
            lens_module.extend_scene(rec['scene'], l, getattr(ports, l.side))
        constraint = None
        for entry in rec['scene']['lenses']:
            points = lens_module.body_points(entry)
            found_violation = surface_violation(ports, constraints, points) if constraints is not None else None
            found_violation = found_violation or lens_module.obstruction(rec['scene'], entry)
            if found_violation and constraint is None:
                constraint = found_violation.replace('corrected surface', 'lens body')
        check = fit['check']
        eta_np = check.get('normalized_mode_overlap')
        accepted = check['status'] == 'Computed' and constraint is None and (eta_np or 0) >= lens_module.LENS_ACCEPT_ETA
        rec.update({'id': f"R1L-{theta:g}-a{found['a'] * 1e3:.4f}", 'family': 'lens_single_reflector',
                    'roles': ['lens_single_reflector'], 'role_labels': ['Lens + 반사면 1개'], 'role': 'lens_single_reflector',
                    'accepted': accepted, 'review': not accepted, 'review_status': check['status'],
                    'nonparaxial_check': check, 'theta_out_rad': theta, 'lens_checks': fit['lens_checks'],
                    'lenses': [lens_module.lens_record(l, getattr(ports, l.side)) for l in fitted],
                    'lens_constraint': constraint, 'lens_pose': fit['pose'], 'fit_history': fit['history'],
                    'reflector_terms': [[{'u_power': a, 'v_power': b, 'coefficient_si': c} for a, b, c in poly]
                                        for poly in fit['poly']]})
        rec['metrics'].update({'nonparaxial_overlap': eta_np, 'corrected_nonparaxial_overlap': None,
                               'total_path_mm': rec['scene']['path']['total_length_mm']})
        try:
            rec['alignment'] = alignment.study(alignment.lens_system(fit['args'], fitted, fit['mirror_elements']), tolerances)
        except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
            rec['alignment'] = {'status': 'Uncomputed', 'reason': str(exc)}
        out.append(rec)
        if accepted and len([c for c in out if c['accepted']]) >= LENS_CASES:
            break
    return out, reasons


def study(engine_document, constraints, problem, tolerances=None):
    """Single-reflector Families (bare, and with Port lenses) when the Port axes meet; None otherwise."""
    from .external import adapt_ports
    if problem.get('block') is not None and problem.get('medium') != 'block':
        return None   # P12: a block problem is designed on the in-block equivalent Ports (mirror inside the block)
    block = problem.get('block') is not None
    ports = adapt_ports(engine_document)
    hit = intersection(ports)
    if hit is None or hit['gap_m'] > INTERSECT_M or hit['a_m'] <= 0 or hit['c_m'] <= 0:
        return None  # not a single-fold layout; nothing to report
    found = design(ports, constraints)
    bare = ({'status': 'Computed', 'reason': None, 'candidates': [record(ports, found, tolerances)]}
            if found['status'] == 'Computed' else {'status': 'Fail', 'reason': found['reason'], 'candidates': []})
    if block:   # the Port lenses are designed for the ambient medium only
        return {'bare': bare, 'lensed': {'status': 'Fail', 'candidates': [],
                                         'reason': 'Port lenses are not designed inside a glass/polymer block'}}
    lensed, reasons = with_lenses(engine_document, ports, constraints, tolerances)
    good = [c for c in lensed if c['accepted']]
    lens_part = {'status': 'Computed' if good else 'Fail', 'candidates': lensed,
                 'reason': None if good else ('; '.join(reasons[-3:]) or 'no lens + reflector relay passes the non-paraxial check')}
    return {'bare': bare, 'lensed': lens_part}
