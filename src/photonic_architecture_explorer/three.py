"""P4c three-reflector Family: two curved reflectors and a flat fold between them (coplanar Ports).

For layouts the two-reflector frame cannot reach (the Target behind the Source, a U-turn around a body), a flat
reflector M2 is placed in the plane of the two Port axes. A flat mirror leaves q unchanged on both principal axes
when every fold is in that plane, so the exact two-power solution (`design.power_pairs`) applies with the middle
length b = |M1M2| + |M2M3|; only the incidence angles at M1 and M3 enter the curvatures. The search covers
a (along the Source axis), c (back along the Target axis) and the M2 position on an in-plane grid; every point
passes the frozen guards (divergence 0.1 rad, 3w·|κ| ≤ 0.15, incidence ≤ 70° less the pose margin), the beam
clearance between reflectors and the user/body constraints. Accepted candidates are checked non-paraxially and
corrected (3rd/4th-order sag) like the two-reflector relays. Out of the plane, or with rolled Port axes, the
Family is not applied (q-tensor three-reflector relays are later work).
"""

import math
from collections import Counter

import numpy as np

from . import alignment, freeform, nonparaxial
from .design import power_pairs
from .gaussian import DomainError
from .geometry import Reflector, add, mul, norm, sub, unit, dot, cross

APERTURE_FACTOR = 4.0
MAX_SLOPE = 0.15
MAX_DIVERGENCE = 0.1
GRID_AC = 12
GRID_M2 = 10
CASES = 3
TAIL = math.sqrt(math.log(1e6) / 2)


def plane(ports):
    s, t = ports.source, ports.target
    n = cross(s.direction, t.direction)
    if norm(n) < 1e-9:
        n = cross(s.direction, sub(t.position, s.position))
    if norm(n) < 1e-12:
        return None
    n = unit(n)
    if abs(dot(sub(t.position, s.position), n)) > 1e-6 or abs(dot(t.direction, n)) > 1e-6:
        return None  # not coplanar
    if abs(abs(dot(s.sagittal, n)) - 1) > 1e-6 or abs(abs(dot(t.sagittal, n)) - 1) > 1e-6:
        return None  # rolled Port axes: the flat fold would mix the principal axes
    return n


def chain(q0, lengths, cosines, kappas, axis, lam_n):
    """One principal axis through N reflectors (tangential: axis 0)."""
    q = q0
    footprint, slope, divergence, qs = [], [], [], []
    for j, (cos, k) in enumerate(zip(cosines, kappas)):
        q = q + lengths[j]
        inv = 1 / q
        if inv.imag >= 0:
            return None
        w = math.sqrt(-lam_n / inv.imag)
        fp = w / cos if axis == 0 else w
        power = 2 * k / cos if axis == 0 else 2 * k * cos
        den = 1 - power * q
        if abs(den) < 1e-14:
            return None
        qs.append(q)
        q = q / den
        if not q.imag > 0:
            return None
        footprint.append(fp)
        slope.append(3 * fp * abs(k))
        divergence.append(lam_n / math.sqrt(lam_n * q.imag))
    return {'q': q + lengths[-1], 'footprint': footprint, 'slope': slope, 'divergence': divergence, 'q_before': qs}


def _log_eta(q, qt, lam_n):
    from .search import axis_log_eta
    return axis_log_eta(q, qt, lam_n)


REJECTS = Counter()  # rejection counts of the latest search (dominant reason goes into the failure text)


def _reject(reason):
    REJECTS[reason] += 1


def _patch_grid(mirror, sagittal, n=13):
    """(n, n, 3) points of a reflector patch (local quadratic surface) and its (t, s, normal) frame."""
    import numpy as np
    normal = np.asarray(mirror.normal)
    s_axis = np.asarray(sagittal) - normal * np.dot(sagittal, normal)
    s_axis /= np.linalg.norm(s_axis)
    t_axis = np.cross(s_axis, normal)
    u = np.linspace(-mirror.half_aperture[0], mirror.half_aperture[0], n)
    w = np.linspace(-mirror.half_aperture[1], mirror.half_aperture[1], n)
    U, V = np.meshgrid(u, w, indexing='ij')
    sag = 0.5 * (mirror.curvatures[0] * U ** 2 + mirror.curvatures[1] * V ** 2)
    grid = np.asarray(mirror.vertex) + U[..., None] * t_axis + V[..., None] * s_axis + sag[..., None] * normal
    return grid, (t_axis, s_axis, normal)


