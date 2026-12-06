"""P4: aspheric micro-lens converters for Ports beyond the paraxial divergence guard.

A Port whose mode diverges faster than the frozen 0.1 rad guard (SiPh SSC, laser) cannot enter the
paraxial two-reflector search. A plano-convex singlet on the Port axis (flat side facing the Port)
expands the mode so that it leaves the lens with a small divergence; the beam just after the lens is
an equivalent Port inside the guard, and the unchanged search designs the relay from there.

Paraxial design (reduced ray matrices, indices relative to the ambient medium):

    output waist  w' = λ_m / (π θ'),   EFL f = π w₀ w' / λ_m,   curved side c₂ = n₀ / (f (n₀ − n_L))
    Port at the front focal point: d + t·n₀/n_L = f

The lens itself is high-NA, so it is never trusted paraxially: its conic and r⁴, r⁶ aspheric terms
are fitted by maximising the non-paraxial overlap of (Port → lens → plane) with the equivalent Port
mode, and the whole relay (lens, reflectors, lens) is checked non-paraxially. Candidates of this
family are therefore accepted only on the non-paraxial check, which is reported separately from the
paraxial family (the frozen guards still govern the paraxial model).
"""

import dataclasses
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize

from . import nonparaxial
from .gaussian import DomainError, Gaussian
from .geometry import add, mul, unit

LENS_EXPANSION_OPTIONS = (0.005, 0.0075, 0.01)  # tried in order; stops at the first with an accepted candidate  # output divergence θ' [rad]; small θ' puts the lens ≥ 10 Rayleigh ranges from the Port
THICKNESS_FRACTION = 0.5               # centre thickness as a fraction of the EFL
APERTURE_MARGIN = 1.6                  # clear radius = margin × 2.63 w at the curved surface
LENS_FIT_GRID = 65


@dataclass
class Lens:
    side: str                 # 'source' or 'target'
    vertex: tuple             # flat-side vertex (towards the Port)
    axis: tuple               # unit vector from the Port into the relay
    thickness: float
    index: float              # relative to the ambient medium
    curvature: float          # curved side, sag along `axis` measured from the flat side outwards
    conic: float = 0.0
    aspheric: tuple = (0.0, 0.0)
    flat_aspheric: tuple = ()     # even terms on the Port-side face
    flat_curvature: float = 0.0   # Port-side face curvature (0 = plano-convex); EFL and FFD are kept
    radius: float = 1e-3
    focal_length: float = 0.0
    port_distance: float = 0.0
    material: dict = field(default_factory=dict)

    @property
    def curved_vertex(self):
        return add(self.vertex, mul(self.axis, self.thickness))

    def surfaces(self, forward=True):
        """Refracting surfaces in propagation order (forward = Source → Target)."""
        flat = (self.vertex, self.flat_curvature, 0.0, self.flat_aspheric)
        curved = (self.curved_vertex, self.curvature, self.conic, self.aspheric)
        if self.side == 'source':
            order = [(flat, 1.0, self.index), (curved, self.index, 1.0)]
            axis = self.axis
        else:  # target lens: light meets the curved side first, travelling against `axis`
            order = [(curved, 1.0, self.index), (flat, self.index, 1.0)]
            axis = mul(self.axis, -1.0)
        out = []
        for (vertex, c, kappa, asph), n1, n2 in order:
            sign = 1.0 if self.side == 'source' else -1.0  # sag along the forward axis
            out.append(nonparaxial.refracting_surface(vertex, axis, sign * c, kappa, tuple(sign * a for a in asph),
                                                      n1, n2, self.radius))
        return out


def _reduced_matrix(lens):
    """Port-side reduced ray matrix of the lens from the flat vertex to the curved vertex."""
    n0, nl = 1.0, lens.index
    flat = np.array([[1.0, 0.0], [-(nl - n0) * lens.flat_curvature, 1.0]])
    inside = np.array([[1.0, lens.thickness / nl], [0.0, 1.0]])
    curved = np.array([[1.0, 0.0], [-(n0 - nl) * lens.curvature, 1.0]])
    return curved @ inside @ flat


def transform(q, lens):
    """Port q (physical, ambient) at the flat vertex → q just after the curved vertex (ambient)."""
    (a, b), (c, d) = _reduced_matrix(lens)
    return (a * q + b) / (c * q + d)


def design(port, theta_out, lens_index, side='source', label='Micro-lens'):
    """Paraxial plano-convex converter for one Port (`port` from external.adapt_ports, ambient medium)."""
    mode = port.mode
    theta = max(p['divergence_rad'] for p in mode.parameters())
    if math.sin(min(math.pi / 2, MIN_APERTURE_FACTOR * theta)) > MAX_RAY_SINE:
        raise DomainError(f'Port divergence {theta:.3f} rad is beyond a single aspheric singlet '
                          f'(rays to {MIN_APERTURE_FACTOR} × the 1/e² angle must stay below sin = {MAX_RAY_SINE})')
    lam_m = mode.wavelength / mode.index
    w0 = min(p['waist_radius_m'] for p in mode.parameters())
    w_out = lam_m / (math.pi * theta_out)
    f = math.pi * w0 * w_out / lam_m
    n_rel = lens_index / mode.index
    t = THICKNESS_FRACTION * f
    d = f - t / n_rel
    if d <= 0:
        raise DomainError('lens too thick for its focal length')
    curvature = 1.0 / (f * (1.0 - n_rel))
    axis = port.direction if side == 'source' else mul(port.direction, -1.0)
    vertex = add(port.position, mul(axis, d))
    lens = Lens(side, vertex, unit(axis), t, n_rel, curvature, focal_length=f, port_distance=d)
    set_bending(lens, 0.0)
    q_end = equivalent_q(port, lens)
    widest = max(math.sqrt(-lam_m / (math.pi * (1 / q).imag)) for q in q_end)
    lens.radius = APERTURE_MARGIN * math.sqrt(math.log(1e6) / 2) * widest
    lens.material = {'relative_index': n_rel}
    return lens


def equivalent_q(port, lens):
    """Per-axis q just after the lens, for the beam leaving the Port (target side: time-reversed)."""
    qs = port.mode.q
    if lens.side == 'target':
        qs = tuple(-q.conjugate() for q in qs)
    return tuple(transform(q + lens.port_distance, lens) for q in qs)


