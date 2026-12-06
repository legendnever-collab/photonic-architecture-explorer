"""P4d: direct coupling of an elliptical mode with a rotational lens pair plus one cylindrical lens.

A rotationally symmetric lens scales both principal axes of a mode by the same factor, so an elliptical Port
(e.g. a 1.5 × 3.5 µm laser) facing a round one keeps its aspect ratio and the direct lens pair stops near
η ≈ 4ρ/(1+ρ)² per axis (S5 collinear: 0.85). One plano-convex (or plano-concave) cylinder lens in the gap between
the two collimating lenses changes the q of one axis only (the cylinder's profile axis, the Source t axis):

* the two rotational lenses (θ'_S, θ'_T, continuous) are chosen so that the other axis matches;
* the cylinder position and power are solved for the profile axis (thick-lens ABCD, reduced thickness);
* the whole chain Port → L1 → C1 → L2 → Port is then accepted only by the same non-paraxial check
  (converged, η ≥ 0.95, bodies inside the constraints). The cylinder is traced as a true cylindrical surface.

Paraxial q convention: q = z + i z_R (the physical convention of the rest of the code), q' = (A q + B)/(C q + D)
with ray vectors (x, n·u); inside glass the reduced thickness t/n is used.
"""

from __future__ import annotations

import copy
import dataclasses
import math

import numpy as np

from . import alignment, lens as lens_module, nonparaxial
from .gaussian import DomainError

ELLIPTICITY_MIN = 1.1     # w_max / w_min of a Port before the anamorphic Family is tried
THETA_GRID = (0.004, 0.006, 0.008, 0.011, 0.015, 0.02, 0.03, 0.045)  # θ' of the rotational lenses [rad]
CASES = 3
MIN_THICKNESS_M = 50e-6
APERTURE_MARGIN = 1.6     # clear half-width = margin × 2.63 w (as for the aspheric lenses)
CYLINDER_NA = 0.2         # half-width / |f| of a spherical-profile cylinder (keeps its aberration small)
TAIL = math.sqrt(math.log(1e6) / 2)


@dataclasses.dataclass
class CylLens:
    """Plano-cylindrical lens, curved face first. `side` is 'source' so that pose studies order it after L1."""
    vertex: tuple            # curved-face vertex [m]
    axis: tuple              # forward propagation direction
    profile: tuple           # unit vector ⟂ axis along which the face is curved (the powered axis)
    curvature: float         # [1/m], + = convex towards the incoming beam
    thickness: float         # centre thickness [m]
    index: float             # relative to the ambient medium
    half_width: float        # clear half-width along `profile` [m]
    half_length: float       # clear half-length along the generator [m]
    material: dict = dataclasses.field(default_factory=dict)
    side: str = 'source'
    label: str = 'C1'

    @property
    def focal_length(self):
        p = (self.index - 1) * self.curvature
        return math.inf if abs(p) < 1e-30 else 1 / p

    @property
    def back_vertex(self):
        return tuple(np.asarray(self.vertex) + np.asarray(self.axis) * self.thickness)

    def surfaces(self):
        return [nonparaxial.refracting_surface(self.vertex, self.axis, self.curvature, 0.0, (), 1.0, self.index,
                                               self.half_width, self.profile, self.half_length),
                nonparaxial.refracting_surface(self.back_vertex, self.axis, 0.0, 0.0, (), self.index, 1.0,
                                               self.half_width, self.profile, self.half_length)]


def abcd(q, m):
    (a, b), (c, d) = m
    return (a * q + b) / (c * q + d)


def lens_matrices(curvature, thickness, index):
    """(profile axis, generator axis) reduced ray matrices from the curved vertex to the flat vertex."""
    translate = np.array([[1.0, thickness / index], [0.0, 1.0]])
    face = np.array([[1.0, 0.0], [-(index - 1) * curvature, 1.0]])
    return translate @ face, translate


def _radius(q, lam):
    return math.sqrt(-lam / (math.pi * (1 / q).imag))


def elliptical(ports):
    ratios = []
    for p in (ports.source, ports.target):
        w = [x['radius_m'] for x in p.mode.parameters()]
        ratios.append(max(w) / min(w))
    return max(ratios) >= ELLIPTICITY_MIN, ratios


def _thickness(curvature, half_width):
    sag = abs(curvature) * half_width ** 2 / 2
    return max(MIN_THICKNESS_M, 0.5 * half_width) + sag