def patches_cross_lit(mirrors, sagittal):
    """P5 finding: True when two reflector patches cut through each other inside a lit area (TAIL × footprint).

    Crossings outside the lit areas only need trimming (or one-piece parts) and are allowed.
    """
    import numpy as np
    reach = [math.hypot(*m.half_aperture) * (1 + max(abs(k) for k in m.curvatures) * math.hypot(*m.half_aperture)) for m in mirrors]
    pairs = [(i, j) for i in range(len(mirrors)) for j in range(len(mirrors)) if i != j
             and norm(sub(mirrors[i].vertex, mirrors[j].vertex)) < reach[i] + reach[j]]  # bounding spheres first
    if not pairs:
        return False
    frames = [_patch_grid(m, sagittal) for m in mirrors]

    def local(k, pts):
        t, s_ax, n = frames[k][1]
        d = pts - np.asarray(mirrors[k].vertex)
        lt, ls = d @ t, d @ s_ax
        return lt, ls, d @ n - 0.5 * (mirrors[k].curvatures[0] * lt ** 2 + mirrors[k].curvatures[1] * ls ** 2)

    def lit(k, pts):
        lt, ls, _ = local(k, pts)
        ht, hs = (h * TAIL / APERTURE_FACTOR for h in mirrors[k].half_aperture)
        return (lt / ht) ** 2 + (ls / hs) ** 2 <= 1.0

    for i, j in pairs:
        grid = frames[j][0]
        lt, ls, gap = local(i, grid.reshape(-1, 3))
        lt, ls, gap = (x.reshape(grid.shape[:2]) for x in (lt, ls, gap))
        inside = (np.abs(lt) <= mirrors[i].half_aperture[0]) & (np.abs(ls) <= mirrors[i].half_aperture[1])
        for g0, g1, p0, p1, ok in ((gap[:-1], gap[1:], grid[:-1], grid[1:], inside[:-1] & inside[1:]),
                                   (gap[:, :-1], gap[:, 1:], grid[:, :-1], grid[:, 1:], inside[:, :-1] & inside[:, 1:])):
            hit = ok & ((g0 <= 0) != (g1 <= 0))  # a sign change, including a node exactly on the surface
            if hit.any():
                f = (g0 / (g0 - g1))[hit][:, None]
                pts = p0[hit] + f * (p1[hit] - p0[hit])
                if lit(i, pts).any() or lit(j, pts).any():
                    return True
    return False