def equivalent_port_record(port, lens, wavelength, name):
    """Engine (M3A-1) Port record of the beam just after the lens (target side: just before it)."""
    from .design_document import _record
    qs = equivalent_q(port, lens)
    if lens.side == 'target':
        qs = tuple(-q.conjugate() for q in qs)
    g = Gaussian(*qs, port.mode.wavelength, port.mode.index)
    params = g.parameters()
    position = list(lens.curved_vertex)
    direction = list(port.direction)
    ev = {'provenance': 'assumed', 'source': f'Equivalent {name} Port after a designed plano-convex micro-lens '
                                             f'(EFL {lens.focal_length * 1e6:.2f} µm, paraxial reduced ray matrix)'}
    return {
        'position_m': _record(position, 'm', ev),
        'propagation_direction': _record(direction, '1', ev),
        'sagittal_axis': _record(list(port.sagittal), '1', ev),
        'reference_plane': _record({'id': f'{name}-lens', 'frame_id': 'world', 'side': 'external',
                                    'origin_m': position, 'normal': direction}, 'plane', ev),
        'polarization': _record({'treatment': 'scalar_ignored'}, '1', {'provenance': 'assumed', 'source': 'Scalar model'}),
        'mode_evidence': _record({'kind': 'gaussian_assumption', 'label': f'{name} after lens'}, 'evidence', ev),
        'mfd_ts_m': _record([2 * p['radius_m'] for p in params], 'm', ev),
        'wavefront_curvature_ts_per_m': _record([p['curvature_per_m'] for p in params], 'm^-1', ev),
    }


def collimator_profile(lens, samples=200):
    """Exact equal-path (Cartesian-oval) curved surface that collimates rays from the Port point.

    A ray leaving the Port at angle α meets the flat face at r₀ = d tan α, refracts to β (sin α = n sin β)
    and reaches the curved face at depth z behind the flat face, where equal optical path to a plane
    after the lens gives z = (d + (n − 1)t − d/cos α) / (n/cos β − 1) and r = r₀ + z tan β.
    Returns (r, sag relative to the curved vertex), out to the clear radius.
    """
    n, d, t = lens.index, lens.port_distance, lens.thickness
    rows = []
    for alpha in np.linspace(0, math.pi / 2 * 0.95, 4000):
        beta = math.asin(math.sin(alpha) / n)
        z = (d + (n - 1) * t - d / math.cos(alpha)) / (n / math.cos(beta) - 1)
        r = d * math.tan(alpha) + z * math.tan(beta)
        if z <= 0 or r > lens.radius:
            break
        rows.append((r, z - t))
    rows = np.array(rows)
    pick = np.linspace(0, len(rows) - 1, min(samples, len(rows))).astype(int)
    return rows[pick, 0], rows[pick, 1]


def fit_collimator(lens):
    """Conic and r⁴…r¹⁰ terms (curvature fixed by the paraxial design) fitted to the exact collimator profile."""
    from scipy.optimize import least_squares
    r, z = collimator_profile(lens)
    scale = max(r.max(), 1e-12)

    def residual(x):
        sag, _ = nonparaxial.asphere_sag(r * r, lens.curvature, x[0], tuple(a / scale ** (2 * i + 1) for i, a in enumerate(x[1:], start=1)))
        return (sag - z) / scale
    run = least_squares(residual, [-lens.index ** 2, 0, 0, 0, 0], method='lm')
    lens.conic = float(run.x[0])
    lens.aspheric = tuple(float(a / scale ** (2 * i + 1)) for i, a in enumerate(run.x[1:], start=1))
    return float(np.abs(residual(run.x)).max() * scale)


LENS_ACCEPT_ETA = 0.95   # Lens Family acceptance: converged non-paraxial η, no constraint (user decision 2026-11-24)
APLANATIC_TERMS = 4      # even aspheric terms per face (r⁴ … r¹⁰)
APLANATIC_FAN = 2.6      # fitted ray fan in units of the Port 1/e² half-angle (|A|² ≈ 1e-6 at the edge)
MAX_RAY_SINE = 0.85      # steepest ray a single aspheric singlet is asked to bend
CLEAR_DIRECTION = 1e-3   # [rad] exit-direction error allowed inside the clear aperture
MIN_APERTURE_FACTOR = 1.2  # the lens must pass rays to 1.2 × the 1/e² angle (1-D clip ≲ 2 %); the check counts the rest
SILICA_PORT_DIVERGENCE = math.asin(MAX_RAY_SINE) / APLANATIC_FAN  # ≈ 0.39 rad: silica fits the full fan; beyond, silicon
APLANATIC_RAYS = 48


def meridional(lens, alphas, plane_offset=1e-4):
    """Exit height and direction sine of meridional rays leaving the Port point at angles α."""
    axis = np.array(lens.axis)
    side = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    side = side - (side @ axis) * axis
    side /= np.linalg.norm(side)
    other = np.cross(axis, side)
    port = np.array(lens.vertex) - axis * lens.port_distance
    dirs = np.cos(alphas)[:, None] * axis + np.sin(alphas)[:, None] * side
    plane = np.array(lens.curved_vertex) + axis * plane_offset
    flipped = dataclasses.replace(lens, side='source')  # trace from the Port whichever end it serves
    ray = nonparaxial.trace_bundle(port, dirs, flipped.surfaces(), plane, np.array([side, other]).T, axis)
    return ray['alive'], ray['x'][:, 0], ray['u'][:, 0]


def set_bending(lens, flat_curvature):
    """Change the Port-side curvature keeping the EFL f and the Port at the front focal point (distance d):
    φ₂ = (1 − φ₁d)/f and t = n(1 − d/f)/φ₂ (reduced thick-lens relations)."""
    n, f, d = lens.index, lens.focal_length, lens.port_distance
    phi1 = (n - 1) * flat_curvature
    phi2 = (1 - phi1 * d) / f
    thickness = n * (1 - d / f) / phi2
    if phi2 <= 0 or thickness <= 0:
        raise DomainError('lens bending out of range')
    lens.flat_curvature, lens.curvature, lens.thickness = flat_curvature, phi2 / (1 - n), thickness