def _chain(q_start, cylinders, gap, half_width, index):
    """q (t, s) arriving at the Target lens: free space, then each cylinder (curved vertex at z, curvature c)."""
    q_t, q_s = q_start
    at = 0.0
    thicknesses = []
    for z, c in cylinders:
        t = _thickness(c, half_width)
        mt, ms = lens_matrices(c, t, index)
        q_t, q_s = abcd(q_t + (z - at), mt), abcd(q_s + (z - at), ms)
        at = z + t
        thicknesses.append(t)
    return (q_t + (gap - at), q_s + (gap - at)), thicknesses


def _overlap(q_arrive, q_need, basis_s, basis_t, k):
    from .direct import _Q, overlap
    return overlap(_Q(q_arrive, basis_s, basis_t), _Q(q_need, basis_t, basis_t), k)


SPACING_M = 20e-6  # free space kept between lenses


def _solve(q_s1, q_t2, gap, half_width, index, basis_s, basis_t, k, n=2):
    """Best cylinders (positions, curvatures) for one rotational pair: a cylindrical telescope (n = 2) on the
    profile axis, Nelder–Mead from Galilean and Keplerian starts."""
    from scipy.optimize import minimize
    lo, hi = SPACING_M, gap - SPACING_M
    if hi - lo < n * (MIN_THICKNESS_M + SPACING_M):
        return None

    def unpack(x):
        return [(x[2 * i], x[2 * i + 1]) for i in range(n)]

    def cost(x):
        cyl = unpack(x)
        at = lo
        for z, c in cyl:
            if z < at or abs(c) * (index - 1) * half_width > CYLINDER_NA:
                return 1.0
            at = z + _thickness(c, half_width) + SPACING_M
        if at > hi + SPACING_M:
            return 1.0
        (qt, qs), _ = _chain(q_s1, cyl, gap, half_width, index)
        try:
            return -_overlap((qt, qs), q_t2, basis_s, basis_t, k)
        except (ValueError, ZeroDivisionError, np.linalg.LinAlgError):
            return 1.0
    best = None
    span = hi - lo
    fmin = half_width / CYLINDER_NA / span
    for f1 in (-0.25, -0.15, 0.15, 0.25, 0.4, -fmin * 1.05, fmin * 1.05):  # first focal length as a fraction of the gap
        if abs(f1) < fmin:
            continue
        for ratio in (0.43, 2.33, 0.6, 1.6):
            f2 = -f1 * ratio if f1 < 0 else f1 * ratio
            if abs(f2) < fmin:
                f2 = math.copysign(fmin * 1.05, f2)
            sep = (f1 + f2) * span
            if sep <= MIN_THICKNESS_M + SPACING_M or sep > 0.9 * span:
                continue
            z1 = lo + 0.5 * (span - sep) * 0.5
            x0 = [z1, 1 / ((index - 1) * f1 * span), z1 + sep, 1 / ((index - 1) * f2 * span)]
            r = minimize(cost, x0, method='Nelder-Mead', options={'xatol': 1e-9, 'fatol': 1e-13, 'maxiter': 3000})
            if best is None or r.fun < best[0]:
                best = (r.fun, r.x)
    if best is None or best[0] >= 0:
        return None
    return {'eta': -best[0], 'cylinders': [(float(z), float(c)) for z, c in unpack(best[1])]}