def evaluate(ports, constraints, a, c, p2, lam_n):
    """All exact branches for one (a, c, M2); list of (metrics, mirrors, vertices) that pass."""
    from .geometry import patch_intersections
    from .search import constraint_violation, body_list, body_violation
    s, t = ports.source, ports.target
    m1, m3 = add(s.position, mul(s.direction, a)), sub(t.position, mul(t.direction, c))
    v12, v23 = sub(p2, m1), sub(m3, p2)
    b1, b2 = norm(v12), norm(v23)
    if b1 < 1e-6 or b2 < 1e-6:
        return []
    d1, d2 = unit(v12), unit(v23)
    dirs = (s.direction, d1, d2, t.direction)
    normals, cosines = [], []
    for d_in, d_out in zip(dirs, dirs[1:]):
        diff = sub(d_out, d_in)
        if norm(diff) < 1e-6:
            return []  # no fold at this reflector
        n = unit(diff)
        normals.append(n)
        cosines.append(-dot(d_in, n))
    if min(cosines) < constraints.min_cosine:
        return []
    vertices = (m1, p2, m3)
    bodies = body_list(ports, constraints)
    if bodies and constraints.bodies is not None and body_violation(bodies, vertices, 'reflector'):
        _reject('vertex in a body')
        return []
    lengths = (a, b1, b2, c)
    qs, qt = s.mode.q, t.mode.q
    try:
        axes = [power_pairs(qs[i], qt[i], a, b1 + b2, c) for i in (0, 1)]
    except (DomainError, ArithmeticError):
        return []
    if not all(axes):
        return []
    out = []
    for pt in axes[0]:
        for ps in axes[1]:
            kt = (pt[0] * cosines[0] / 2, 0.0, pt[1] * cosines[2] / 2)
            ks = (ps[0] / (2 * cosines[0]), 0.0, ps[1] / (2 * cosines[2]))
            chains = [chain(qs[0], lengths, cosines, kt, 0, lam_n), chain(qs[1], lengths, cosines, ks, 1, lam_n)]
            if None in chains:
                _reject('chain domain')
                continue
            slope = max(chains[0]['slope'] + chains[1]['slope'])
            divergence = max(chains[0]['divergence'] + chains[1]['divergence'])
            if slope > MAX_SLOPE or divergence > MAX_DIVERGENCE:
                _reject('footprint/curvature guard (3w·|κ| > 0.15)' if slope > MAX_SLOPE else 'divergence guard')
                continue
            mirrors = [Reflector(vertices[j], normals[j], (kt[j], ks[j]),
                                 (APERTURE_FACTOR * chains[0]['footprint'][j], APERTURE_FACTOR * chains[1]['footprint'][j]))
                       for j in range(3)]
            # chief ray must not hit a reflector it does not end on; beam edges (1e-6 tail) must clear them too
            points = [s.position, *vertices, t.position]
            blocked = False
            for j, (start, end) in enumerate(zip(points, points[1:])):
                length = norm(sub(end, start))
                direction = unit(sub(end, start))
                t_axis = unit(cross(s.sagittal, direction))
                ends = [x for x in (j - 1, j) if 0 <= x < 3]
                w = max(chains[0]['footprint'][x] for x in ends)  # beam size at the segment's own reflector(s)
                for k_m, mirror in enumerate(mirrors):
                    if k_m in (j - 1, j):
                        continue
                    lit = Reflector(mirror.vertex, mirror.normal, mirror.curvatures,
                                    tuple(x * TAIL / APERTURE_FACTOR for x in mirror.half_aperture))
                    for off in (0.0, TAIL * w, -TAIL * w):  # chief ray and the fold-plane beam edges
                        o = add(start, mul(t_axis, off)) if off else start
                        if any(1e-10 < x < length - 1e-10 for x in patch_intersections(o, direction, lit, s.sagittal)):
                            blocked = True
                            break
                    if blocked:
                        break
                if blocked:
                    break
            if blocked:
                _reject('beam clips a reflector')
                continue
            if patches_cross_lit(mirrors, s.sagittal):
                _reject('reflector patches cross inside a lit area')
                continue
            violation = constraint_violation(ports, constraints, list(vertices), mirrors)
            if violation:
                _reject(violation)
                continue
            log_eta = _log_eta(chains[0]['q'], qt[0], lam_n) + _log_eta(chains[1]['q'], qt[1], lam_n)
            metrics = {'total_path_m': sum(lengths), 'max_footprint_slope': slope, 'max_divergence_rad': divergence,
                       'max_abs_curvature_per_m': max(abs(x) for x in (*kt, *ks)),
                       'incidence_deg': [math.degrees(math.acos(min(1.0, x))) for x in cosines],
                       'normalized_mode_overlap': math.exp(min(0.0, log_eta)), 'lengths_m': lengths}
            out.append((metrics, mirrors, vertices, chains))
    return out


def _search_row(ports, constraints, a, values, us, vs, e1, e2, lam_n):
    """Routes with the first mirror a from the Source, over all c and middle-mirror positions; the rejection
    counts in their order of first appearance."""
    s, t = ports.source, ports.target
    REJECTS.clear()
    found = []
    for c in values:
        m1, m3 = add(s.position, mul(s.direction, a)), sub(t.position, mul(t.direction, c))
        delta = sub(m3, m1)
        # rectangular corners first (clean U and Z routes), then the in-plane grid
        corners = [add(m1, mul(e1, dot(delta, e1))), add(m1, mul(e2, dot(delta, e2)))]
        grid = [add(s.position, add(mul(e1, float(uu)), mul(e2, float(vv)))) for uu in us for vv in vs]
        for p2 in corners + grid:
            found += evaluate(ports, constraints, a, c, p2, lam_n)
    return found, list(REJECTS.items())