APLANATIC_BENDS = (0.0, 0.3, -0.3, 0.6)   # Port-side curvature × f; the plano-convex start is the collimator


def _aplanatic_setup(lens, angle):
    """Collimator start (mutates lens) and the fit's fixed quantities."""
    fit_collimator(lens)
    top = min(math.asin(MAX_RAY_SINE), APLANATIC_FAN * angle)
    stages = sorted({min(top, k * angle) for k in (1.0, 1.6, 2.2, APLANATIC_FAN)})  # widen the fan step by step
    scale = lens.radius
    f = lens.focal_length
    curved = list(lens.aspheric) + [0.0] * (APLANATIC_TERMS - len(lens.aspheric))
    start = [0.0, lens.conic, *(a * scale ** (2 * i + 1) for i, a in enumerate(curved[:APLANATIC_TERMS], start=1)),
             *([0.0] * APLANATIC_TERMS)]
    return top, stages, scale, f, start


def _aplanatic_functions(lens, angle, top, scale, f):
    def apply(x):
        set_bending(lens, x[0] / f)
        lens.conic = x[1]
        lens.aspheric = tuple(a / scale ** (2 * i + 1) for i, a in enumerate(x[2:2 + APLANATIC_TERMS], start=1))
        lens.flat_aspheric = tuple(a / scale ** (2 * i + 1) for i, a in enumerate(x[2 + APLANATIC_TERMS:], start=1))

    def residual(x, alphas):
        weight = np.exp(-(np.sin(alphas) / max(angle, 1e-9)) ** 2) + 0.05
        try:
            apply(x)
        except DomainError:
            return np.ones(2 * len(alphas)) * 10
        alive, height, direction = meridional(lens, alphas)
        r = np.concatenate([direction * f, height - f * np.sin(alphas)]) / scale
        r = np.where(np.concatenate([alive, alive]), r, 1.0)
        return r * np.concatenate([weight, weight])

    def fan(edge):
        return np.linspace(-edge, edge, 2 * APLANATIC_RAYS + 1)

    def score(x):
        """Largest exit-direction error of the rays the lens passes; a lens that passes too few rays scores π.
        (A misdirected edge ray is worse than a clipped one, so the least-squares cost alone does not choose.)"""
        try:
            apply(x)
        except DomainError:
            return math.pi
        alive, _, direction = meridional(lens, fan(top))
        if not alive.any():
            return math.pi
        reach = float(np.abs(fan(top)[alive]).max())
        short = math.sin(reach) < min(1.0, MIN_APERTURE_FACTOR * math.sin(min(angle, math.pi / 2)))
        return math.pi if short else float(np.abs(direction[alive]).max())
    return apply, residual, fan, score


def _aplanatic_chain(lens, angle, bend):
    """One bending start of the aplanatic fit: [(score, x)] after each widening stage (independent of the other
    starts, so the starts run in worker processes, P11)."""
    from scipy.optimize import least_squares
    top, stages, scale, f, start = _aplanatic_setup(lens, angle)
    _, residual, fan, score = _aplanatic_functions(lens, angle, top, scale, f)
    x = [bend, *start[1:]]
    out = []
    for edge in stages:
        x = least_squares(residual, x, args=(fan(edge),), method='trf', x_scale='jac', max_nfev=600).x
        out.append((score(x), x))
    return out


def fit_aplanatic(lens, angle):
    """Both faces aspheric so that the lens is aplanatic for the Port point: rays leave parallel to the
    axis (equal path) and at height f·sin α (Abbe sine condition), which keeps a Gaussian angular
    spectrum Gaussian across the aperture. Least squares on meridional rays up to 2.6 × the 1/e² angle (|A|² ≈ 1e-6), so the mapping does not fold inside the beam.
    Returns the largest residual direction [rad] and height error [m]."""
    import copy
    from . import parallel
    original = copy.deepcopy(lens)
    top, stages, scale, f, start = _aplanatic_setup(lens, angle)
    apply, residual, fan, score = _aplanatic_functions(lens, angle, top, scale, f)
    best = None
    for chain in parallel.pmap(_aplanatic_chain, [(copy.deepcopy(original), angle, bend) for bend in APLANATIC_BENDS]):
        for value, x in chain:
            if best is None or value < best[0]:
                best = (value, x)
    alphas = fan(top)
    apply(best[1])
    alive, height, direction = meridional(lens, alphas)
    # clear aperture: the height of the steepest ray up to which every ray leaves within CLEAR_DIRECTION of the axis.
    # Rays beyond it (near TIR, where the exit direction runs away and the mapping turns singular) are clipped.
    good = alive & (np.abs(direction) <= CLEAR_DIRECTION)
    half = alphas >= 0
    bad = np.where(half & ~good)[0]
    last = (bad[0] - 1) if bad.size else int(np.where(half)[0][-1])
    if last < int(np.where(half)[0][0]) + 1:
        raise DomainError('the fitted lens does not collimate even the paraxial rays')
    lens.radius = min(lens.radius, float(abs(height[last])) * (1 + 0.5 / APLANATIC_RAYS))
    reach = float(alphas[last])  # steepest Port ray the lens passes
    if math.sin(reach) < min(1.0, MIN_APERTURE_FACTOR * math.sin(min(angle, math.pi / 2))):
        raise DomainError(f'lens passes Port rays only to sin {math.sin(reach):.2f} '
                          f'(< {MIN_APERTURE_FACTOR} × the 1/e² angle {angle:.3f} rad)')
    core = np.abs(np.sin(alphas)) <= 1.5 * angle  # carries all but ~1e-2 of the power
    return {'max_direction_rad': float(np.abs(direction[alive & core]).max()),
            'max_sine_condition_error_m': float(np.abs(height - f * np.sin(alphas))[alive & core].max()),
            'rays_alive': bool(alive[core].all()), 'checked_to_angle_rad': float(1.5 * angle),
            'fitted_to_angle_rad': float(top), 'clear_radius_m': lens.radius, 'passes_to_angle_rad': reach,
            'passes_to_sine': math.sin(reach)}