def _refine(trial, s, t, index, D, basis_s, basis_t, k, lam):
    """Joint Nelder–Mead on (ln θ'_S, ln θ'_T, telescope) from a grid seed; the lenses are re-designed each step."""
    from scipy.optimize import minimize
    eta0, theta_s, theta_t, ls, lt, gap, found, half_width = trial
    mat_s, mat_t = ls.index, lt.index

    def build(x):
        a, b = math.exp(x[0]), math.exp(x[1])
        l1 = lens_module.design(s, a, mat_s, 'source')
        l2 = lens_module.design(t, b, mat_t, 'target')
        g = D - (l1.port_distance + l1.thickness) - (l2.port_distance + l2.thickness)
        return a, b, l1, l2, g

    def cost(x):
        try:
            a, b, l1, l2, g = build(x)
        except DomainError:
            return 1.0
        cyl = [(x[2], x[3]), (x[4], x[5])]
        at = SPACING_M
        for z, c in cyl:
            if z < at or abs(c) * (index - 1) * half_width > CYLINDER_NA:
                return 1.0
            at = z + _thickness(c, half_width) + SPACING_M
        if at > g:
            return 1.0
        q1 = lens_module.equivalent_q(s, l1)
        q2 = tuple(-q.conjugate() for q in lens_module.equivalent_q(t, l2))
        (qt, qs), _ = _chain(q1, cyl, g, half_width, index)
        try:
            return -_overlap((qt, qs), q2, basis_s, basis_t, k)
        except (ValueError, ZeroDivisionError, np.linalg.LinAlgError):
            return 1.0
    x0 = [math.log(theta_s), math.log(theta_t)] + [v for z, c in found['cylinders'] for v in (z, c)]
    r = minimize(cost, x0, method='Nelder-Mead', options={'xatol': 1e-10, 'fatol': 1e-14, 'maxiter': 6000})
    if r.fun >= -eta0:
        return trial
    a, b, l1, l2, g = build(r.x)
    for l, mat in ((l1, ls.material), (l2, lt.material)):
        l.material = mat
    return (-r.fun, a, b, l1, l2, g, {'eta': -r.fun, 'cylinders': [(r.x[2], r.x[3]), (r.x[4], r.x[5])]}, half_width)


def _outline(c: CylLens, samples=24):
    """Drawing edges [mm]: the profile section (curved), the generator section and both face outlines."""
    axis, u = np.asarray(c.axis), np.asarray(c.profile)
    g = np.cross(axis, u)
    v, back = np.asarray(c.vertex), np.asarray(c.back_vertex)
    r = np.linspace(-c.half_width, c.half_width, 2 * samples + 1)
    sag = c.curvature * r ** 2 / (1 + np.sqrt(np.clip(1 - (c.curvature * r) ** 2, 1e-12, None)))
    front = v + np.outer(sag, axis) + np.outer(r, u)
    flat = back + np.outer(r, u)
    profile = np.vstack([front, flat[::-1], front[:1]])
    hl = c.half_length
    generator = np.vstack([v - g * hl, v + g * hl, back + g * hl, back - g * hl, v - g * hl])
    face = np.vstack([front - g * hl, (front + g * hl)[::-1], front[:1] - g * hl])
    rear = np.vstack([flat - g * hl, (flat + g * hl)[::-1], flat[:1] - g * hl])
    return [(x * 1e3).tolist() for x in (profile, generator, face, rear)]


def scene_entry(c: CylLens):
    return {'id': c.label, 'side': 'middle', 'kind': 'cylindrical',
            'flat_vertex_mm': list(np.asarray(c.back_vertex) * 1e3), 'curved_vertex_mm': list(np.asarray(c.vertex) * 1e3),
            'axis': list(c.axis), 'profile_axis': list(c.profile), 'focal_length_um': c.focal_length * 1e6,
            'thickness_um': c.thickness * 1e6, 'clear_radius_um': c.half_width * 1e6, 'half_length_um': c.half_length * 1e6,
            'relative_index': c.index, 'material': c.material.get('label'), 'material_source': c.material.get('source'),
            'outline_mm': _outline(c)}