def search(ports, constraints, lam_n):
    s, t = ports.source, ports.target
    n = plane(ports)
    if n is None:
        return None, 'the Ports are not coplanar with the fold plane normal to both sagittal axes'
    REJECTS.clear()
    scale = norm(sub(t.position, s.position))
    e1 = s.direction
    e2 = unit(cross(n, e1))
    pts = [s.position, t.position]
    u = [dot(sub(p, s.position), e1) for p in pts]
    v = [dot(sub(p, s.position), e2) for p in pts]
    pad = 1.5 * scale
    us = np.linspace(min(u) - pad, max(u) + pad, GRID_M2)
    vs = np.linspace(min(v) - pad, max(v) + pad, GRID_M2)
    values = [0.05 * scale * (60.0) ** (i / (GRID_AC - 1)) for i in range(GRID_AC)]  # 0.05–3 × separation
    # P12: one worker job per Source distance a (rows are independent); found routes and rejection counts are
    # merged in row order, as the nested loop produced them
    from . import parallel
    found, rejects = [], Counter()
    for row, counts in parallel.pmap(_search_row, [(ports, constraints, a, values, us, vs, e1, e2, lam_n) for a in values]):
        found += row
        for reason, k in counts:
            rejects[reason] += k
    REJECTS.clear()
    REJECTS.update(rejects)
    if not found:
        top = f'; most rejected: {REJECTS.most_common(1)[0][0]}' if REJECTS else ''
        return [], f'no exact three-reflector relay inside the guards and constraints on the searched grid{top}'
    # the shortest distinct routes (M2 more than 50 µm apart); long gentle detours are rarely what a package wants
    picks = []
    for r in sorted(found, key=lambda r: (r[0]['total_path_m'], r[0]['max_footprint_slope'])):
        if all(norm(sub(r[2][1], p[2][1])) > 50e-6 for p in picks):
            picks.append(r)
        if len(picks) == CASES:
            break
    return picks, None


def _radius(q, lam):
    return math.sqrt(-lam / (math.pi * (1 / q).imag))