def far_zone_ratio(port, lens):
    """Port-to-lens distance in Rayleigh ranges (the ray mapping needs the lens in the Port's far zone)."""
    return lens.port_distance / min(p['rayleigh_range_m'] for p in port.mode.parameters())


def system_args(ports):
    from .qtensor import port_beam
    q_s, a_s = port_beam(ports.source)
    q_t, a_t = port_beam(ports.target)
    k = 2 * math.pi * ports.source.mode.index / ports.source.mode.wavelength
    angle = max(p['divergence_rad'] for port in (ports.source, ports.target) for p in port.mode.parameters())
    return (np.linalg.inv(q_s), a_s, ports.source.position, ports.source.direction, np.linalg.inv(q_t), a_t,
            ports.target.position, ports.target.direction, k, angle)


LENS_ROUNDS = 1


def fit_system(ports, lenses, mirror_tuples, footprints, refit_lenses=False):
    """Lens aspheres and reflector sag terms that maximise the non-paraxial overlap of the whole relay.

    Valid because both ends are true Port waists (point-like emitter and focus in the far zone of
    the lens and reflectors). Alternates: lens conic + r⁴, r⁶ (Nelder–Mead on the exact overlap), then
    the reflector correction of freeform.correct with the lenses fixed, then the lenses again.
    """
    from . import freeform
    args = system_args(ports)
    wavelength = ports.source.mode.wavelength / ports.source.mode.index
    source_lens = [l for l in lenses if l.side == 'source']
    target_lens = [l for l in lenses if l.side == 'target']
    poly = [()] * len(mirror_tuples)

    def surfaces(poly_):
        prefix = [s for l in source_lens for s in l.surfaces()]
        suffix = [s for l in target_lens for s in l.surfaces()]
        middle = [nonparaxial.mirror_tuple(m[0], m[1], m[3], (m[4], m[5]), (m[6], m[7]), p) for m, p in zip(mirror_tuples, poly_)]
        return prefix, middle, suffix

    def eta(grid=LENS_FIT_GRID):
        prefix, middle, suffix = surfaces(poly)
        try:
            r = nonparaxial.overlap(*args[:8], [*prefix, *middle, *suffix], *args[8:], grid=grid)
        except DomainError:
            return 0.0
        ok = r['folded_power_fraction'] <= nonparaxial.FOLD_LIMIT and r['eta'] <= 1 + nonparaxial.CONVERGENCE_LIMIT
        return r['eta'] if ok and math.isfinite(r['eta']) else 0.0

    def fit_lenses():
        if not lenses:
            return
        def cost(x):
            for j, l in enumerate(lenses):
                rest = l.aspheric[2:] if len(l.aspheric) > 2 else ()
                l.conic, l.aspheric = x[3 * j], (x[3 * j + 1] / l.radius ** 3, x[3 * j + 2] / l.radius ** 5, *rest)
            return -eta()
        saved = [(l.conic, l.aspheric) for l in lenses]
        before = eta()
        start = [v for l in lenses for v in (l.conic, l.aspheric[0] * l.radius ** 3, l.aspheric[1] * l.radius ** 5)]
        best = minimize(cost, start, method='Nelder-Mead', options={'xatol': 1e-5, 'fatol': 1e-7, 'maxiter': 300})
        if -best.fun > before:
            cost(best.x)
        else:  # keep the higher-order collimator terms if the 3-term search does not improve
            for l, (kappa, asph) in zip(lenses, saved):
                l.conic, l.aspheric = kappa, asph

    history = [{'step': 'spherical lens, quadric reflectors', 'eta': eta()}]
    lens_checks = []
    for l in lenses:  # aplanatic two-asphere lens for the Port point (equal path + sine condition)
        port = getattr(ports, l.side)
        lens_checks.append(fit_aplanatic(l, max(p['divergence_rad'] for p in port.mode.parameters())))
    history.append({'step': 'aplanatic lens, quadric reflectors', 'eta': eta()})
    for round_ in range(LENS_ROUNDS):
        if refit_lenses:
            fit_lenses()
            history.append({'step': f'lens asphere {round_ + 1}', 'eta': eta()})
        prefix, _, suffix = surfaces([()] * len(mirror_tuples))
        result = freeform.correct(args, mirror_tuples, footprints, wavelength, prefix=prefix, suffix=suffix,
                                  domain_test=False)   # P12: lens families keep the P4 rule (accepted on the ray check)
        if result['check'].get('status') != 'Invalid':
            poly = result['poly']
        history.append({'step': f'reflector correction {round_ + 1}', 'eta': eta()})
    prefix, middle, suffix = surfaces(poly)
    check = nonparaxial.check(*args[:8], [*prefix, *middle, *suffix], *args[8:], domain_test=False)
    domain = nonparaxial.debye_domain(args[0], args[2], args[4], args[6], [*prefix, *middle, *suffix])
    if domain is not None and domain[0] < nonparaxial.DEBYE_MIN_RAYLEIGH:
        # P12: a reflector a few Rayleigh ranges from a Port waist without a lens; the ray check is then usually low
        # (docs/VALIDATION.md, P12), and the correction was fitted to it. Kept as in P4 and flagged.
        check['debye_domain'] = {'rayleigh_distance': domain[0], 'near_waist': domain[1],
                                 'note': 'reflector within 10 Rayleigh ranges of a waist: ray check outside its domain (P12)'}
    pose = pose_study(args, lenses, middle) if check['status'] != 'Invalid' else None
    return {'check': check, 'poly': poly, 'history': history, 'lens_checks': lens_checks, 'pose': pose,
            'mirror_elements': middle, 'args': args}


LENS_DECENTER_M = 1e-6   # lens placement study: ±1 µm across and along the axis, ±1 mrad tilt (one at a time)
LENS_TILT_RAD = 1e-3


def _rotate(v, pivot, angle):
    v, k = np.array(v, float), np.array(pivot, float)
    return v * math.cos(angle) + np.cross(k, v) * math.sin(angle) + k * (k @ v) * (1 - math.cos(angle))


def _transverse(axis):
    axis = np.array(axis, float)
    side = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    side = side - (side @ axis) * axis
    side /= np.linalg.norm(side)
    return side, np.cross(axis, side)