def _scene(ls, cyls, lt, q_s1, ports, basis_s, lam):
    """Gap and cylinder segments between the two lens exits with paraxial radii, then the two lens ends."""
    start, end = np.asarray(ls.curved_vertex, float), np.asarray(lt.curved_vertex, float)
    direction = (end - start) / np.linalg.norm(end - start)
    stops = [start]
    for c in cyls:
        stops += [np.asarray(c.vertex, float), np.asarray(c.back_vertex, float)]
    stops.append(end)
    q = (q_s1[0], q_s1[1])
    samples, segments, distance = [], [], 0.0
    for index in range(len(stops) - 1):
        p0, p1 = stops[index], stops[index + 1]
        length = float(np.linalg.norm(p1 - p0))
        glass = index % 2 == 1
        if glass:
            c = cyls[index // 2]
            mt, ms = lens_matrices(c.curvature, c.thickness, c.index)
            after = (abcd(q[0], mt), abcd(q[1], ms))
            r0, r1 = [_radius(x, lam) for x in q], [_radius(x, lam) for x in after]
        for k in range(13):
            z = length * k / 12
            if glass:
                f = k / 12
                rt, rs = (1 - f) * r0[0] + f * r1[0], (1 - f) * r0[1] + f * r1[1]
                curv = {}
            else:
                rt, rs = _radius(q[0] + z, lam), _radius(q[1] + z, lam)
                curv = {'curvature_ts_per_m': [(1 / (q[0] + z)).real, (1 / (q[1] + z)).real]}
            samples.append({'segment': index, 'distance_mm': (distance + z) * 1e3, 'point_mm': list((p0 + direction * z) * 1e3),
                            'radius_t_um': rt * 1e6, 'radius_s_um': rs * 1e6, **curv, **({'medium': 'lens'} if glass else {})})
        q = after if glass else (q[0] + length, q[1] + length)
        segments.append({'start_mm': list(p0 * 1e3), 'end_mm': list(p1 * 1e3), 'length_mm': length * 1e3,
                         'direction': list(direction), 't_axis': list(basis_s[0]), 's_axis': list(basis_s[1]),
                         **({'medium': 'lens', 'relative_index': cyls[index // 2].index} if glass else {})})
        distance += length
    scene = {'mirrors': [], 'path': {'points_mm': [list(p * 1e3) for p in stops], 'segments': segments,
                                     'total_length_mm': distance * 1e3},
             'beam': {'definition': '1/e² intensity radius, paraxial, per principal axis', 'samples': samples}}
    lens_module.extend_scene(scene, ls, ports.source)
    lens_module.extend_scene(scene, lt, ports.target)
    lenses = scene['lenses']
    scene['lenses'] = [lenses[0], *(scene_entry(c) for c in cyls), lenses[1]]
    return scene


def study(engine_document, ports, info, constraints, tolerances=None):
    """Rotational pair + one cylinder for collinear Ports with an elliptical mode; None when both modes are round."""
    from .direct import GAP_MIN_M, _basis, _divergence, _metrics, _status
    from .freeform import surface_violation
    ok, ratios = elliptical(ports)
    if not ok:
        return None
    s, t = ports.source, ports.target
    D = info['separation_m']
    k = 2 * math.pi * s.mode.index / s.mode.wavelength
    lam = s.mode.wavelength / s.mode.index
    basis_s, basis_t = _basis(s), _basis(t)
    material = lens_module.choose_material(s, engine_document)
    designs = {'source': [], 'target': []}
    reasons = []
    for side in ('source', 'target'):
        port = getattr(ports, side)
        mat = lens_module.choose_material(port, engine_document)
        for theta in THETA_GRID:
            if theta >= _divergence(port) / 1.5:
                continue
            try:
                l = lens_module.design(port, theta, mat['index'], side)
            except DomainError as exc:
                reasons.append(f'{side} θ\' {theta}: {exc}')
                continue
            l.material = {**mat, 'relative_index': l.index}
            designs[side].append((theta, l))
    trials = []
    for theta_s, ls in designs['source']:
        q_s1 = lens_module.equivalent_q(s, ls)
        for theta_t, lt in designs['target']:
            gap = D - (ls.port_distance + ls.thickness) - (lt.port_distance + lt.thickness)
            if gap < 3 * GAP_MIN_M:
                continue
            q_t2 = tuple(-q.conjugate() for q in lens_module.equivalent_q(t, lt))
            w_mid = max(_radius(q_s1[0] + gap / 2, lam), _radius(q_s1[1] + gap / 2, lam))
            half_width = APERTURE_MARGIN * TAIL * w_mid
            found = _solve(q_s1, q_t2, gap, half_width, material['index'], basis_s, basis_t, k)
            if found:
                trials.append((found['eta'], theta_s, theta_t, ls, lt, gap, found, half_width))
    if not trials:
        return {'status': 'Fail', 'candidates': [], 'reasons': reasons,
                'reason': 'no rotational lens pair leaves room for a cylindrical telescope in the separation'}
    trials.sort(key=lambda r: -r[0])
    trials = [_refine(t_, s, t, material['index'], D, basis_s, basis_t, k, lam) for t_ in trials[:2 * CASES]]
    trials.sort(key=lambda r: -r[0])
    args = lens_module.system_args(ports)
    out = []
    seen = set()
    for eta, theta_s, theta_t, ls, lt, gap, found, half_width in trials:
        if len(out) >= CASES:
            break
        key = (theta_s, theta_t)
        if key in seen:
            continue
        seen.add(key)
        ls, lt = copy.deepcopy(ls), copy.deepcopy(lt)
        checks = [lens_module.fit_aplanatic(ls, _divergence(s)), lens_module.fit_aplanatic(lt, _divergence(t))]
        axis = np.asarray(s.direction, float)
        start = np.asarray(ls.curved_vertex, float)
        q_s1 = lens_module.equivalent_q(s, ls)
        cyls = []
        for i, (z, c) in enumerate(found['cylinders']):
            w_s = _radius(q_s1[1] + z, lam)
            cyls.append(CylLens(tuple(start + axis * z), tuple(axis), tuple(basis_s[0]), c, _thickness(c, half_width),
                                material['index'], half_width, max(half_width, APERTURE_MARGIN * TAIL * w_s),
                                {**material, 'relative_index': material['index']}, label=f'C{i + 1}'))
        elements = [*ls.surfaces(), *(x for c in cyls for x in c.surfaces()), *lt.surfaces()]
        check = nonparaxial.check(*args[:8], elements, *args[8:])
        pose = None
        if check['status'] != 'Invalid':
            try:
                pose = lens_module.pose_study(args, [ls, *cyls, lt], [])
                for entry, label in zip(pose['lenses'], ('L1', *(c.label for c in cyls), 'L2')):
                    entry['id'] = label
            except DomainError:
                pose = None
        scene = _scene(ls, cyls, lt, q_s1, ports, basis_s, lam)
        constraint = None
        for entry in scene['lenses']:
            points = lens_module.body_points(entry)
            hit = surface_violation(ports, constraints, points) if constraints is not None else None
            if hit and constraint is None:
                constraint = hit.replace('corrected surface', 'lens body')
        eta_np = check.get('normalized_mode_overlap')
        accepted = check['status'] == 'Computed' and constraint is None and (eta_np or 0) >= lens_module.LENS_ACCEPT_ETA
        rec = {'id': f'D-LC-{theta_s:g}-{theta_t:g}', 'family': 'direct_anamorphic', 'model': 'direct',
               'review': not accepted, 'accepted': accepted, 'review_status': check['status'],
               'roles': ['direct_lens'], 'role_labels': ['Lens 쌍 + Cylindrical Lens 직결'], 'role': 'direct_lens',
               'status': _status('Approximate', 'Computed' if accepted else 'Approximate'),
               'metrics': _metrics(scene, eta, eta_np), 'scene': scene, 'nonparaxial_check': check,
               'parameters_mm': {'separation': D * 1e3, 'lens_gap': gap * 1e3,
                                 **{f'{c.label}_from_L1': z * 1e3 for c, (z, _) in zip(cyls, found['cylinders'])},
                                 **{f'{c.label}_focal': c.focal_length * 1e3 for c in cyls},
                                 'telescope_magnification': -cyls[1].focal_length / cyls[0].focal_length},
               'theta_out_rad': theta_s, 'theta_out_target_rad': theta_t,
               'lenses': [lens_module.lens_record(ls, s),
                          *({'id': c.label, 'kind': 'cylindrical', 'side': 'middle', 'focal_length_um': c.focal_length * 1e6,
                             'thickness_um': c.thickness * 1e6, 'clear_half_width_um': c.half_width * 1e6,
                             'clear_half_length_um': c.half_length * 1e6, 'profile_axis': list(c.profile),
                             'material': material.get('label')} for c in cyls),
                          lens_module.lens_record(lt, t)],
               'lens_checks': [checks[0], *([None] * len(cyls)), checks[1]],  # aligned with `lenses`
               'lens_constraint': constraint, 'lens_pose': pose, 'freeform': None,
               'ray_transfer_check': None, 'ellipticity': ratios,
               'fit_history': [{'step': 'rotational pair + cylinder (paraxial)', 'eta': eta},
                               {'step': 'non-paraxial check', 'eta': eta_np or 0.0}]}
        try:
            system = alignment.System(args, [alignment.lens_body('L1', ls.surfaces()),
                                             *(alignment.lens_body(c.label, c.surfaces()) for c in cyls),
                                             alignment.lens_body('L2', lt.surfaces())])
            rec['alignment'] = alignment.study(system, tolerances)
        except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
            rec['alignment'] = {'status': 'Uncomputed', 'reason': str(exc)}
        out.append(rec)
    out.sort(key=lambda c: (not c['accepted'], -(c['metrics']['nonparaxial_overlap'] or 0)))
    good = any(c['accepted'] for c in out)
    return {'status': 'Computed' if good else 'Fail', 'candidates': out, 'reasons': reasons,
            'reason': None if good else 'no rotational pair + cylinder passes the non-paraxial check'}