def record(ports, pick, rank, tolerances=None, nonparaxial_check=True):
    from .lens import system_args
    from .scene import _surface_grid
    metrics, mirrors, vertices, chains = pick
    s, t = ports.source, ports.target
    lam_n = s.mode.wavelength / s.mode.index
    sag = s.sagittal
    points = [np.asarray(p, float) for p in (s.position, *vertices, t.position)]
    lengths = metrics['lengths_m']
    segments, samples, travelled = [], [], 0.0
    q = list(s.mode.q)
    kappas = [[m.curvatures[0] for m in mirrors], [m.curvatures[1] for m in mirrors]]
    cosines = [-dot(d, m.normal) for d, m in zip([s.direction] + [unit(sub(vertices[j + 1], vertices[j])) for j in range(2)], mirrors)]
    for j, (start, end) in enumerate(zip(points, points[1:])):
        length = float(np.linalg.norm(end - start))
        direction = (end - start) / length
        segments.append({'start_mm': list(start * 1e3), 'end_mm': list(end * 1e3), 'length_mm': length * 1e3,
                         'direction': list(direction), 't_axis': list(np.cross(sag, direction)), 's_axis': list(sag)})
        for kk in range(25):
            z = length * kk / 24
            samples.append({'segment': j, 'distance_mm': (travelled + z) * 1e3, 'point_mm': list((start + direction * z) * 1e3),
                            'radius_t_um': _radius(q[0] + z, lam_n) * 1e6, 'radius_s_um': _radius(q[1] + z, lam_n) * 1e6,
                            'curvature_ts_per_m': [(1 / (q[0] + z)).real, (1 / (q[1] + z)).real]})
        travelled += length
        if j < 3:
            for axis in (0, 1):
                qq = q[axis] + length
                k = kappas[axis][j]
                power = 2 * k / cosines[j] if axis == 0 else 2 * k * cosines[j]
                q[axis] = qq / (1 - power * qq)
    tuples = [nonparaxial.mirror_tuple(m.vertex, m.normal, sag, m.curvatures, m.half_aperture) for m in mirrors]
    args = system_args(ports)
    corrected, polys = None, [()] * 3
    if not nonparaxial_check:  # the caller checks the whole relay (lenses included)
        check = {'status': 'Uncomputed'}
    else:
        check = nonparaxial.check(*args[:8], tuples, *args[8:])
        try:
            fit = freeform.correct(args, tuples, [tuple(a / APERTURE_FACTOR for a in m.half_aperture) for m in mirrors],
                                   s.mode.wavelength)
            if fit['check']['status'] == 'Computed':
                corrected, polys = fit['check']['normalized_mode_overlap'], fit['poly']
        except DomainError:
            pass
    scene_mirrors = []
    for j, m in enumerate(mirrors):
        scene_mirrors.append({'id': f'M{j + 1}', 'vertex_mm': list(np.asarray(m.vertex) * 1e3), 'normal': list(m.normal),
                              't_axis': list(np.cross(sag, m.normal)), 's_axis': list(sag),
                              'curvature_ts_per_m': list(m.curvatures),
                              'radius_of_curvature_ts_mm': [None if abs(k) < 1e-12 else 1e3 / k for k in m.curvatures],
                              'half_aperture_ts_mm': [x * 1e3 for x in m.half_aperture],
                              'beam_footprint_radius_ts_um': [chains[0]['footprint'][j] * 1e6, chains[1]['footprint'][j] * 1e6],
                              'incidence_deg': metrics['incidence_deg'][j], 'surface_grid_mm': _surface_grid(m, sag),
                              'surface_grid_corrected_mm': None, 'max_sag_change_um': None})
    scene = {'mirrors': scene_mirrors,
             'path': {'points_mm': [list(p * 1e3) for p in points], 'segments': segments, 'total_length_mm': travelled * 1e3},
             'beam': {'definition': '1/e² intensity radius, paraxial, per principal axis', 'samples': samples}}
    eta = metrics['normalized_mode_overlap']
    rec = {'id': f"R3-a{lengths[0] * 1e3:.4f}-c{lengths[3] * 1e3:.4f}-{rank}", 'family': 'three_reflector',
           'model': 'three', 'review': False, 'accepted': True, 'roles': ['three_reflector'],
           'role_labels': ['반사면 3개(가운데 평면)'], 'role': 'three_reflector',
           'status': {'input_contract': 'Pass', 'geometry': 'Pass', 'model_domain': 'Pass',
                      'gaussian_mode_matching': 'Computed', 'package_feasibility': 'Uncomputed', 'physical_losses': 'Uncomputed',
                      'fabrication': 'Uncomputed', 'actual_applicability': 'Uncomputed'},
           'metrics': {'total_path_mm': travelled * 1e3, 'ambient_path_mm': travelled * 1e3,
                       'normalized_mode_overlap': eta,
                       'nonparaxial_overlap': check.get('normalized_mode_overlap') if check['status'] == 'Computed' else None,
                       'corrected_nonparaxial_overlap': corrected, 'mode_mismatch_db': -10 * math.log10(max(eta, 1e-300)),
                       'max_projected_beam_radius_um': max(max(x['radius_t_um'], x['radius_s_um']) for x in samples),
                       'max_3w_footprint_curvature': metrics['max_footprint_slope'], 'footprint_curvature_limit': MAX_SLOPE,
                       'max_abs_curvature_per_m': metrics['max_abs_curvature_per_m'], 'worst_pose_mismatch_db': None,
                       'incidence_deg': metrics['incidence_deg'],
                       'radius_of_curvature_ts_mm': [m['radius_of_curvature_ts_mm'] for m in scene_mirrors]},
           'scene': scene, 'nonparaxial_check': check,
           'parameters_mm': {'a': lengths[0] * 1e3, 'b1': lengths[1] * 1e3, 'b2': lengths[2] * 1e3, 'c': lengths[3] * 1e3},
           'freeform': None, 'ray_transfer_check': None}
    final = [nonparaxial.mirror_tuple(m.vertex, m.normal, sag, m.curvatures, m.half_aperture, p) for m, p in zip(mirrors, polys)]
    if not nonparaxial_check:
        return rec
    try:
        study = alignment.study(alignment.System(args, [alignment.mirror_body(f'M{j + 1}', e) for j, e in enumerate(final)]),
                                tolerances)
        rec['alignment'] = study
        rec['metrics']['worst_pose_mismatch_db'] = max(x['loss_db'] for x in study['single'])
    except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
        rec['alignment'] = {'status': 'Uncomputed', 'reason': str(exc)}
    return rec


LENS_OPTIONS = (0.01, 0.02)