def lens_poses(lens):
    """(kind, step, moved lens) for decenter (two transverse axes), axial shift and tilt (about the lens middle)."""
    axis = np.array(lens.axis)
    e1, e2 = _transverse(axis)
    middle = np.array(lens.vertex) + axis * lens.thickness / 2
    for e in (e1, e2):
        for sign in (-1, 1):
            yield 'decenter', LENS_DECENTER_M, dataclasses.replace(lens, vertex=tuple(np.array(lens.vertex) + sign * LENS_DECENTER_M * e))
    for sign in (-1, 1):
        yield 'axial', LENS_DECENTER_M, dataclasses.replace(lens, vertex=tuple(np.array(lens.vertex) + sign * LENS_DECENTER_M * axis))
    for e in (e1, e2):
        for sign in (-1, 1):
            tilted = _rotate(axis, e, sign * LENS_TILT_RAD)
            yield 'tilt', LENS_TILT_RAD, dataclasses.replace(lens, axis=tuple(tilted), vertex=tuple(middle - tilted * lens.thickness / 2))


def pose_study(args, lenses, middle):
    """Non-paraxial loss [dB] when one lens or one reflector moves (one at a time), and the ±1 dB lens tolerances
    estimated from the computed losses (loss ∝ step² near the optimum, refined once)."""
    from .freeform import POSE_GRID, poses as reflector_poses

    def eta(lens_set, mirrors):
        elements = [*(s for l in lens_set if l.side == 'source' for s in l.surfaces()), *mirrors,
                    *(s for l in lens_set if l.side == 'target' for s in l.surfaces())]
        f = nonparaxial.field(*args[:8], elements, *args[8:], grid=POSE_GRID)
        return abs((f['amplitude'] * np.exp(1j * f['phase'])).sum()) ** 2 / f['norm']

    def loss(lens_set, mirrors):
        try:
            return -10 * math.log10(max(eta(lens_set, mirrors), 1e-300) / nominal)
        except DomainError:
            return float('inf')
    nominal = eta(lenses, middle)
    out = {'grid': POSE_GRID, 'lenses': [], 'reflectors_worst_loss_db': 0.0,
           'steps': {'decenter_um': LENS_DECENTER_M * 1e6, 'axial_um': LENS_DECENTER_M * 1e6, 'tilt_mrad': LENS_TILT_RAD * 1e3}}
    for index, lens in enumerate(lenses):
        worst = {}
        for kind, step, moved in lens_poses(lens):
            changed = list(lenses)
            changed[index] = moved
            worst[kind] = max(worst.get(kind, 0.0), loss(changed, middle))
        tolerance = {}
        for kind, value in worst.items():  # ±1 dB step, quadratic estimate refined by one more computed case
            step = LENS_DECENTER_M if kind != 'tilt' else LENS_TILT_RAD
            if not math.isfinite(value) or value <= 0:
                tolerance[kind] = None
                continue
            guess = step * math.sqrt(1.0 / value)
            moved = next(m for k, _, m in lens_poses(dataclasses.replace(lens)) if k == kind)
            scale = guess / step
            if kind == 'tilt':
                axis = np.array(lens.axis)
                e1, _ = _transverse(axis)
                tilted = _rotate(axis, e1, -guess)
                middle_point = np.array(lens.vertex) + axis * lens.thickness / 2
                moved = dataclasses.replace(lens, axis=tuple(tilted), vertex=tuple(middle_point - tilted * lens.thickness / 2))
            else:
                shift = (np.array(moved.vertex) - np.array(lens.vertex)) * scale
                moved = dataclasses.replace(lens, vertex=tuple(np.array(lens.vertex) + shift))
            changed = list(lenses)
            changed[index] = moved
            again = loss(changed, middle)
            tolerance[kind] = guess * math.sqrt(1.0 / again) if math.isfinite(again) and again > 0 else guess
        out['lenses'].append({
            'id': 'L1' if lens.side == 'source' else 'L2',
            'decenter_loss_db': worst['decenter'], 'axial_loss_db': worst['axial'], 'tilt_loss_db': worst['tilt'],
            'decenter_1db_um': tolerance['decenter'] * 1e6 if tolerance['decenter'] else None,
            'axial_1db_um': tolerance['axial'] * 1e6 if tolerance['axial'] else None,
            'tilt_1db_mrad': tolerance['tilt'] * 1e3 if tolerance['tilt'] else None})
    for changed in reflector_poses(middle):
        out['reflectors_worst_loss_db'] = max(out['reflectors_worst_loss_db'], loss(lenses, changed))
    return out


def lensed_constraints(constraints, lenses, ports):
    """P4c: on a lensed side the body is the lens with its Port: a cylinder of the lens radius (or the Port body's,
    if wider) from the lens exit vertex backwards, so the relay cannot fold back through the lens."""
    from dataclasses import replace
    from .search import PortBody
    if constraints is None or constraints.bodies is None:
        return constraints
    bodies = {b.name: b for b in constraints.bodies}
    for l in lenses:
        name = 'Source' if l.side == 'source' else 'Target'
        old = bodies.get(name)
        back = tuple(-v for v in l.axis)  # lens axis points from the Port into the relay, on either side
        radius = l.radius * 1.1
        if old is not None and old.kind == 'halfspace':
            bodies[name] = PortBody(name, 'halfspace', tuple(l.curved_vertex), back, old.t_axis, old.s_axis)
        elif old is not None and old.kind == 'box':
            bodies[name] = PortBody(name, 'box', tuple(l.curved_vertex), back, old.t_axis, old.s_axis,
                                    half_t=max(old.half_t, radius), half_s=max(old.half_s, radius))
        else:
            radius = max(radius, old.radius if old is not None else 0.0)
            s_axis = getattr(ports, l.side).sagittal
            bodies[name] = PortBody(name, 'fiber', tuple(l.curved_vertex), back, s_axis, s_axis, radius)
    return replace(constraints, bodies=tuple(bodies.values()))