def with_lenses(engine_document, ports, constraints, tolerances=None):
    """Lens + three reflectors: for refocusing reflectors 3w·|κ| scales with the beam divergence, so SMF-class
    Ports (0.09 rad) rarely pass the 0.15 guard with three reflectors; an aplanatic lens on each Port lowers it.
    The relay is searched between the equivalent Ports and the whole system is fitted and accepted
    non-paraxially (converged, η ≥ 0.95, lens bodies clear) like the lens Family."""
    import copy
    from . import lens as lens_module
    from .external import adapt_ports
    from .freeform import surface_violation
    out, reasons = [], []
    for theta in LENS_OPTIONS:
        try:
            lenses = []
            for side in ('source', 'target'):
                port = getattr(ports, side)
                material = lens_module.choose_material(port, engine_document)
                l = lens_module.design(port, theta, material['index'], side)
                l.material = {**material, 'relative_index': l.index}
                lenses.append(l)
        except DomainError as exc:
            reasons.append(f"θ' {theta}: {exc}")
            continue
        equivalent = copy.deepcopy(engine_document)
        for l in lenses:
            equivalent[l.side] = lens_module.equivalent_port_record(getattr(ports, l.side), l, ports.source.mode.wavelength, l.side)
        eq_ports = adapt_ports(equivalent)
        lam_n = eq_ports.source.mode.wavelength / eq_ports.source.mode.index
        picks, reason = search(eq_ports, lens_module.lensed_constraints(constraints, lenses, ports), lam_n)
        if not picks:
            reasons.append(f"θ' {theta}: {reason}")
            continue
        jobs = []
        for pick in picks:
            mirrors = pick[1]
            quadrics = [nonparaxial.mirror_tuple(m.vertex, m.normal, eq_ports.source.sagittal, m.curvatures, m.half_aperture)
                        for m in mirrors]
            jobs.append((ports, [copy.deepcopy(l) for l in lenses], quadrics,
                         [tuple(a / APERTURE_FACTOR for a in m.half_aperture) for m in mirrors]))
        for rank, (pick, (fit, fitted, error)) in enumerate(zip(picks, lens_module.fit_systems(jobs)), start=1):
            if error is not None:
                reasons.append(f"θ' {theta}: {error}")
                continue
            rec = record(eq_ports, pick, rank, tolerances, nonparaxial_check=False)
            for l in fitted:
                lens_module.extend_scene(rec['scene'], l, getattr(ports, l.side))
            constraint = None
            for entry in rec['scene']['lenses']:
                points = lens_module.body_points(entry)
                found = surface_violation(ports, constraints, points) if constraints is not None else None
                found = found or lens_module.obstruction(rec['scene'], entry)
                if found and constraint is None:
                    constraint = found.replace('corrected surface', 'lens body')
            check = fit['check']
            eta_np = check.get('normalized_mode_overlap')
            accepted = check['status'] == 'Computed' and constraint is None and (eta_np or 0) >= lens_module.LENS_ACCEPT_ETA
            rec.update({'id': f"R3L-{theta:g}-{rank}", 'family': 'lens_three_reflector',
                        'roles': ['lens_three_reflector'], 'role_labels': ['Lens + 반사면 3개'], 'role': 'lens_three_reflector',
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
        if any(c['accepted'] for c in out):
            break
    return out, reasons


def study(engine_document, constraints, problem, tolerances=None):
    """Three-reflector Families (bare, and with Port lenses); None when the Ports are not coplanar."""
    from .external import adapt_ports
    if problem.get('block') is not None:
        return None
    ports = adapt_ports(engine_document)
    if plane(ports) is None:
        return None
    lam_n = ports.source.mode.wavelength / ports.source.mode.index
    if max(max(p['divergence_rad'] for p in port.mode.parameters()) for port in (ports.source, ports.target)) > MAX_DIVERGENCE:
        bare = {'status': 'Fail', 'reason': 'Gaussian divergence exceeds 0.1 rad (three reflectors without lenses)',
                'candidates': []}
    else:
        picks, reason = search(ports, constraints, lam_n)
        bare = ({'status': 'Computed', 'reason': None, 'candidates': [record(ports, p, i + 1, tolerances) for i, p in enumerate(picks)]}
                if picks else {'status': 'Fail', 'reason': reason, 'candidates': []})
    lensed = {'status': 'Fail', 'reason': None, 'candidates': []}
    if bare['status'] != 'Computed':
        found, reasons = with_lenses(engine_document, ports, constraints, tolerances)
        good = [c for c in found if c['accepted']]
        lensed = {'status': 'Computed' if good else 'Fail', 'candidates': found,
                  'reason': None if good else ('; '.join(reasons[-2:]) or 'no lens + three-reflector relay passes the non-paraxial check')}
    return {'bare': bare, 'lensed': lensed}