def choose_material(port, engine_document=None):
    """Fused silica when it can take the whole fitted fan (θ ≤ 0.39 rad); silicon for steeper Ports (λ ≥ 1.2 µm).
    An explicit `lens_index` in the engine document overrides both."""
    from .materials import lens_material
    override = (engine_document or {}).get('lens_index')
    if override:
        return {'key': 'custom', 'label': 'Custom', 'index': override['value'], 'source': override.get('source', ''),
                'provenance': override.get('provenance', 'assumed'), 'uncoated_normal_transmission_two_faces': None}
    theta = max(p['divergence_rad'] for p in port.mode.parameters())
    if theta <= SILICA_PORT_DIVERGENCE:
        return lens_material('fused_silica', port.mode.wavelength)
    return lens_material('silicon', port.mode.wavelength)


def lens_family(engine_document, constraints, guard=0.1, options=LENS_EXPANSION_OPTIONS, cases=3, sides=None):
    """Micro-lens + two-reflector relays for Ports beyond the divergence guard (accepted only non-paraxially).

    `sides` forces the lensed Ports (P4d study). A lens on one Port only of a symmetric SMF pair was measured in P4d
    (T3, T4: no real exact-q power, Near-match η ≤ 0.76 unconverged) and is not tried automatically.
    """
    from .external import adapt_ports
    ports = adapt_ports(engine_document)
    if sides is None:
        sides = [side for side in ('source', 'target')
                 if max(p['divergence_rad'] for p in getattr(ports, side).mode.parameters()) > guard]
    if not sides:
        return None
    return _lens_family_sides(engine_document, constraints, ports, list(sides), options, cases)




def lens_body_clash(lenses, constraints):
    """First Port body that a designed (paraxial) lens volume enters, else None."""
    if constraints is None or constraints.bodies is None:
        return None
    from .search import body_violation
    for l in lenses:  # the paraxial lens is not yet bent/fitted: its volume is taken between the two vertices
        ends = [list(np.array(l.vertex) * 1e3), list(np.array(l.curved_vertex) * 1e3)]
        entry = {'outline_mm': [ends], 'flat_vertex_mm': list(np.array(l.vertex) * 1e3),
                 'curved_vertex_mm': list(np.array(l.curved_vertex) * 1e3), 'axis': list(l.axis),
                 'clear_radius_um': l.radius * 1e6}
        found = body_violation(constraints.bodies, body_points(entry), 'lens body', constraints.clearance)
        if found:
            return found
    return None


def _lens_family_sides(engine_document, constraints, ports, sides, options, cases):
    import copy
    from .search import APERTURE_FACTOR, design_continuous
    from .freeform import candidate_mirrors
    runs = []
    for theta in options:
        try:
            lenses = []
            for side in sides:
                port = getattr(ports, side)
                material = choose_material(port, engine_document)
                lenses.append(design(port, theta, material['index'], side))
                lenses[-1].material = {**material, 'relative_index': lenses[-1].index}
        except DomainError as exc:
            runs.append({'theta_out_rad': theta, 'status': 'Fail', 'reason': str(exc), 'candidates': [], 'sides': list(sides)})
            continue
        clash = lens_body_clash(lenses, constraints)
        if clash:  # P4d: the lens itself sits inside another Port's body (e.g. a fibre crossing the Source axis)
            runs.append({'theta_out_rad': theta, 'status': 'Fail', 'reason': f'constraint: {clash}', 'candidates': [],
                         'sides': list(sides)})
            continue
        equivalent = copy.deepcopy(engine_document)
        for l in lenses:
            equivalent[l.side] = equivalent_port_record(getattr(ports, l.side), l, ports.source.mode.wavelength, l.side)
        report = design_continuous(equivalent, lensed_constraints(constraints, lenses, ports),
                                   include_map=False, nonparaxial_checks=False)
        rows = []
        jobs = []
        for candidate in report['candidates'][:cases]:
            _, mirrors = candidate_mirrors(candidate, equivalent)
            tuples = [nonparaxial.mirror_tuple(m.vertex, m.normal, getattr(m, 'axis', None) or ports.source.sagittal,
                                               m.curvatures, m.half_aperture) for m in mirrors]
            footprints = [tuple(a / APERTURE_FACTOR for a in m.half_aperture) for m in mirrors]
            jobs.append((ports, [copy.deepcopy(l) for l in lenses], tuples, footprints))
        for candidate, (fit, fitted, error) in zip(report['candidates'][:cases], fit_systems(jobs)):
            if error is not None:
                rows.append({'id': candidate['id'], 'status': 'Fail', 'reason': error})
                continue
            rows.append({'id': candidate['id'], 'equivalent_candidate': candidate, 'status': fit['check']['status'],
                         'lens_checks': fit['lens_checks'], 'lens_objects': fitted, 'equivalent_document': equivalent,
                         'pose': fit['pose'], 'mirror_elements': fit['mirror_elements'], 'args': fit['args'],
                         'nonparaxial_check': fit['check'], 'fit_history': fit['history'],
                         'lenses': [lens_record(l, getattr(ports, l.side)) for l in fitted],
                         'reflector_terms': [[{'u_power': m, 'v_power': n, 'coefficient_si': c} for m, n, c in p] for p in fit['poly']]})
        reason = report.get('reason')
        counts = (report.get('search') or {}).get('screening_counts') or {}
        if report['status'] == 'Fail' and counts:  # P4c: name the dominant rejection (e.g. a lens-enlarged Port body)
            reason = f"{reason}; most rejected: {max(counts, key=counts.get)}"
        runs.append({'theta_out_rad': theta, 'status': report['status'], 'reason': reason, 'sides': list(sides),
                     'lenses': [lens_record(l, getattr(ports, l.side)) for l in lenses], 'candidates': rows})
        if any(r['status'] == 'Computed' and r['nonparaxial_check']['normalized_mode_overlap'] >= LENS_ACCEPT_ETA
               for r in rows if 'nonparaxial_check' in r):
            break  # a smaller θ' gives the larger, slower beam; the first expansion that works is kept
    return {'status': 'Review', 'sides': sides, 'runs': runs,
            'meaning': ('Micro-lens converters bring the beyond-guard Ports inside the paraxial guard; the two-reflector '
                        'relay is designed between the equivalent Ports, then the whole relay (lens, reflectors, lens) '
                        'is fitted and accepted only by the non-paraxial check (converged, η ≥ 0.95, lens body inside the constraints).')}


def _fit_job(ports, lenses, mirror_tuples, footprints):
    try:
        return fit_system(ports, lenses, mirror_tuples, footprints), lenses, None
    except DomainError as exc:
        return None, lenses, str(exc)


def fit_systems(jobs):
    """P11: fit_system for independent (ports, lenses, mirror_tuples, footprints) jobs, in worker processes when that
    helps. Returns [(fit or None, fitted lenses, DomainError text or None)] in order; the lenses are the fitted copies."""
    from . import parallel
    return parallel.pmap(_fit_job, jobs)


def lens_record(lens, port):
    return {'side': lens.side, 'flat_vertex_m': list(lens.vertex), 'axis': list(lens.axis),
            'port_side_curvature_per_m': lens.flat_curvature,
            'curved_vertex_m': list(lens.curved_vertex), 'thickness_m': lens.thickness,
            'relative_index': lens.index, 'curvature_per_m': lens.curvature, 'conic': lens.conic,
            'aspheric_even_si': list(lens.aspheric), 'flat_face_aspheric_even_si': list(lens.flat_aspheric), 'clear_radius_m': lens.radius,
            'focal_length_m': lens.focal_length, 'port_distance_m': lens.port_distance, 'material': lens.material,
            'far_zone_rayleigh_ranges': far_zone_ratio(port, lens)}


def outline(lens, samples=24):
    """Lens edges for drawing [mm]: two meridional sections (closed) and the two rim circles."""
    axis = np.array(lens.axis)
    side = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    side = side - (side @ axis) * axis
    side /= np.linalg.norm(side)
    other = np.cross(axis, side)
    flat, curved = np.array(lens.vertex), np.array(lens.curved_vertex)
    r = np.linspace(-lens.radius, lens.radius, 2 * samples + 1)
    z1, _ = nonparaxial.asphere_sag(r ** 2, lens.flat_curvature, 0.0, lens.flat_aspheric)
    z2, _ = nonparaxial.asphere_sag(r ** 2, lens.curvature, lens.conic, lens.aspheric)
    lines = []
    for radial in (side, other):
        front = flat + np.outer(z1, axis) + np.outer(r, radial)
        back = curved + np.outer(z2, axis) + np.outer(r, radial)
        lines.append(np.vstack([front, back[::-1], front[:1]]) * 1e3)
    phi = np.linspace(0, 2 * math.pi, 4 * samples + 1)
    ring = np.outer(np.cos(phi), side) + np.outer(np.sin(phi), other)
    for vertex, z in ((flat, z1[-1]), (curved, z2[-1])):
        lines.append((vertex + z * axis + lens.radius * ring) * 1e3)
    return [line.tolist() for line in lines]


def extend_scene(scene, lens, port, samples=12):
    """Add the Port → lens (Source) or lens → Port (Target) segments to a relay scene whose end is the
    equivalent Port at the lens curved vertex. Beam radii: Port mode in the gap (paraxial), linear inside the lens."""
    from .scene import _t_axis
    d, t = lens.port_distance, lens.thickness
    axis = lens.axis
    s_axis = list(port.sagittal)
    t_axis = _t_axis(port.sagittal, axis)
    relay = scene['beam']['samples']
    path = scene['path']

    def radii(z):  # Port mode at distance z downstream (Source) or upstream (Target) of the Port
        lam = port.mode.wavelength / port.mode.index
        shift = z if lens.side == 'source' else -z  # a Target mode is the beam arriving at the Port
        return [math.sqrt(-lam / (math.pi * (1 / (q + shift)).imag)) * 1e6 for q in port.mode.q]

    def seg(start, end, medium):
        return {'start_mm': list(np.array(start) * 1e3), 'end_mm': list(np.array(end) * 1e3),
                'length_mm': float(np.linalg.norm(np.subtract(end, start)) * 1e3),
                'direction': list(axis if lens.side == 'source' else mul(axis, -1.0)),
                't_axis': t_axis, 's_axis': s_axis, **({'medium': medium} if medium else {}),
                **({'relative_index': lens.index} if medium == 'lens' else {})}  # P9: Fresnel needs the lens index
    if lens.side == 'source':
        gap, glass = seg(port.position, lens.vertex, None), seg(lens.vertex, lens.curved_vertex, 'lens')
        end_gap, start_relay = radii(d), [relay[0]['radius_t_um'], relay[0]['radius_s_um']]
        new = []
        for k in range(samples + 1):
            z = d * k / samples
            r = radii(z)
            new.append({'segment': 0, 'distance_mm': z * 1e3, 'point_mm': list(np.add(port.position, np.multiply(axis, z)) * 1e3),
                        'radius_t_um': r[0], 'radius_s_um': r[1]})
        for k in range(samples + 1):
            f = k / samples
            new.append({'segment': 1, 'distance_mm': (d + f * t) * 1e3,
                        'point_mm': list(np.add(lens.vertex, np.multiply(axis, f * t)) * 1e3),
                        'radius_t_um': (1 - f) * end_gap[0] + f * start_relay[0],
                        'radius_s_um': (1 - f) * end_gap[1] + f * start_relay[1], 'medium': 'lens'})
        for sample in relay:
            sample['segment'] += 2
            sample['distance_mm'] += (d + t) * 1e3
        # the relay was designed from the equivalent Port at the paraxial curved vertex; the fitted (bent) lens ends
        # a few µm away along the same axis, so the first relay segment starts at the real exit vertex
        first = dict(path['segments'][0])
        first['start_mm'] = glass['end_mm']
        first['length_mm'] = float(np.linalg.norm(np.subtract(first['end_mm'], first['start_mm'])))
        path['total_length_mm'] += first['length_mm'] - path['segments'][0]['length_mm']
        path['points_mm'] = [list(np.array(port.position) * 1e3), list(np.array(lens.vertex) * 1e3),
                             glass['end_mm'], *path['points_mm'][1:]]
        path['segments'] = [gap, glass, first, *path['segments'][1:]]
        scene['beam']['samples'] = new + relay
    else:
        glass, gap = seg(lens.curved_vertex, lens.vertex, 'lens'), seg(lens.vertex, port.position, None)
        start_gap, end_relay = radii(d), [relay[-1]['radius_t_um'], relay[-1]['radius_s_um']]
        n, offset = len(path['segments']), path['total_length_mm']
        new = []
        for k in range(samples + 1):
            f = k / samples
            new.append({'segment': n, 'distance_mm': offset + f * t * 1e3,
                        'point_mm': list(np.add(lens.curved_vertex, np.multiply(axis, -f * t)) * 1e3),
                        'radius_t_um': (1 - f) * end_relay[0] + f * start_gap[0],
                        'radius_s_um': (1 - f) * end_relay[1] + f * start_gap[1], 'medium': 'lens'})
        for k in range(samples + 1):
            z = d * k / samples
            r = radii(d - z)
            new.append({'segment': n + 1, 'distance_mm': offset + (t + z) * 1e3,
                        'point_mm': list(np.add(lens.vertex, np.multiply(axis, -z)) * 1e3),
                        'radius_t_um': r[0], 'radius_s_um': r[1]})
        last = dict(path['segments'][-1])
        last['end_mm'] = glass['start_mm']
        last['length_mm'] = float(np.linalg.norm(np.subtract(last['end_mm'], last['start_mm'])))
        path['total_length_mm'] += last['length_mm'] - path['segments'][-1]['length_mm']
        path['points_mm'] = [*path['points_mm'][:-1], glass['start_mm'], list(np.array(lens.vertex) * 1e3),
                             list(np.array(port.position) * 1e3)]
        path['segments'] = [*path['segments'][:-1], last, glass, gap]
        scene['beam']['samples'] = relay + new
    path['total_length_mm'] += (d + t) * 1e3
    scene.setdefault('lenses', []).append({
        'id': 'L1' if lens.side == 'source' else 'L2', 'side': lens.side,
        'flat_vertex_mm': list(np.array(lens.vertex) * 1e3), 'curved_vertex_mm': list(np.array(lens.curved_vertex) * 1e3),
        'axis': list(lens.axis), 'focal_length_um': lens.focal_length * 1e6, 'thickness_um': lens.thickness * 1e6,
        'clear_radius_um': lens.radius * 1e6, 'port_distance_um': d * 1e6, 'relative_index': lens.index,
        'material': lens.material.get('label'), 'material_source': lens.material.get('source'),
        'uncoated_transmission': lens.material.get('uncoated_normal_transmission_two_faces'),
        'outline_mm': outline(lens)})
    return scene


BODY_SAMPLE_M = 25e-6  # spacing of the lens-volume samples tested against Port bodies (< a 125 µm fibre radius / 2)


def body_points(entry):
    """[m] Points filling a lens scene entry (its outline plus a volume grid of the bounding cylinder or, for a
    cylindrical lens, the bounding box), so that a thin Port body crossing the lens interior is detected (P4d: the
    outline alone missed a fibre passing through a lens side wall)."""
    outline_points = np.array([q for line in entry['outline_mm'] for q in line]) * 1e-3
    flat, curved = np.array(entry['flat_vertex_mm']) * 1e-3, np.array(entry['curved_vertex_mm']) * 1e-3
    axis = np.array(entry['axis'], float)
    z = outline_points @ axis
    z0, z1 = z.min(), z.max()
    centre = (flat + curved) / 2
    centre = centre - axis * (centre @ axis)  # transverse position of the lens axis
    radius = entry['clear_radius_um'] * 1e-6
    if entry.get('kind') == 'cylindrical':
        u = np.array(entry['profile_axis'], float)
        g = np.cross(axis, u)
        hu, hg = radius, entry['half_length_um'] * 1e-6
    else:
        u = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < 0.9 else [1.0, 0.0, 0.0])
        u /= np.linalg.norm(u)
        g = np.cross(axis, u)
        hu = hg = radius
    nz = max(int((z1 - z0) / BODY_SAMPLE_M) + 1, 2)
    nu, ng = max(int(2 * hu / BODY_SAMPLE_M) + 1, 3), max(int(2 * hg / BODY_SAMPLE_M) + 1, 3)
    Z, U, G = np.meshgrid(np.linspace(z0, z1, nz), np.linspace(-hu, hu, nu), np.linspace(-hg, hg, ng), indexing='ij')
    if entry.get('kind') != 'cylindrical':
        keep = U ** 2 + G ** 2 <= radius ** 2
        Z, U, G = Z[keep], U[keep], G[keep]
    volume = centre + np.outer(Z.ravel(), axis) + np.outer(U.ravel(), u) + np.outer(G.ravel(), g)
    return np.vstack([outline_points, volume])


def obstruction(scene, entry, tail=math.sqrt(math.log(1e6) / 2)):
    """A relay beam (edge at the 1e-6 tail) or a reflector patch that enters the lens body. `entry` is the
    scene lens record; segments that touch the lens (its own gap, glass and exit) are skipped."""
    flat = np.array(entry['flat_vertex_mm'])
    axis = np.array(entry['axis'])
    outline_points = np.array([q for line in entry['outline_mm'] for q in line])
    along = (outline_points - flat) @ axis
    low, high, radius = along.min(), along.max(), entry['clear_radius_um'] * 1e-3
    ends = [flat, np.array(entry['curved_vertex_mm'])]
    own = set()
    for j, segment in enumerate(scene['path']['segments']):
        points = [np.array(segment['start_mm']), np.array(segment['end_mm'])]
        if segment.get('medium') == 'lens' or any(np.linalg.norm(p - e) < 1e-6 for p in points for e in ends):
            own.add(j)

    def inside(point, margin):
        rel = np.array(point) - flat
        z = rel @ axis
        r = np.linalg.norm(rel - z * axis)
        return low - margin <= z <= high + margin and r <= radius + margin
    for sample in scene['beam']['samples']:
        if sample['segment'] in own:
            continue
        margin = tail * max(sample['radius_t_um'], sample['radius_s_um']) * 1e-3
        if inside(sample['point_mm'], margin):
            return f"relay beam passes through lens {entry['id']}"
    for mirror in scene['mirrors']:
        for row in mirror.get('surface_grid_mm') or []:
            for point in row:
                if inside(point, 0.0):
                    return f"reflector {mirror['id']} intersects lens {entry['id']}"
    return None
