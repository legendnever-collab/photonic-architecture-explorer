"""P7a: close lenses (끝면 근접 Lens) between two coaxial Ports, through glass and inside a substrate.

A lens array at a 127 µm or 50 µm FAU pitch must be smaller than the pitch, so it has to sit a few Rayleigh
ranges from the Port facet (see docs/PHYSICS.md, P7a). The earlier lens Families place every lens ≥ 10
Rayleigh ranges away (their ray check needs it) and size it with a fixed × 1.6 margin; neither works here.

This Family handles Ports on one axis (Target ahead of the Source, travelling the same way), with the medium
along the axis taken from the design document (ambient, and a glass block whose faces are normal to the axis).
Each Port gets one of three lens forms:

* ``singlet``  free-standing plano-convex singlet in the Port's medium (flat side to the Port, both faces fitted
  aplanatic as in the P4 Lens Family), placed at its front focal distance;
* ``surface``  one convex surface formed on the nearest block face (a lens on the substrate side face or on a
  cavity wall); the face position fixes the Port distance, only the power is free;
* ``bonded``   a lens body bonded to the Port facet (index-matched): the mode expands inside the lens material and
  leaves through one convex surface (fibre-tip / printed lens).

Sizing follows the pitch instead of a fixed margin: the clear radius is ``margin × 2.63 w`` at the surface and must
stay within ``fill × pitch / 2`` (or the user's maximum diameter). The pair is chosen on the exact paraxial Gaussian
overlap through the whole stack (reduced ABCD with the media), with each lens's power or position trimmed jointly,
and accepted only by the coaxial wave check (`wave.py`): converged, η ≥ 0.95, lens bodies inside the constraints and
the substrate. Single-surface lenses use the exact point-to-collimated conic κ = −(n₂/n₁)² (sign fixed in P11); singlets reuse the P4
aplanatic fit.
"""

from dataclasses import dataclass, field
import math

import numpy as np

from . import lens as lens_module, parallel, wave
from .external import Port
from .gaussian import DomainError, Gaussian
from .geometry import unit

TAIL = math.sqrt(math.log(1e6) / 2)  # 2.63: per-axis radius (in w) outside which < 1e-6 of the power lies
FILL = 0.9                 # lens diameter / pitch (the rest is the wall or dicing street between lenses)
DEFAULT_MARGIN = 1.15      # clear radius = margin × 2.63 w at the surface
MIN_MARGIN = 1.0
MIN_PORT_GAP = 5e-6        # free-standing singlet: flat face at least this far from the Port facet
CLEARANCE = 5e-6           # between a lens and a block face or the other lens
MIN_THICKNESS = 10e-6
MIN_EDGE = 5e-6           # singlet edge thickness between the two faces at the clear radius
DEFAULT_MAX_THICKNESS = 1.0e-3
BEAM_FACTORS = (1.0, 0.75, 0.55)   # output waist as a fraction of the largest the aperture allows
COAXIAL_LATERAL = 1e-6
COAXIAL_ANGLE = 1e-3
WAVE_RANK = 6              # paraxial pairs (best of each form pair first) refined on the field check
WAVE_CHECKED = 3           # of those, fully checked (convergence)
MIN_CONTRAST = 0.1         # lens index − medium index below which a singlet or bonded lens is not tried
ACCEPT_ETA = lens_module.LENS_ACCEPT_ETA


# ----------------------------------------------------------------------------------------------- layout
@dataclass
class Layout:
    wavelength: float
    origin: np.ndarray          # Source Port position (m)
    axis: np.ndarray            # unit, Source → Target
    t_axis: np.ndarray
    s_axis: np.ndarray
    length: float               # Port-to-Port distance along the axis (m)
    n_source: float
    n_target: float
    q_source: tuple             # physical q (t, s) of the Source mode in its medium
    q_target: tuple             # physical q (t, s) of the arriving Target mode
    planes: list                # [(z, n_before, n_after, label)] block faces strictly between the Ports
    source: Port
    target: Port
    block_label: str = ''
    block_index: float | None = None
    fold: dict | None = None    # P10: plane fold mirror {'z', 'point', 'normal', 'incidence_deg'} (unfolded frame)
    ambient: float = 1.0


def _native(document, name):
    p = document['ports'][name]
    block = document.get('medium_block')
    n = block['index'] if p.get('medium') == 'block' and block else document['ambient_index']
    wavelength = document['wavelength_nm'] * 1e-9
    mode = Gaussian.from_radii(tuple(v * 0.5e-6 for v in p['mfd_um']), wavelength, n,
                               tuple(p.get('wavefront_curvature_per_m') or (0.0, 0.0)))
    return Port(tuple(v * 1e-3 for v in p['position_mm']), tuple(unit(p['direction'])),
                tuple(unit(p['sagittal_axis'])), mode), n


def _fold_point(source, target):
    """P10: where the Source axis meets the Target axis (a plane fold mirror sits there), or None."""
    p1, d1 = np.array(source.position), np.array(source.direction)
    p2, d2 = np.array(target.position), np.array(target.direction)
    w = p1 - p2
    b = float(d1 @ d2)
    if abs(1 - b * b) < 1e-9:
        return None
    a1 = (b * float(d2 @ w) - float(d1 @ w)) / (1 - b * b)
    a2 = (float(d2 @ w) - b * float(d1 @ w)) / (1 - b * b)
    m1, m2 = p1 + a1 * d1, p2 + a2 * d2
    if np.linalg.norm(m1 - m2) > COAXIAL_LATERAL or a1 <= 0 or a2 >= 0:
        return None
    return 0.5 * (m1 + m2), a1, -a2


def _crossings(block, document, start, direction, z0, z1):
    """Block faces crossed by the ray start + direction·τ for 0 < τ < z1 − z0: [(z0 + τ, n_before, n_after, label)]."""
    if not block:
        return [], None
    normal = np.array(unit(block['surface_normal']))
    point = np.array(block['surface_point_mm']) * 1e-3
    n_b, n_a = block['index'], document['ambient_index']
    thick = block['thickness_mm'] * 1e-3 if block.get('thickness_mm') else None
    label = block.get('label') or 'Glass'
    slope = -float(direction @ normal)
    depth0 = -float((start - point) @ normal)
    out = []
    if abs(slope) < 1e-12:
        return out, None
    span = z1 - z0
    for level, name in ((0.0, 'surface'), (thick, 'bottom')):
        if level is None:
            continue
        tau = (level - depth0) / slope
        if 1e-9 < tau < span - 1e-9:
            if abs(abs(slope) - 1) > 1e-6:   # a crossed face must be normal to the axis
                return out, 'block face oblique to the Port axis (close lenses support faces normal to the axis)'
            inside_after = 0 <= depth0 + slope * (tau + 1e-9) <= (thick if thick is not None else math.inf)
            out.append((z0 + tau, n_a if inside_after else n_b, n_b if inside_after else n_a, f'{label} {name}'))
    return out, None


def layout(document):
    """Coaxial layout (P10: or two axes meeting at a plane fold mirror, unfolded), or (None, reason)."""
    source, n_s = _native(document, 'source')
    target, n_t = _native(document, 'target')
    d = np.array(source.direction)
    rel = np.array(target.position) - np.array(source.position)
    along = float(rel @ d)
    lateral = float(np.linalg.norm(rel - along * d))
    angle = math.acos(max(-1.0, min(1.0, float(d @ np.array(target.direction)))))
    fold = None
    target_sag = np.array(target.sagittal)
    if along <= 0 or lateral > COAXIAL_LATERAL or angle > COAXIAL_ANGLE:
        meet = _fold_point(source, target)
        if meet is None:
            return None, 'Ports are neither on one axis nor on two axes that meet (close lenses: coaxial or one fold mirror)'
        point, l1, l2 = meet
        normal = d - np.array(target.direction)
        normal /= np.linalg.norm(normal)
        incidence = math.degrees(math.acos(min(1.0, abs(float(d @ normal)))))
        fold = {'z': l1, 'point': point, 'normal': normal, 'incidence_deg': incidence}
        along = l1 + l2
        target_sag = target_sag - 2 * float(target_sag @ normal) * normal   # unfolded Target axes
    s = np.array(source.sagittal)
    t = np.cross(s, d)
    t /= np.linalg.norm(t)
    ts, tt = (p['waist_radius_m'] for p in target.mode.parameters())
    if abs(ts - tt) > 1e-3 * max(ts, tt) and abs(abs(float(target_sag @ s)) - 1) > 1e-6:
        return None, 'elliptical Target mode rolled against the Source axes'
    block = document.get('medium_block')
    label = (block.get('label') or 'Glass') if block else ''
    if fold is None:
        planes, why = _crossings(block, document, np.array(source.position), d, 0.0, along)
    else:
        planes, why = _crossings(block, document, np.array(source.position), d, 0.0, fold['z'])
        p2, why2 = _crossings(block, document, fold['point'], np.array(target.direction), fold['z'], along)
        planes, why = planes + p2, why or why2
    if why:
        return None, why
    planes.sort()
    q_t = target.mode.q
    return Layout(source.mode.wavelength, np.array(source.position), d, t, s, along, n_s, n_t, source.mode.q, q_t,
                  planes, source, target, label, block['index'] if block else None, fold,
                  document['ambient_index']), None


# ----------------------------------------------------------------------------------------------- paraxial
def trace(q, n, elements, z_end, z_start=0.0, samples=None):
    """Physical q (t, s) at z_end after the elements [(z, n1, n2, c)] and GRIN segments (z, 'grin', n0, g, length)
    (reduced ABCD). `samples`: also return [(z, q, n)] at those positions (inside a GRIN: at its ends only)."""
    qh = [v / n for v in q]
    z = z_start
    out = []
    marks = sorted([(e[0], 1, e) for e in elements if z_start <= e[0] <= z_end]
                   + [(s, 0, None) for s in (samples or [])], key=lambda m: (m[0], m[1]))
    inside_until = -math.inf
    for zm, kind, e in marks:
        if kind == 0 and zm < inside_until:
            out.append((zm, tuple(v * n for v in qh), n))   # sample inside a GRIN: reported at its entrance
            continue
        qh = [v + (zm - z) / n for v in qh]
        z = zm
        if kind == 1 and e[1] == 'grin':
            _, _, n0, g, length = e
            c, s_ = math.cos(g * length), math.sin(g * length)
            A, B, C, D = c, s_ / (n0 * g), -n0 * g * s_, c
            qh = [(A * v + B) / (C * v + D) for v in qh]
            n = n0
            z = zm + length
            inside_until = z
        elif kind == 1:
            _, n1, n2, c = e
            phi = (n2 - n1) * c
            qh = [v / (1 - phi * v) for v in qh]
            n = n2
        else:
            out.append((zm, tuple(v * n for v in qh), n))
    qh = [v + (z_end - z) / n for v in qh]
    return (tuple(v * n for v in qh), n, out) if samples is not None else (tuple(v * n for v in qh), n)


def radius(q, wavelength, n):
    return math.sqrt(-wavelength / (math.pi * n * (1 / complex(q)).imag))


def overlap_axes(q1, q2, wavelength, n):
    """Exact overlap of two aligned Gaussians (same plane, same medium), product over the two axes."""
    k = 2 * math.pi * n / wavelength
    eta = 1.0
    for a, b in zip(q1, q2):
        A1, A2 = 0.5j * k / a, 0.5j * k / b
        eta *= 2 * math.sqrt(A1.real * A2.real) / abs(A1 + A2.conjugate())
    return eta


# ----------------------------------------------------------------------------------------------- sides
@dataclass
class SideDesign:
    """One Port's lens in that Port's own frame (Port at z = 0, z towards the other Port)."""
    form: str
    surfaces: list              # wave.Surface / wave.Plane / wave.Grin in the side frame
    paraxial: list              # [(z, n1, n2, c)] and GRIN tuples (z, 'grin', n0, g, length)
    n_port: float               # medium the Port launches into (lens material for a bonded lens or a GRIN)
    extent: tuple               # (z_min, z_max) of the lens body
    radius: float
    replaces_plane: float | None = None     # a block face consumed by a surface lens
    label: str = ''
    material: dict = field(default_factory=dict)
    focal_length: float = 0.0
    lens: object = None         # lens.Lens for a singlet (side frame)
    notes: dict = field(default_factory=dict)
    profile: str | None = None  # P7b manufacturing profile key

    def apply(self, trim):
        """(paraxial elements, wave elements) in the side frame with the trim applied: an axial shift of a singlet
        (m), a length change of a GRIN segment (m), or a relative power change of a single surface (a surface lens
        keeps its rim on the face). P11: a bare Port (form 'none') has no element."""
        if self.form == 'none':
            return [], []
        if self.form in ('singlet', 'singlet1', 'singlet2'):
            par = [(z + trim, *rest) for z, *rest in self.paraxial]
            surfs = [wave.Surface(x.z + trim, x.curvature, x.conic, x.aspheric, x.n_before, x.n_after, x.radius,
                                  x.outside, x.label) for x in self.surfaces]
            return par, surfs
        if self.form == 'grin':
            g = self.surfaces[0]
            seg = wave.Grin(g.z, g.length + trim, g.n0, g.g, g.core_radius, g.n_clad, g.label)
            exit_plane = self.surfaces[1]
            plane = wave.Plane(exit_plane.z + trim, exit_plane.n_before, exit_plane.n_after, exit_plane.label)
            z0, tag, n0, gg, length = self.paraxial[0]
            return [(z0, tag, n0, gg, length + trim), (plane.z, plane.n_before, plane.n_after, 0.0)], [seg, plane]
        k = next(i for i, x in enumerate(self.surfaces) if isinstance(x, wave.Surface))
        x = self.surfaces[k]
        c = x.curvature * (1 + trim)
        z = x.z
        if self.form == 'surface':
            z = self.replaces_plane - _sag_at(c, x.conic, x.radius)
        surfs = list(self.surfaces)
        surfs[k] = wave.Surface(z, c, x.conic, x.aspheric, x.n_before, x.n_after, x.radius, x.outside, x.label)
        par = list(self.paraxial)
        j = next(i for i, e in enumerate(par) if e[1] != 'grin' and e[3] != 0.0)
        _, n1, n2, _ = par[j]
        par[j] = (z, n1, n2, c)
        return par, surfs


def _w0(q, wavelength, n):
    return min(math.sqrt(wavelength * v.imag / (math.pi * n)) for v in q)


def _port_q(q, n_from, n_to):
    """Index-matched hand-over of the Port mode into another medium at the facet (field continuous)."""
    return tuple(v * n_to / n_from for v in q)


def _sag_at(c, kappa, r):
    root = 1 - (1 + kappa) * c * c * r * r
    if root <= 0:
        raise DomainError('surface too steep for its clear aperture (conic beyond its rim)')
    return c * r * r / (1 + math.sqrt(root))


def _surface_side(kind, q, n_port, wavelength, z_face, n1, n2, r_max, margin, d_red_fixed=None, w_out=None,
                  material=None, n_layer=None):
    """Single convex surface: `surface` on a face at z_face (Port distance fixed), or `bonded` (lens body of index n1
    on the facet, surface at the distance that collimates to w_out). `n_layer`: a surface lens of another material
    than the face's (P7b): the lens surface goes n1 → n_layer and a planar interface n_layer → n2 sits at the face."""
    face_n1, face_n2 = n1, n2
    layer = kind == 'surface' and n_layer is not None and abs(n_layer - max(n1, n2)) > 1e-3
    entry = n2 > n1            # the block (denser than the ambient, validated) is beyond the face: the bump faces the Port
    if layer:                  # the bump is made of the layer material on the block side of the face
        if entry:
            n2 = n_layer
        else:
            n1 = n_layer
    w0 = _w0(q, wavelength, n_port)
    if kind == 'bonded':
        f_red = math.pi * w0 * w_out / wavelength
        z_v = n1 * f_red
        q_in = _port_q(q, n_port, n1)
        n_launch = n1
    else:
        q_in, n_launch = q, n_port
        z_v = z_face
    for _ in range(4):  # the vertex sits ahead of the face by the rim sag
        D = z_v / n_launch if d_red_fixed is None else d_red_fixed
        phi = 1 / D
        c = phi / (n2 - n1)
        kappa = -(n2 / n1) ** 2   # P11 fix: plane wave in n2 focusing to the Port point in n1
        from scipy.optimize import brentq
        def w_on(r):   # beam radius where the surface is at radius r (P11: a bonded ellipsoid curves back
            z = z_v + (_sag_at(c, kappa, r) if kind == 'bonded' else 0.0)   # toward the Port, where the beam is narrower)
            return max(radius(v, wavelength, n_launch) for v in trace(q_in, n_launch, [], z)[0])
        w = w_on(0.0)
        R = margin * TAIL * w
        if kind == 'bonded' and (1 + kappa) * c * c * R * R >= 1 - 1e-9:
            r_rim = (1 - 1e-6) / (abs(c) * math.sqrt(1 + kappa))
            if r_rim < margin * TAIL * w_on(r_rim):
                raise DomainError(f'surface too steep: the tail of the beam ({margin * TAIL:.2f} w) passes the '
                                  f'conic rim r {r_rim * 1e6:.1f} µm')
            R = brentq(lambda r: r - margin * TAIL * w_on(r), 1e-9, r_rim, xtol=1e-10)
        w_r = w_on(min(R, r_max))
        if R > r_max:
            R = r_max
        if R < MIN_MARGIN * TAIL * w_r * 0.999:
            raise DomainError(f'the beam at the surface (w {w_r * 1e6:.1f} µm) needs a clear radius '
                              f'{MIN_MARGIN * TAIL * w_r * 1e6:.1f} µm > {r_max * 1e6:.1f} µm')
        rim = _sag_at(c, kappa, R)
        if kind == 'surface':
            new = z_face - rim
            if abs(new - z_v) < 1e-12:
                break
            z_v = new
        else:
            break
    if z_v <= 0:
        raise DomainError('the face is closer to the Port than the lens sag')
    outside = 'flat' if kind == 'surface' else 'absent'
    surf = wave.Surface(z_v, c, kappa, (), n1, n2, R, outside, 'surface lens' if kind == 'surface' else 'bonded lens')
    extent = (min(z_v, z_v + rim), max(z_v, z_v + rim)) if kind == 'surface' else (0.0, max(z_v, z_v + rim))
    elements = [(z_v, n1, n2, c)]
    surfaces = [surf]
    if layer and entry:        # air → lens layer (curved) → block (plane at the face)
        elements.append((z_face, n2, face_n2, 0.0))
        surfaces.append(wave.Plane(z_face, n2, face_n2, 'lens layer / face'))
    elif layer:                # block → lens layer (plane at the face) → air (curved)
        elements.insert(0, (z_face, face_n1, n1, 0.0))
        surfaces.insert(0, wave.Plane(z_face, face_n1, n1, 'face / lens layer'))
    body = abs(rim) if kind == 'surface' else max(z_v, z_v + rim)
    return SideDesign(kind, surfaces, elements, n_launch, extent, R, z_face if kind == 'surface' else None,
                      material=material or {}, focal_length=1 / phi,
                      notes={'beam_radius_at_surface_um': w * 1e6, 'rim_sag_um': rim * 1e6, 'max_sag_um': abs(rim) * 1e6,
                             'body_length_um': body * 1e6, 'port_distance_um': z_v * 1e6, 'conic': kappa})


def refine_surface(surf, q_in, n_launch, L, q_far, wavelength, maxfev=300):
    """P11: tune conic, r⁴ and r⁶ terms, vertex power and position of one surface on the near-field η from a Port
    (q_in, launched into n_launch at z = 0) to the wanted beam q_far at z = L. Returns (surface, η)."""
    from scipy.optimize import minimize
    R = surf.radius
    scale_r = R ** np.arange(4, 11, 2)
    a0 = np.array(tuple(surf.aspheric) + (0.0,) * (4 - len(surf.aspheric))) * scale_r
    def build(x):
        a = (a0 + np.r_[x[1:3], 0.0, 0.0]) / scale_r
        return wave.Surface(surf.z + x[4] * 1e-6, surf.curvature * (1 + x[3]), surf.conic + x[0], tuple(a),
                            surf.n_before, surf.n_after, R, surf.outside, surf.label)
    def cost(x):
        try:
            r = wave.coupling(wave.Stack(L, n_launch, [build(x)]), wavelength, q_in, q_far, 2 * R)
        except (DomainError, ValueError, FloatingPointError, ZeroDivisionError):
            return 1.0
        return -r['eta']
    run = minimize(cost, np.zeros(5), method='Nelder-Mead',
                   options={'maxfev': maxfev, 'xatol': 1e-6, 'fatol': 1e-6, 'adaptive': True,
                            'initial_simplex': np.vstack([np.zeros(5), np.diag([0.5, 0.2, 0.2, 0.05, 4.0])])})
    start = -cost(np.zeros(5))
    if -run.fun <= start:
        return surf, start
    return build(run.x), -run.fun


def _focus_side(q, n_port, wavelength, q_far, n_far, L, material, r_max, margin):
    """P11: a bonded lens on this Port that images its mode straight onto the other Port's mode (no lens there).
    Paraxially exact (Gaussian): the lens body length t and the vertex power φ solve
    1/q̂_in(t) − φ = 1/q̂_req(t) (q̂ = q/n; q_in: Port mode launched into the lens body, q_req: the other Port's mode
    propagated back to the vertex). The surface is the Cartesian oval that images the geometric object point (from
    φ and the image distance L − t) without spherical aberration, fitted with a conic and r⁴…r¹⁰ terms."""
    from scipy.optimize import brentq, least_squares
    from .nonparaxial import asphere_sag
    n1 = material['index']
    q_in = _port_q(q, n_port, n1)
    a_in = complex(np.mean(q_in))
    a_far = complex(np.mean(q_far))
    def gap(t):
        return (1 / ((a_in + t) / n1)).imag - (1 / ((a_far - (L - t)) / n_far)).imag
    ts = np.linspace(1e-6, 0.95 * L, 400)
    vals = [gap(t) for t in ts]
    roots = [brentq(gap, ts[i], ts[i + 1]) for i in range(len(ts) - 1) if vals[i] * vals[i + 1] < 0]
    if not roots:
        raise DomainError('no lens length images this Port onto the other (the beams never have the same size)')
    t = min(roots)
    phi = ((1 / ((a_in + t) / n1)) - (1 / ((a_far - (L - t)) / n_far))).real
    if phi <= 0:
        raise DomainError('the imaging surface would be diverging')
    c = phi / (n_far - n1)
    q_at, _ = trace(q_in, n1, [], t)
    w = max(radius(v, wavelength, n1) for v in q_at)
    R = min(margin * TAIL * w, r_max)
    if R < MIN_MARGIN * TAIL * w * 0.999:
        raise DomainError(f'the beam at the surface (w {w * 1e6:.1f} µm) needs a clear radius '
                          f'{MIN_MARGIN * TAIL * w * 1e6:.1f} µm > {r_max * 1e6:.1f} µm')
    # the Cartesian oval between the centres of curvature of the two Gaussian wavefronts at the vertex: it turns the
    # incoming wavefront (radius R₁ in the body) into the required converging one (R₂) and its vertex power
    # n₁/R₁ − n₂/R₂ is the Gaussian φ above
    inv1 = (1 / ((a_in + t) / n1)).real          # n₁ / R₁
    inv2 = (1 / ((a_far - (L - t)) / n_far)).real  # n₂ / R₂ (negative: converging)
    s1 = n1 / inv1 if inv1 > 0 else math.inf
    s2 = -n_far / inv2 if inv2 < 0 else math.inf
    kappa, aspheric = -(n1 / n_far) ** 2, ()   # least-squares start (local fit; this start converges on L2)
    if math.isfinite(s1) and math.isfinite(s2):   # the Cartesian oval through the vertex, fitted
        const = n1 * s1 + n_far * s2
        rr = np.linspace(0, R, 41)[1:]
        sag = []
        for r in rr:
            f = lambda z: n1 * math.hypot(r, s1 + z) + n_far * math.hypot(r, s2 - z) - const
            lo, hi = (-4 * R, 0.0) if c < 0 else (0.0, 4 * R)
            if f(lo) * f(hi) > 0:
                raise DomainError('the imaging surface turns over inside the clear aperture')
            sag.append(brentq(f, lo, hi))
        sag = np.array(sag)
        def resid(x):
            z, _ = asphere_sag(rr * rr, c, x[0], tuple(x[1:] * (1 / R ** np.arange(4, 11, 2))))
            return (z - sag) / wavelength
        fit = least_squares(resid, [kappa, 0, 0, 0, 0])
        kappa = float(fit.x[0])
        aspheric = tuple(float(v) for v in fit.x[1:] * (1 / R ** np.arange(4, 11, 2)))
    # refine on the near-field η (the paraxial optimum is exact but the beam is far from paraxial at an SSC- or
    # laser-size waist)
    surf, eta_refined = refine_surface(wave.Surface(t, c, kappa, aspheric, n1, n_far, R, 'absent', 'bonded imaging lens'),
                                       q_in, n1, L, q_far, wavelength, 600)
    t, c, kappa, aspheric = surf.z, surf.curvature, surf.conic, surf.aspheric
    phi = c * (n_far - n1)
    rim = _sag_rim(c, kappa, aspheric, R)
    surf = wave.Surface(t, c, kappa, aspheric, n1, n_far, R, 'absent', 'bonded imaging lens')
    return SideDesign('bonded', [surf], [(t, n1, n_far, c)], n1, (0.0, max(t, t + rim)), R, None, material=material,
                      focal_length=1 / phi, label='bonded imaging lens',
                      notes={'beam_radius_at_surface_um': w * 1e6, 'rim_sag_um': rim * 1e6, 'max_sag_um': abs(rim) * 1e6,
                             'body_length_um': max(t, t + rim) * 1e6, 'port_distance_um': t * 1e6, 'conic': kappa,
                             'imaging': True, 'refined_field_eta': eta_refined})


def _singlet_side(q, n_port, wavelength, w_out, material, r_max, margin, z_limit, t_max, two_sided=True):
    """Free-standing plano-convex singlet collimating the Port mode to about w_out: both faces aspheric (aplanatic
    fit, P4), or one-sided (a lens on a plate, P7b: flat face towards the Port, the curved face fitted to the exact
    point-to-collimated profile)."""
    w0 = _w0(q, wavelength, n_port)
    lam_m = wavelength / n_port
    f = math.pi * w0 * w_out / lam_m                  # physical EFL in the Port medium
    n_rel = material['index'] / n_port
    t = min(lens_module.THICKNESS_FRACTION * f, t_max)
    port = Port((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), Gaussian(*q, wavelength, n_port))
    angle = max(p['divergence_rad'] for p in port.mode.parameters())
    for _ in range(5):   # thicken until the edge keeps MIN_EDGE between the two faces
        d = f - t / n_rel
        if d < MIN_PORT_GAP:
            d = MIN_PORT_GAP
            t = n_rel * (f - d)
        if t < MIN_THICKNESS or t > t_max:
            raise DomainError(f'singlet thickness {t * 1e6:.0f} µm outside {MIN_THICKNESS * 1e6:.0f}–{t_max * 1e6:.0f} µm')
        lens = lens_module.Lens('source', (d, 0.0, 0.0), (1.0, 0.0, 0.0), t, n_rel, 1.0 / (f * (1 - n_rel)),
                                focal_length=f, port_distance=d)
        lens_module.set_bending(lens, 0.0)
        q_end = lens_module.equivalent_q(port, lens)
        w_lens = max(radius(v, wavelength, n_port) for v in q_end)
        R = min(margin * TAIL * w_lens, r_max)
        if R < MIN_MARGIN * TAIL * w_lens * 0.999:
            raise DomainError(f'singlet needs clear radius {MIN_MARGIN * TAIL * w_lens * 1e6:.1f} µm > {r_max * 1e6:.1f} µm')
        lens.radius = R
        if two_sided:
            fit = lens_module.fit_aplanatic(lens, angle)
        else:
            fit = {'collimator_residual_m': lens_module.fit_collimator(lens)}
        edge = (lens.thickness + _sag_rim(lens.curvature, lens.conic, lens.aspheric, lens.radius)
                - _sag_rim(lens.flat_curvature, 0.0, lens.flat_aspheric, lens.radius))
        if edge >= MIN_EDGE:
            break
        if d <= MIN_PORT_GAP or edge < -lens.thickness:
            raise DomainError(f'singlet edge thickness {edge * 1e6:.1f} µm < {MIN_EDGE * 1e6:.0f} µm'
                              + (' (the profile turns over inside the clear radius)' if edge < -lens.thickness else ''))
        t = lens.thickness + (MIN_EDGE - edge) + 1e-6
    else:
        raise DomainError(f'singlet edge thickness {edge * 1e6:.1f} µm < {MIN_EDGE * 1e6:.0f} µm')
    end = lens.port_distance + lens.thickness
    rim = max(abs(_sag_rim(lens.curvature, lens.conic, lens.aspheric, lens.radius)), 0.0)
    if end + rim + CLEARANCE > z_limit:
        raise DomainError(f'singlet ends at {(end + rim) * 1e6:.0f} µm, beyond the space to {z_limit * 1e6:.0f} µm')
    surfaces = []
    for el in lens.surfaces():
        _, vertex, axis, c, kappa, asph, n1, n2, rad = el[:9]
        surfaces.append(wave.Surface(float(vertex[0]), c, kappa, asph, n1 * n_port, n2 * n_port, rad, 'absent',
                                     'singlet'))
    flat_z, curved_z = lens.vertex[0], lens.curved_vertex[0]
    paraxial = [(flat_z, n_port, material['index'], lens.flat_curvature),
                (curved_z, material['index'], n_port, lens.curvature)]
    lo = min(s.sag_range()[0] for s in surfaces)
    hi = max(s.sag_range()[1] for s in surfaces)
    sag = max(abs(x.sag_range()[1] - x.sag_range()[0]) for x in surfaces)
    return SideDesign('singlet2' if two_sided else 'singlet1', surfaces, paraxial, n_port, (lo, hi), lens.radius, None,
                      material=material, focal_length=f, lens=lens,
                      notes={'port_distance_um': lens.port_distance * 1e6, 'thickness_um': lens.thickness * 1e6,
                             'aplanatic_fit': fit, 'beam_radius_at_lens_um': w_lens * 1e6, 'max_sag_um': sag * 1e6,
                             'body_length_um': (hi - lo) * 1e6})


def _sag_rim(c, kappa, aspheric, r):
    from .nonparaxial import asphere_sag
    z, _ = asphere_sag(np.array([r * r]), c, kappa, aspheric)
    return float(z[0])


def _grin_side(q, n_port, wavelength, fraction, z_limit, t_max):
    """GRIN fibre segment spliced to a fibre Port (P7b): length = fraction × pitch (0.25 = collimating), flat end
    into the Port medium. The mode enters the GRIN centre index unchanged (fusion splice)."""
    from .fabrication import grin_parameters
    gp = grin_parameters(wavelength)
    n0, g, a = gp['n0'], gp['g'], gp['core_radius']
    length = fraction * 2 * math.pi / g
    if length > min(t_max, z_limit - CLEARANCE):
        raise DomainError(f'GRIN {length * 1e6:.0f} µm longer than the space or the body limit')
    q_in = _port_q(q, n_port, n0)
    par = [(0.0, 'grin', n0, g, length), (length, n0, n_port, 0.0)]
    q_out, _ = trace(q_in, n0, par, length + 1e-9)
    w = max(radius(v, wavelength, n_port) for v in q_out)
    surfaces = [wave.Grin(0.0, length, n0, g, a, gp['n_clad']), wave.Plane(length, n0, n_port, 'GRIN end')]
    material = {'label': 'GRIN fibre (A1b 62.5/125, NA 0.275)', 'index': n0, 'profile': 'fiber_grin'}
    return SideDesign('grin', surfaces, par, n0, (0.0, length), a, None, material=material,
                      focal_length=1 / (n0 * g), notes={'port_distance_um': 0.0, 'body_length_um': length * 1e6,
                                                         'grin_length_um': length * 1e6, 'pitch_fraction': fraction,
                                                         'beam_radius_at_end_um': w * 1e6, 'gradient_per_m': g,
                                                         'core_radius_um': a * 1e6, 'max_sag_um': 0.0})


SINGLET_FORMS = {'singlet': ('singlet1', 'singlet2')}   # a document's 'singlet' allows both


def side_plan(q, n_port, wavelength, planes, limit, r_max, margin, t_max, port_for_material, forms,
              profile=None, fiber_port=False, material_override=None):
    """The independent lens-design tasks for one Port (P12: they run one per worker): (ctx, tasks, early) where
    `early` is a finished (options, reasons) result when nothing needs designing. Order of tasks = order of output."""
    from . import fabrication
    tasks = []
    if 'none' in forms and profile is None:   # P11: no lens on this Port (a single lens on the other side)
        tasks.append(('none',))
    if profile is None:
        material = material_override or lens_module.choose_material(port_for_material)
        allowed = {'surface', 'bonded', 'singlet2'} & {x for f in forms for x in SINGLET_FORMS.get(f, (f,))}
        layer = None
    else:
        spec = fabrication.PROFILES[profile]
        try:
            material = fabrication.material(profile, wavelength)
        except DomainError as exc:
            return None, [], ([], [f'{spec["label"]}: {exc}'])
        wanted = {x for f in forms for x in SINGLET_FORMS.get(f, (f,))} | {'grin'}
        allowed = set(spec['forms']) & wanted
        if spec.get('ports') == 'fiber' and not fiber_port:
            return None, [], ([], [f'{spec["label"]}: fibre Ports only'])
        layer = material['index']
    label = f'{fabrication.PROFILES[profile]["label"]}: ' if profile else ''
    w0 = _w0(q, wavelength, n_port)
    w_cap = r_max / (margin * TAIL) if math.isfinite(r_max) else None
    w_relay = math.sqrt(wavelength * max(limit, 1e-6) / math.pi)  # waist whose reduced z_R ≈ the half distance
    w_top = min(w_cap, 1.4 * w_relay) if w_cap else 1.4 * w_relay
    widths = sorted({max(w_top * k, 1.5 * w0) for k in BEAM_FACTORS}, reverse=True)
    first = planes[0] if planes else None
    space = (first[0] if first else limit) - CLEARANCE
    if 'surface' in allowed and first is not None:
        tasks.append(('surface',))
    if 'grin' in allowed:
        tasks += [('grin', fraction) for fraction in (0.25, 0.2, 0.3)]
    contrast = abs(material['index'] - n_port) >= MIN_CONTRAST
    lensy = allowed & {'singlet1', 'singlet2', 'bonded'}
    if not contrast and lensy:
        tasks.append(('reason', f"{label}{material['label']} lens in a medium of index {n_port:.3f}: no index contrast"))
    for w in widths:
        if not contrast or not lensy:
            break
        tasks += [('singlet', w, form) for form in ('singlet2', 'singlet1') if form in allowed]
        if 'bonded' in allowed:
            tasks.append(('bonded', w))
    ctx = {'q': q, 'n_port': n_port, 'wavelength': wavelength, 'material': material, 'r_max': r_max,
           'margin': margin, 'space': space, 't_max': t_max, 'layer': layer, 'profile': profile, 'label': label,
           'first': first}
    return ctx, tasks, None


def side_task(ctx, task):
    """One lens-design task of side_plan: ('side', SideDesign) or ('reason', text)."""
    q, n_port, wavelength, material = ctx['q'], ctx['n_port'], ctx['wavelength'], ctx['material']
    r_max, margin, space, t_max, label, profile = (ctx['r_max'], ctx['margin'], ctx['space'], ctx['t_max'],
                                                   ctx['label'], ctx['profile'])
    kind = task[0]
    if kind == 'none':
        return 'side', SideDesign('none', [], [], n_port, (0.0, 0.0), 0.0, label='no lens')
    if kind == 'reason':
        return 'reason', task[1]
    if kind == 'surface':
        z_face, n1, n2, name = ctx['first']
        try:
            return 'side', _surface_side('surface', q, n_port, wavelength, z_face, n1, n2, r_max, margin,
                                         material=material if profile else None, n_layer=ctx['layer'])
        except DomainError as exc:
            return 'reason', f'{label}surface lens on {name}: {exc}'
    if kind == 'grin':
        try:
            return 'side', _grin_side(q, n_port, wavelength, task[1], space, t_max)
        except DomainError as exc:
            return 'reason', f'{label}GRIN {task[1]} pitch: {exc}'
    if kind == 'singlet':
        _, w, form = task
        try:
            return 'side', _singlet_side(q, n_port, wavelength, w, material, r_max, margin, space, t_max,
                                         two_sided=form == 'singlet2')
        except (DomainError, ValueError) as exc:
            return 'reason', f'{label}{form} w′ {w * 1e6:.1f} µm: {exc}'
    w = task[1]
    try:
        side = _surface_side('bonded', q, n_port, wavelength, None, material['index'], n_port, r_max, margin,
                             w_out=w, material=material)
        if side.extent[1] + CLEARANCE > space:
            raise DomainError(f'bonded lens {side.extent[1] * 1e6:.0f} µm long, space {space * 1e6:.0f} µm')
        if side.extent[1] > t_max:
            raise DomainError(f'bonded lens {side.extent[1] * 1e6:.0f} µm > max thickness {t_max * 1e6:.0f} µm')
        return 'side', side
    except DomainError as exc:
        return 'reason', f'{label}bonded w′ {w * 1e6:.1f} µm: {exc}'


def side_finish(ctx, results):
    """Options and reasons of one Port from its task results, with the profile's geometry limits."""
    from . import fabrication
    out = [v for k, v in results if k == 'side']
    reasons = [v for k, v in results if k == 'reason']
    profile = ctx['profile']
    if profile:
        kept = []
        for side in out:
            side.profile = profile
            why = fabrication.check_geometry(profile, side)
            if why:
                reasons.append(f"{ctx['label']}{side.form} Ø {2 * side.radius * 1e6:.0f} µm: {why}")
            else:
                kept.append(side)
        out = kept
    return out, reasons


def side_options(q, n_port, wavelength, planes, limit, r_max, margin, t_max, port_for_material, forms,
                 profile=None, fiber_port=False, material_override=None):
    """Lens designs for one Port in its own frame. `planes`: block faces in this frame, nearest first.
    `profile`: P7b manufacturing profile key (its material, forms and limits); None = the P7a default material
    (fused silica, or silicon for steep Ports) with two-sided singlets."""
    ctx, tasks, early = side_plan(q, n_port, wavelength, planes, limit, r_max, margin, t_max, port_for_material,
                                  forms, profile, fiber_port, material_override)
    if early is not None:
        return early
    return side_finish(ctx, [side_task(ctx, t) for t in tasks])


# ----------------------------------------------------------------------------------------------- pair
def _mirror_surface(s, L):
    """A side-frame element seen from the other Port (z' = L − z, media swapped, sag reversed)."""
    if isinstance(s, wave.Plane):
        return wave.Plane(L - s.z, s.n_after, s.n_before, s.label)
    if isinstance(s, wave.Grin):
        return wave.Grin(L - s.z - s.length, s.length, s.n0, s.g, s.core_radius, s.n_clad, s.label)
    return wave.Surface(L - s.z, -s.curvature, s.conic, tuple(-a for a in s.aspheric), s.n_after, s.n_before,
                        s.radius, s.outside, s.label)


def _mirror_paraxial(elements, L):
    out = []
    for e in elements:
        if e[1] == 'grin':
            z, tag, n0, g, length = e
            out.append((L - z - length, tag, n0, g, length))
        else:
            z, n1, n2, c = e
            out.append((L - z, n2, n1, -c))
    return out


def _trim_scale(side):
    if side.form == 'none':
        return 0.0
    if side.form in ('singlet1', 'singlet2', 'singlet'):
        return side.focal_length
    if side.form == 'grin':
        return side.notes['grin_length_um'] * 1e-6
    return 1.0


def assemble(lay, src, tgt, trim=(0.0, 0.0)):
    """Forward paraxial elements and wave stack for one pair (target side mirrored into the forward frame)."""
    L = lay.length
    used = {src.replaces_plane, None if tgt.replaces_plane is None else L - tgt.replaces_plane}
    planes = [(z, n1, n2, 0.0) for z, n1, n2, _ in lay.planes if not any(u is not None and abs(z - u) < 1e-12 for u in used)]
    ps, ss = src.apply(trim[0])
    pt, st = tgt.apply(trim[1])
    par = sorted(ps + planes + _mirror_paraxial(pt, L), key=lambda e: e[0])
    surfaces = ss + [_mirror_surface(x, L) for x in st]
    stack = wave.Stack(L, src.n_port, [*surfaces, *(wave.Plane(z, n1, n2) for z, n1, n2, _ in planes)])
    return par, stack


def paraxial_eta(lay, src, tgt, trim=(0.0, 0.0)):
    par, _ = assemble(lay, src, tgt, trim)
    q_s = _port_q(lay.q_source, lay.n_source, src.n_port)
    q_end, n_end = trace(q_s, src.n_port, par, lay.length)
    q_t = _port_q(lay.q_target, lay.n_target, tgt.n_port)
    if abs(n_end - tgt.n_port) > 1e-9:
        raise DomainError('medium mismatch at the Target')
    return overlap_axes(q_end, q_t, lay.wavelength, n_end)


def _aperture_ok(lay, src, tgt, trim):
    """Clear radius ≥ 2.63 w of the forward beam at every lens surface."""
    par, stack = assemble(lay, src, tgt, trim)
    q_s = _port_q(lay.q_source, lay.n_source, src.n_port)
    zs = sorted(s.z for s in stack.elements if isinstance(s, wave.Surface))
    _, _, rows = trace(q_s, src.n_port, par, lay.length, samples=[z - 1e-12 for z in zs])
    worst = math.inf
    for (z, q, n), s in zip(rows, sorted((e for e in stack.elements if isinstance(e, wave.Surface)), key=lambda e: e.z)):
        w = max(radius(v, lay.wavelength, n) for v in q)
        worst = min(worst, s.radius / (TAIL * w))
    return worst


def fit_pair(lay, src, tgt):
    """Trim each lens (power or position) to maximize the paraxial overlap, keeping the aperture ≥ 2.63 w."""
    from scipy.optimize import minimize
    scale = (0.05 * _trim_scale(src), 0.05 * _trim_scale(tgt))

    def cost(x):
        trim = (x[0] * scale[0], x[1] * scale[1])
        try:
            eta = paraxial_eta(lay, src, tgt, trim)
            margin = _aperture_ok(lay, src, tgt, trim)
        except (DomainError, ZeroDivisionError, ValueError):
            return 10.0
        return -eta + (0 if margin >= MIN_MARGIN else 10 * (MIN_MARGIN - margin))
    run = minimize(cost, [0.0, 0.0], method='Nelder-Mead', options={'xatol': 1e-4, 'fatol': 1e-7, 'maxiter': 300})
    trim = (run.x[0] * scale[0], run.x[1] * scale[1])
    return trim, paraxial_eta(lay, src, tgt, trim)


# ----------------------------------------------------------------------------------------------- checks
def _world(lay, z, radial=None):
    """World point of the unfolded axis position z (+ a transverse offset); beyond a fold mirror, mirrored."""
    p = lay.origin + lay.axis * z
    if radial is not None:
        p = p + radial
    if lay.fold is not None and z > lay.fold['z']:
        n = lay.fold['normal']
        p = p - 2 * float((p - lay.fold['point']) @ n) * n
    return p


def _world_dir(lay, z, v):
    v = np.asarray(v, float)
    if lay.fold is not None and z > lay.fold['z']:
        n = lay.fold['normal']
        v = v - 2 * float(v @ n) * n
    return v


def lens_entries(lay, src, tgt, trim):
    """Scene lens records (world frame, mm) for both sides."""
    out = []
    for side, design, t in (('source', src, trim[0]), ('target', tgt, trim[1])):
        _, surfaces = design.apply(t)
        if side == 'target':
            surfaces = [_mirror_surface(x, lay.length) for x in surfaces]
        if design.form != 'none':
            out.append(_entry(lay, side, design, surfaces))
    return out


def _profile(s, r):
    from .nonparaxial import asphere_sag
    z, _ = asphere_sag(r * r, s.curvature, s.conic, s.aspheric)
    return s.z + z


def _entry(lay, side, design, surfaces):
    """Lens body outline for drawing and constraint checks (two meridional loops and rim circles, as lens.outline)."""
    grin = next((x for x in surfaces if isinstance(x, wave.Grin)), None)
    surfaces = sorted((x for x in surfaces if isinstance(x, wave.Surface)), key=lambda s: s.z)
    R = design.radius
    if grin is not None:   # the GRIN segment is a fibre-diameter cylinder
        R = 62.5e-6
    r = np.linspace(-R, R, 49)
    if grin is not None:
        front, back = np.full_like(r, grin.z), np.full_like(r, grin.z + grin.length)
    elif design.form in ('singlet', 'singlet1', 'singlet2'):
        front, back = _profile(surfaces[0], r), _profile(surfaces[1], r)
    elif design.form == 'surface':
        rim = _profile(surfaces[0], np.array([R]))[0]
        curved = _profile(surfaces[0], r)
        front, back = (curved, np.full_like(r, rim)) if side == 'source' else (np.full_like(r, rim), curved)
    else:  # bonded: from the facet to the surface
        facet = 0.0 if side == 'source' else lay.length
        curved = _profile(surfaces[0], r)
        front, back = (np.full_like(r, facet), curved) if side == 'source' else (curved, np.full_like(r, facet))
    lines = []
    for radial in (lay.t_axis, lay.s_axis):
        a = [(_world(lay, z, rr * radial)) for z, rr in zip(front, r)]
        b = [(_world(lay, z, rr * radial)) for z, rr in zip(back, r)]
        lines.append((np.vstack([a, b[::-1], a[:1]]) * 1e3).tolist())
    phi = np.linspace(0, 2 * math.pi, 49)
    ring = np.outer(np.cos(phi), lay.t_axis) + np.outer(np.sin(phi), lay.s_axis)
    for z in (front[-1], back[-1]):
        lines.append((np.array([_world(lay, z, R * v) for v in ring]) * 1e3).tolist())
    z_front, z_back = float(front[len(front) // 2]), float(back[len(back) // 2])
    axis_out = _world_dir(lay, z_front, lay.axis if side == 'source' else -lay.axis)
    flat_z, curved_z = (z_front, z_back) if side == 'source' else (z_back, z_front)
    if design.form == 'surface':
        flat_z, curved_z = float(_profile(surfaces[0], np.array([R]))[0]), surfaces[0].z
    kind_label = {'singlet': 'aspheric', 'singlet2': 'aspheric', 'singlet1': 'aspheric_one_sided', 'surface': 'surface',
                  'bonded': 'bonded', 'grin': 'grin'}[design.form]
    entry = {'id': 'L1' if side == 'source' else 'L2', 'side': side, 'kind': kind_label,
             'flat_vertex_mm': list(_world(lay, flat_z) * 1e3), 'curved_vertex_mm': list(_world(lay, curved_z) * 1e3),
             'axis': list(axis_out), 'focal_length_um': design.focal_length * 1e6,
             'thickness_um': abs(curved_z - flat_z) * 1e6, 'clear_radius_um': R * 1e6,
             'port_distance_um': design.notes.get('port_distance_um'),
             'relative_index': (design.material.get('index') or 0) / design.n_port if design.material else None,
             'material': design.material.get('label') if design.material else lay.block_label,
             'material_source': design.material.get('source') if design.material else None,
             'uncoated_transmission': design.material.get('uncoated_normal_transmission_two_faces') if design.material else None,
             'form': design.form, 'outline_mm': lines, '_z': (min(z_front, z_back, flat_z, curved_z),
                                                              max(z_front, z_back, flat_z, curved_z))}
    return entry


def channel_offsets(spec, lay):
    """Source-side channel offsets (m) of a 1D or P8 rows × columns array around the designed centre channel."""
    if not spec:
        return [np.zeros(3)]
    from .array import grid
    return [c['source'] for c in grid(spec, lay.axis, lay.s_axis)['channels']]


def array_pitches(spec):
    """(column pitch, row pitch | None, smallest pitch) in metres."""
    p = spec['pitch_um'] * 1e-6
    rows = int(spec.get('rows') or 1)
    rp = (spec.get('row_pitch_um') or spec['pitch_um']) * 1e-6 if rows > 1 else None
    return p, rp, min(p, rp) if rp else p


def neighbour_power(w, radius, distance):
    """Fraction of a round Gaussian beam (1/e² radius w, centred) that falls on a disk of `radius` centred `distance`
    away: an upper bound on what a neighbouring lens collects (and so can couple into its Target)."""
    from scipy.special import i0e
    lo, hi = max(0.0, distance - 8 * w), min(radius, distance + 8 * w)   # outside: < 1e-55 of the power
    if hi <= lo:
        return 0.0
    rho = np.linspace(lo, hi, 4001)
    # 4ρ/w² · exp(−2(ρ² + d²)/w²) · I0(4ρd/w²), written with the scaled Bessel function to avoid overflow
    x = 4 * rho * distance / w ** 2
    f = 4 * rho / w ** 2 * np.exp(-2 * (rho - distance) ** 2 / w ** 2) * i0e(x)
    return float(np.trapezoid(f, rho))


def target_side_crosstalk(lay, a, b, trim, distance):
    """Field of one channel at the Target-side lens of its neighbour (wave.neighbour_power)."""
    _, stack = assemble(lay, a, b, trim)
    _, st = b.apply(trim[1])
    mirrored = [_mirror_surface(x, lay.length) for x in st]
    if not mirrored:   # no lens on the Target side: nothing to collect the neighbour's light but the Port itself
        raise DomainError('no Target-side lens')
    z_plane = min((x.sag_range()[0] if isinstance(x, wave.Surface) else x.z) for x in mirrored) - wave.SLAB_MARGIN
    q_s = _port_q(lay.q_source, lay.n_source, a.n_port)
    return wave.neighbour_power(stack, lay.wavelength, q_s, z_plane, distance, b.radius)


def beam_radius_at_lens(side):
    for key in ('beam_radius_at_surface_um', 'beam_radius_at_lens_um', 'beam_radius_at_end_um'):
        if side.notes.get(key):
            return side.notes[key] * 1e-6
    return side.radius / (DEFAULT_MARGIN * TAIL)


def substrate_check(substrate, points):
    """Lens bodies inside the substrate slab (and the cavity, if given). Returns (reason | None, margins)."""
    if not substrate:
        return None, None
    normal = np.array(unit(substrate.get('normal') or [0.0, 0.0, 1.0]))
    top = substrate['top_mm'] * 1e-3
    bottom = top - substrate['thickness_mm'] * 1e-3
    h = points @ normal
    margins = {'above_um': float((top - h.max()) * 1e6), 'below_um': float((h.min() - bottom) * 1e6)}
    if h.max() > top + 1e-9:
        return f'lens body {margins["above_um"] * -1:.1f} µm above the substrate top', margins
    if h.min() < bottom - 1e-9:
        return f'lens body {margins["below_um"] * -1:.1f} µm below the substrate bottom', margins
    cavity = substrate.get('cavity_mm')
    if cavity:
        lo, hi = np.array(cavity['min']) * 1e-3, np.array(cavity['max']) * 1e-3
        out = np.maximum(0, np.maximum(lo - points, points - hi)).max()
        margins['cavity_um'] = float(-out * 1e6) + 0.0
        if out > 1e-6:
            return f'lens body {out * 1e6:.1f} µm outside the cavity', margins
    return None, margins


def constraint_check(lay, entries, constraints, document, offsets):
    """Port bodies (the other Port's only for a bonded lens), envelope, keep-outs and substrate, for every channel."""
    from .search import body_violation
    points_all = []
    reason = None
    if lay.fold is not None:   # P10: the lenses stay clear of the fold mirror (its depth along the unfolded axis)
        half = fold_half_depth(lay, entries, max(e['clear_radius_um'] for e in entries) * 1e-6 if entries else 0.0)
        for entry in entries:
            lo, hi = entry['_z']
            if hi > lay.fold['z'] - half and lo < lay.fold['z'] + half:
                reason = f"lens {entry['id']} reaches the fold mirror (mirror ±{half * 1e6:.0f} µm along the axis)"
    for entry in entries:
        base = lens_module.body_points(entry)
        for off in offsets:
            pts = base + _world_dir(lay, entry['_z'][0], off)   # beyond a fold mirror the channel offset is mirrored
            points_all.append(pts)
            if constraints is not None and constraints.bodies is not None and reason is None:
                bodies = constraints.bodies
                if entry.get('form') in ('bonded', 'grin'):
                    own = 'Source' if entry['side'] == 'source' else 'Target'
                    bodies = tuple(b for b in bodies if b.name != own)
                found = body_violation(bodies, pts, f"lens {entry['id']}", 0.0)
                if found:
                    reason = found
            if constraints is not None and reason is None:
                if constraints.envelope:
                    lo, hi = (np.array(x) for x in constraints.envelope)
                    if (pts < lo - 1e-12).any() or (pts > hi + 1e-12).any():
                        reason = f"lens {entry['id']} outside the package envelope"
                for lo, hi in constraints.keepouts:
                    gap = np.linalg.norm(np.maximum(0, np.maximum(np.array(lo) - pts, pts - np.array(hi))), axis=1)
                    if (gap <= constraints.clearance).any() and reason is None:
                        reason = f"lens {entry['id']} inside a keep-out"
    sub = (document.get('constraints') or {}).get('substrate')
    sub_reason, margins = substrate_check(sub, np.vstack(points_all)) if points_all else (None, None)
    return reason or sub_reason, margins


def fold_half_depth(lay, entries, beam_radius=None):
    """Half of the fold mirror's extent along the unfolded axis: its in-plane semi-axis (beam × aperture margin /
    cos θ) × sin θ; at least 10 µm."""
    th = math.radians(lay.fold['incidence_deg'])
    r = beam_radius if beam_radius is not None else lay.fold.get('semi_axis_s', 0.0)
    return max(10e-6, r / max(math.cos(th), 1e-6) * math.sin(th))


def fold_mirror_record(lay, q, n):
    """Scene record of the plane fold mirror (P10), sized from the beam at the mirror × the aperture margin."""
    th = math.radians(lay.fold['incidence_deg'])
    w = max(radius(q[0], lay.wavelength, n), radius(q[1], lay.wavelength, n))
    a_s = DEFAULT_MARGIN * TAIL * w
    a_t = a_s / max(math.cos(th), 1e-6)
    lay.fold['semi_axis_s'] = a_s
    d1 = lay.axis
    d2 = _world_dir(lay, lay.fold['z'] + 1e-9, lay.axis)
    s_m = np.cross(d1, d2)
    s_m = s_m / np.linalg.norm(s_m) if np.linalg.norm(s_m) > 1e-9 else lay.s_axis
    t_m = np.cross(lay.fold['normal'], s_m)
    grid = [[((lay.fold['point'] + u * a_t * t_m + v * a_s * s_m) * 1e3).tolist() for v in np.linspace(-1, 1, 9)]
            for u in np.linspace(-1, 1, 9)]
    record = {'id': 'F1', 'kind': 'fold', 'vertex_mm': (lay.fold['point'] * 1e3).tolist(),
              'normal': (-lay.fold['normal']).tolist(), 't_axis': t_m.tolist(), 's_axis': s_m.tolist(),
              'curvature_ts_per_m': [0.0, 0.0], 'radius_of_curvature_ts_mm': [None, None],
              'half_aperture_ts_mm': [a_t * 1e3, a_s * 1e3], 'incidence_deg': lay.fold['incidence_deg'],
              'beam_footprint_radius_ts_um': [w / max(math.cos(th), 1e-6) * 1e6, w * 1e6], 'surface_grid_mm': grid}
    if n > lay.ambient + 1e-9:   # a facet in a denser medium with the ambient behind it
        record['tir_possible'] = bool(math.sin(th) > lay.ambient / n)
    return record


# ----------------------------------------------------------------------------------------------- scene
def build_scene(lay, src, tgt, trim, entries):
    par, stack = assemble(lay, src, tgt, trim)
    L = lay.length
    q_s = _port_q(lay.q_source, lay.n_source, src.n_port)
    zs = sorted({0.0, L, *(e[0] for e in par)})
    samples = sorted({*np.linspace(0, L, 161).tolist(), *(z + 1e-9 for z in zs if z + 1e-9 < L)})
    _, _, rows = trace(q_s, src.n_port, par, L, samples=samples)
    lens_ranges = []
    for e in entries:
        lens_ranges.append(e['_z'])
    fold_z = [lay.fold['z']] if lay.fold is not None else []
    cuts = sorted({0.0, L, *(z for r in lens_ranges for z in r), *(z for z, *_ in lay.planes), *fold_z})
    cuts = [z for z in cuts if 0 <= z <= L]

    def medium(z):
        if any(lo - 1e-12 <= z <= hi + 1e-12 for lo, hi in lens_ranges):
            return 'lens'
        n = lay.n_source
        for zp, n1, n2, _ in lay.planes:
            if zp < z:
                n = n2
        return 'block' if lay.block_index is not None and abs(n - lay.block_index) < 1e-12 else None
    def index_at(z):
        n = src.n_port
        for e in sorted(par, key=lambda x: x[0]):
            if e[0] > z:
                break
            n = e[2]   # surface: n after; GRIN: n0
        return float(n)
    kept = [cuts[0]]   # P11: a lens face on a block face gives a repeated cut; points, segments and beam rows agree
    for z in cuts[1:]:
        if z - kept[-1] >= 1e-12:
            kept.append(z)
    cuts = kept
    segments = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        mid = 0.5 * (a + b)
        end = _world(lay, b) if not (lay.fold is not None and abs(b - lay.fold['z']) < 1e-15) else lay.fold['point']
        seg = {'start_mm': list(_world(lay, a) * 1e3), 'end_mm': list(end * 1e3), 'length_mm': (b - a) * 1e3,
               'direction': list(_world_dir(lay, mid, lay.axis)), 't_axis': list(_world_dir(lay, mid, lay.t_axis)),
               's_axis': list(_world_dir(lay, mid, lay.s_axis))}
        m = medium(mid)
        if m:
            seg['medium'] = m
        seg['index'] = index_at(mid)   # P9: absolute index for the Fresnel budget
        segments.append(seg)
    beam = []
    for z, q, n in rows:
        k = next((i for i, (a, b) in enumerate(zip(cuts[:-1], cuts[1:])) if a - 1e-12 <= z <= b + 1e-12), len(segments) - 1)
        beam.append({'segment': min(k, len(segments) - 1), 'distance_mm': z * 1e3, 'point_mm': list(_world(lay, z) * 1e3),
                     'radius_t_um': radius(q[0], lay.wavelength, n) * 1e6,
                     'radius_s_um': radius(q[1], lay.wavelength, n) * 1e6,
                     'curvature_ts_per_m': [(1 / q[0]).real, (1 / q[1]).real]})
    points = [list(_world(lay, z) * 1e3) for z in cuts]
    mirrors = []
    if lay.fold is not None:
        zf = lay.fold['z']
        qf, nf = trace(q_s, src.n_port, par, zf)
        mirrors.append(fold_mirror_record(lay, qf, nf))
    return {'mirrors': mirrors, 'lenses': entries,
            'path': {'points_mm': points, 'segments': segments, 'total_length_mm': L * 1e3},
            'beam': {'definition': '1/e² intensity radius, paraxial (reduced ABCD through the media), per principal axis',
                     'samples': beam}}


# ----------------------------------------------------------------------------------------------- study
def limits(document, lay):
    """Largest clear radius, aperture margin, maximum thickness and forms from the document (P7a inputs)."""
    spec = document.get('lens_design') or {}
    array = document.get('array')
    r_max = math.inf
    why = None
    if spec.get('max_diameter_um'):
        r_max = spec['max_diameter_um'] * 0.5e-6
        why = 'max_diameter_um'
    if array and array.get('pitch_um'):
        fill = spec.get('fill', FILL)
        _, _, smallest = array_pitches(array)
        pitch_r = fill * smallest * 0.5
        if pitch_r < r_max:
            r_max, why = pitch_r, f'array pitch {smallest * 1e6:g} µm × fill {fill:g}'
    margin = spec.get('aperture_margin', DEFAULT_MARGIN)
    t_max = (spec.get('max_thickness_um') or DEFAULT_MAX_THICKNESS * 1e6) * 1e-6
    forms = tuple(spec.get('forms') or ('singlet', 'surface', 'bonded'))
    return r_max, why, margin, t_max, forms


def pitch_physics(lay, r_max):
    """How far the widest beam a pitch-limited lens can launch stays collimated, against the lens-to-lens distance
    (reduced): the reason a fine pitch fails is diffraction, not the search."""
    if not math.isfinite(r_max):
        return None
    w = r_max / (MIN_MARGIN * TAIL)
    zr_red = math.pi * w * w / lay.wavelength        # reduced Rayleigh range (×n in a medium of index n)
    edges = [0.0, *(z for z, *_ in lay.planes), lay.length]
    reduced = 0.0
    n = lay.n_source
    for (a, b), plane in zip(zip(edges[:-1], edges[1:]), [*lay.planes, None]):
        reduced += (b - a) / n
        if plane:
            n = plane[2]
    reach = 2 * zr_red                                 # a waist in the middle: the beam grows by √2 at both ends
    text = (f'lens Ø ≤ {2 * r_max * 1e6:.0f} µm keeps w ≤ {w * 1e6:.1f} µm, so a beam stays collimated over '
            f'{reach * 1e3:.2f} mm (reduced, = physical/n) against {reduced * 1e3:.2f} mm between the Ports')
    return {'max_beam_radius_um': w * 1e6, 'collimated_reach_reduced_mm': reach * 1e3,
            'port_distance_reduced_mm': reduced * 1e3, 'short': reach < 0.8 * reduced, 'text': text}


def _reversed(lay):
    """The layout seen from the Target (z' = L − z, media swapped, mode time-reversed)."""
    planes = sorted(((lay.length - z, n2, n1, label) for z, n1, n2, label in lay.planes))
    return planes, tuple(-v.conjugate() for v in lay.q_target)


def applies(document):
    """The Family runs when the Ports are coaxial and something asks for it: a block on the axis, an array pitch,
    lens limits or a substrate."""
    lay, reason = layout(document)
    if lay is None:
        return None, reason
    asked = bool(lay.planes) or bool(document.get('array')) or bool(document.get('lens_design')) or \
        bool((document.get('constraints') or {}).get('substrate'))
    return (lay if asked else None), (None if asked else 'coaxial Ports without block, array or lens limits')


def profiles_of(document):
    """P7b: manufacturing profiles to compare (`lens_design.fabrication`: list of keys or 'all'); [None] = P7a default."""
    from .fabrication import PROFILES
    wanted = (document.get('lens_design') or {}).get('fabrication')
    if not wanted:
        return [None]
    return list(PROFILES) if wanted == 'all' else [k for k in wanted if k in PROFILES]


def _is_fiber(document, name):
    from .design_document import is_fiber_port
    return is_fiber_port(document['ports'][name])


def _rank_job(lay, a, b, trim, iterations):
    """One lens pair on the field check: (quick η, trim, stack, q_s, q_t, widest) or the DomainError text."""
    q_s = _port_q(lay.q_source, lay.n_source, a.n_port)
    q_t = _port_q(lay.q_target, lay.n_target, b.n_port)
    try:
        trim, _ = refine_pair(lay, a, b, trim, q_s, q_t, _widest(lay, a, b, trim), iterations=iterations)
        widest = _widest(lay, a, b, trim)
        _, stack = assemble(lay, a, b, trim)
        quick = wave.coupling(stack, lay.wavelength, q_s, q_t, widest)['eta']
    except DomainError as exc:
        return str(exc)
    return quick, trim, stack, q_s, q_t, widest


def study(document, constraints):
    """All lens-form pairs for a coaxial layout (per manufacturing profile, P7b); the Family dict for api.extra_families."""
    lay, reason = applies(document)
    if lay is None:
        return None
    r_max, r_why, margin, t_max, forms = limits(document, lay)
    profiles = profiles_of(document)
    L = lay.length
    rev_planes, q_rev = _reversed(lay)
    half = L / 2
    src_opts, tgt_opts = [], []
    reasons = {'source': {}, 'target': {}}
    spec = document.get('lens_design') or {}
    override = ({'key': 'custom', 'label': spec.get('material_label') or 'Custom', 'index': spec['material_index'],
                 'source': spec.get('material_source', ''), 'provenance': 'literature' if spec.get('material_source') else 'assumed'}
                if spec.get('material_index') else None)
    jobs = []
    for prof in profiles:   # P11: the options of every profile and side are independent (worker processes)
        jobs.append(((lay.q_source, lay.n_source, lay.wavelength, [p for p in lay.planes if p[0] < L], half,
                      r_max, margin, t_max, lay.source, forms),
                     {'profile': prof, 'fiber_port': _is_fiber(document, 'source'), 'material_override': override}))
        jobs.append(((q_rev, lay.n_target, lay.wavelength, [p for p in rev_planes if p[0] < L], half,
                      r_max, margin, t_max, lay.target, forms),
                     {'profile': prof, 'fiber_port': _is_fiber(document, 'target'), 'material_override': override}))
    # P12: every lens-design task of every profile and side in one pool (the profile-level jobs were uneven: one
    # profile's singlets took ≈ 57 s while others took seconds); results are put back in task order per side
    plans = [side_plan(*args, **kwargs) for args, kwargs in jobs]
    flat = [(ctx, t) for ctx, tasks, early in plans if early is None for t in tasks]
    done = iter(parallel.pmap(side_task, flat))
    results = [early if early is not None else side_finish(ctx, [next(done) for _ in tasks])
               for ctx, tasks, early in plans]
    for i, prof in enumerate(profiles):
        (o, r), (o2, r2) = results[2 * i], results[2 * i + 1]
        src_opts += o
        reasons['source'][prof or 'default'] = r
        tgt_opts += o2
        reasons['target'][prof or 'default'] = r2
    # P11: a single lens — 'none' on one Port and a bonded lens on the other that images straight across
    if 'none' in forms and 'bonded' in forms and not lay.planes and lay.fold is None:
        from . import fabrication
        for prof in profiles:
            if prof is not None and 'bonded' not in fabrication.PROFILES[prof]['forms']:
                continue
            for side, q, n_port, q_far, n_far, port in (
                    ('source', lay.q_source, lay.n_source, lay.q_target, lay.n_target, lay.source),
                    ('target', q_rev, lay.n_target, tuple(-v.conjugate() for v in lay.q_source), lay.n_source, lay.target)):
                try:
                    material = (override or lens_module.choose_material(port)) if prof is None else \
                        fabrication.material(prof, lay.wavelength)
                    opt = _focus_side(q, n_port, lay.wavelength, q_far, n_far, L, material, r_max, margin)
                    opt.profile = prof
                    (src_opts if side == 'source' else tgt_opts).append(opt)
                except (DomainError, ValueError) as exc:
                    reasons[side].setdefault(prof or 'default', []).append(f'imaging bonded: {exc}')
    flat = {side: [x for v in d.values() for x in v] for side, d in reasons.items()}
    base = {'key': 'close_lens', 'label': '근접 Lens 직결', 'elements': 2,
            'limits': {'max_clear_radius_um': r_max * 1e6 if math.isfinite(r_max) else None, 'radius_from': r_why,
                       'aperture_margin': margin, 'max_thickness_um': t_max * 1e6, 'forms': list(forms),
                       'fabrication': [p for p in profiles if p]},
            'side_reasons': flat, 'physics': pitch_physics(lay, r_max)}
    if not src_opts or not tgt_opts:
        side = 'Source' if not src_opts else 'Target'
        first = flat['source' if not src_opts else 'target'][:1]
        return {**base, 'status': 'Fail', 'accepted': [], 'candidates': [],
                'fabrication': fabrication_table(profiles, reasons, [], []) if profiles != [None] else None,
                'reason': f'no close lens fits the {side} Port' + (f' ({first[0]})' if first else '')}
    pairs = []
    for a in src_opts:
        for b in tgt_opts:
            if a.form == 'none' and b.form == 'none':
                continue
            if a.extent[1] + CLEARANCE > L - b.extent[1]:
                continue
            try:
                trim, eta = fit_pair(lay, a, b)
            except (DomainError, ValueError, ZeroDivisionError):
                continue
            pairs.append((eta, a, b, trim))
    if not pairs:
        return {**base, 'status': 'Fail', 'accepted': [], 'candidates': [],
                'fabrication': fabrication_table(profiles, reasons, [], []) if profiles != [None] else None,
                'reason': 'the two lenses do not fit between the Ports'}
    pairs.sort(key=lambda p: -p[0])
    ranked, failed = [], {}

    def rank(batch, iterations):
        results = parallel.pmap(_rank_job, [(lay, a, b, trim, iterations) for _, a, b, trim in batch])
        for (eta_p, a, b, trim), out in zip(batch, results):
            if isinstance(out, str):
                exc = out
                base['side_reasons'].setdefault('pairs', []).append(f'{a.form}+{b.form}: {exc}')
                for d, side in ((a, 'source'), (b, 'target')):
                    if d.profile:
                        failed.setdefault((side, d.profile), f'field check fails for its best pair ({exc})')
                continue
            quick, trim, stack, q_s, q_t, widest = out
            ranked.append((quick, paraxial_eta(lay, a, b, trim), a, b, trim, stack, q_s, q_t, widest))
    first = _distinct(pairs)[:WAVE_RANK]
    rank(first, 40 if profiles == [None] else 24)
    if profiles != [None] and ranked:
        # every profile on each side, paired with the best lens found for the other side (a paraxial partner can hide
        # a single-surface lens that only the field check shows to be poor at SSC-class divergence)
        top = max(ranked, key=lambda r: r[0])
        a_best, b_best = top[2], top[3]
        extra = []
        for prof in profiles:
            for side, partner in ((1, b_best), (2, a_best)):
                if any(r[side + 1].profile == prof for r in ranked if r[0] >= top[0] - 0.01):
                    continue
                mine = [p for p in pairs if p[side].profile == prof and p[3 - side] is partner]
                mine = mine or [p for p in pairs if p[side].profile == prof]
                if mine and all(mine[0] is not c for c in first + extra):
                    extra.append(mine[0])
        rank(extra, 16)
    if not ranked:
        return {**base, 'status': 'Fail', 'accepted': [], 'candidates': [],
                'reason': 'the field check could not follow any lens pair'}
    ranked.sort(key=lambda r: -r[0])
    spec = document.get('array')
    offsets = channel_offsets(spec, lay)
    candidates = []
    for i, (quick, eta_p, a, b, trim, stack, q_s, q_t, widest) in enumerate(ranked[:max(WAVE_RANK, len(ranked))]):
        check = wave.check(stack, lay.wavelength, q_s, q_t, widest) if i < WAVE_CHECKED else \
            {'status': 'Ranked', 'normalized_mode_overlap': quick, 'method': 'single wave run (not convergence-checked)'}
        entries = lens_entries(lay, a, b, trim)
        violation, margins = constraint_check(lay, entries, constraints, document, offsets)
        candidates.append(_record(lay, a, b, trim, eta_p, check, entries, violation, margins, spec, i))
    candidates.sort(key=lambda c: (not c['accepted'], -(c['metrics']['nonparaxial_overlap'] or 0)))
    accepted = [c for c in candidates if c['accepted']]
    best = candidates[0]
    why = None if accepted else (best.get('lens_constraint') or
                                 f"best wave-check η {best['metrics']['nonparaxial_overlap'] or 0:.3f} "
                                 f"({best['wave_check']['status']}) < {ACCEPT_ETA}")
    if not accepted and base['physics'] and base['physics']['short']:
        why = f"{why}; pitch limit: {base['physics']['text']}"
    table = fabrication_table(profiles, reasons, candidates, pairs, failed) if profiles != [None] else None
    shown = candidates if profiles == [None] else candidates[:WAVE_RANK]
    return {**base, 'status': 'Computed' if accepted else 'Fail', 'accepted': [c for c in shown if c['accepted']],
            'candidates': shown, 'reason': why, 'fabrication': table}


def _summary(reasons):
    """One reason per form (the profile label prefix dropped), at most three."""
    seen, out = set(), []
    for r in reasons:
        text = r.split(': ', 1)[1] if ': ' in r else r
        form = text.split(' ', 1)[0]
        if form in seen:
            continue
        seen.add(form)
        out.append(text)
    return '; '.join(out[:3])


def fabrication_table(profiles, reasons, candidates, pairs, failed=None):
    """P7b: per profile and side, the best field-check η with that profile there (partner: any profile), or why none."""
    from . import fabrication
    rows = []
    for prof in profiles:
        spec = fabrication.PROFILES[prof]
        row = {'profile': prof, 'label': spec['label'], 'category': fabrication.CATEGORY[prof],
               'material': spec['material'][0], 'forms': list(spec['forms'])}
        for side in ('source', 'target'):
            mine = [c for c in candidates if c['close_lens'][side]['profile'] == prof]
            mine.sort(key=lambda c: (not c['accepted'], -(c['metrics']['nonparaxial_overlap'] or 0)))
            if mine:
                c = mine[0]
                other = 'target' if side == 'source' else 'source'
                row[side] = {'status': 'Computed' if c['accepted'] else 'Fail', 'candidate_id': c['id'],
                             'eta': c['metrics']['nonparaxial_overlap'], 'check': c['wave_check']['status'],
                             'form': c['close_lens'][side]['form'],
                             'diameter_um': 2 * c['close_lens'][side]['clear_radius_um'],
                             'partner': c['close_lens'][other].get('profile_label') or c['close_lens'][other]['form'],
                             'reason': c.get('lens_constraint')}
            else:
                why = reasons[side].get(prof) or []
                index = 1 if side == 'source' else 2
                has_option = any(p[index].profile == prof for p in pairs)
                row[side] = {'status': 'Fail', 'eta': None,
                             'reason': (_summary(why) if why else 'no lens of this profile fits this Port') if not has_option
                             else (failed or {}).get((side, prof), 'its lens pairs were not competitive on the paraxial overlap')}
        rows.append(row)
    return rows


def _distinct(pairs):
    """Best pair of every form combination first, then the next distinct ones (same forms, other sizes)."""
    seen, firsts, rest = set(), [], []
    forms = set()
    for p in pairs:
        key = (p[1].form, round(p[1].radius * 1e7), p[2].form, round(p[2].radius * 1e7))
        if key in seen:
            continue
        seen.add(key)
        combo = (p[1].form, p[2].form)
        (rest if combo in forms else firsts).append(p)
        forms.add(combo)
    return firsts + rest


def _widest(lay, a, b, trim):
    """Field-check window: the widest lens or 1.5 × the 2.63 w beam anywhere on the path (paraxial)."""
    par, _ = assemble(lay, a, b, trim)
    q_s = _port_q(lay.q_source, lay.n_source, a.n_port)
    _, _, rows = trace(q_s, a.n_port, par, lay.length, samples=list(np.linspace(0, lay.length, 81)))
    beam = max(max(radius(v, lay.wavelength, n) for v in q) for _, q, n in rows)
    return max(2 * a.radius, 2 * b.radius, 2 * 1.5 * TAIL * beam)


def refine_pair(lay, a, b, trim, q_s, q_t, widest, iterations=40):
    """Trim both lenses on the field check itself (Nelder–Mead from the paraxial trim). At SSC-class divergence a
    single conic surface leaves a defocus that the paraxial model does not see; the field check does."""
    from scipy.optimize import minimize
    scale = (0.03 * _trim_scale(a), 0.03 * _trim_scale(b))

    def eta(x):
        t = (trim[0] + x[0] * scale[0], trim[1] + x[1] * scale[1])
        try:
            _, stack = assemble(lay, a, b, t)
            return wave.coupling(stack, lay.wavelength, q_s, q_t, widest, refine=0.5)['eta']
        except (DomainError, ValueError, ZeroDivisionError, FloatingPointError):
            return 0.0
    start = eta([0.0, 0.0])
    run = minimize(lambda x: -eta(x), [0.0, 0.0], method='Nelder-Mead',
                   options={'xatol': 1e-3, 'fatol': 1e-5, 'maxiter': iterations, 'initial_simplex': [[0, 0], [0.5, 0], [0, 0.5]]})
    if -run.fun <= start:
        if start <= 0:
            raise DomainError('the field check fails for this pair')
        return trim, start
    return (trim[0] + run.x[0] * scale[0], trim[1] + run.x[1] * scale[1]), -run.fun


FORM_KO = {'singlet': '독립 Lens', 'singlet2': '독립 Lens(양면 비구면)', 'singlet1': '독립 Lens(한 면, 판 위)',
           'surface': '면 형성 Lens', 'bonded': '끝면 접합 Lens', 'grin': 'GRIN Fiber Lens', 'none': 'Lens 없음'}


def _record(lay, a, b, trim, eta_p, check, entries, violation, margins, spec, rank):
    eta = check.get('normalized_mode_overlap')
    scene = build_scene(lay, a, b, trim, entries)
    accepted = check['status'] == 'Computed' and violation is None and (eta or 0) >= ACCEPT_ETA
    radii = [max(s['radius_t_um'], s['radius_s_um']) for s in scene['beam']['samples']]
    widest = max(a.radius, b.radius) * 2e6
    array = None
    if spec:
        pitch, row_pitch, smallest = array_pitches(spec)
        # P8: the beam of one channel that falls on the nearest neighbour lens (bound on the crosstalk into it):
        # Source side from the Port's Gaussian tail; Target side from the field carried through the Source lens and
        # the glass (rim diffraction of the clipped aperture included)
        spill_s = neighbour_power(beam_radius_at_lens(a), a.radius, smallest)
        try:
            spill_t, n_xt, win_xt = target_side_crosstalk(lay, a, b, trim, smallest)
        except DomainError:
            spill_t, n_xt, win_xt = neighbour_power(beam_radius_at_lens(b), b.radius, smallest), None, None
        spill = max(spill_s, spill_t)
        tp, trp = spec.get('target_pitch_um'), spec.get('target_row_pitch_um')
        matches = (tp is None or abs(tp - spec['pitch_um']) < 1e-6) and \
            (trp is None or abs(trp - (spec.get('row_pitch_um') or spec['pitch_um'])) < 1e-6)
        rows = int(spec.get('rows') or 1)
        array = {'channels': spec['channels'] * rows, 'columns': spec['channels'], 'rows': rows,
                 'pitch_um': spec['pitch_um'], 'row_pitch_um': row_pitch * 1e6 if row_pitch else None,
                 'per_channel_optics': True, 'widest_element_um': widest, 'fits': widest <= smallest * 1e6 + 1e-9,
                 'target_pitch_matches': matches, 'worst_eta': eta if matches else None,
                 'neighbour_spill_bound': spill, 'source_side_spill': spill_s, 'target_side_spill': spill_t,
                 'crosstalk_field_samples': n_xt, 'crosstalk_window_um': win_xt * 1e6 if win_xt else None,
                 'crosstalk_bound_db': 10 * math.log10(spill) if spill > 0 else None,
                 'note': 'identical coaxial channels: every channel has the same nominal η; crosstalk bound = power of '
                         'one beam that falls on the nearest neighbour lens (that lens can couple at most this much '
                         'into its Target): Source side from the Gaussian tail, Target side from the radial field '
                         'carried through the Source lens (rim diffraction included)'}
        if not matches:
            accepted = False
            violation = violation or 'Target pitch differs from the Source pitch (coaxial lens array needs equal pitch)'
    from . import fabrication
    names = [fabrication.PROFILES[d.profile]['label'] if d.profile else None for d in (a, b)]
    label = ' + '.join(f"{FORM_KO[d.form]}{f' ({n})' if n else ''}" for d, n in zip((a, b), names))
    return {
        'id': f'CL-{a.form[0].upper()}{b.form[0].upper()}-{rank + 1}', 'family': 'close_lens', 'model': 'coaxial_wave',
        'profiles': [a.profile, b.profile],
        'review': not accepted, 'accepted': accepted, 'review_status': check['status'],
        'roles': ['close_lens'], 'role_labels': [label], 'role': 'close_lens',
        'status': {'input_contract': 'Pass', 'geometry': 'Pass', 'model_domain': 'Approximate',
                   'gaussian_mode_matching': 'Computed' if accepted else 'Approximate',
                   'package_feasibility': 'Fail' if violation else 'Pass', 'physical_losses': 'Uncomputed',
                   'fabrication': 'Uncomputed', 'actual_applicability': 'Uncomputed'},
        'metrics': {'total_path_mm': lay.length * 1e3, 'ambient_path_mm': None, 'normalized_mode_overlap': eta_p,
                    'nonparaxial_overlap': eta, 'corrected_nonparaxial_overlap': None,
                    'mode_mismatch_db': -10 * math.log10(max(eta or eta_p, 1e-300)),
                    'max_projected_beam_radius_um': max(radii), 'max_3w_footprint_curvature': None,
                    'footprint_curvature_limit': 0.15, 'max_abs_curvature_per_m': 0.0, 'worst_pose_mismatch_db': None,
                    'incidence_deg': [], 'radius_of_curvature_ts_mm': [], 'widest_lens_um': widest},
        'scene': scene, 'nonparaxial_check': None, 'wave_check': check,
        'parameters_mm': {'separation': lay.length * 1e3},
        'close_lens': {'forms': [a.form, b.form], 'labels': [FORM_KO[a.form], FORM_KO[b.form]],
                       'trim': list(trim), 'source': _side_record(a), 'target': _side_record(b),
                       'substrate_margins_um': margins},
        'lens_constraint': violation, 'array_check': array, 'freeform': None, 'ray_transfer_check': None,
        'alignment': {'status': 'Uncomputed', 'reason': 'close-lens position errors: see the array Monte Carlo (P8)'},
        '_pair': (lay, a, b, tuple(trim)),
        'fit_history': [{'step': 'paraxial pair', 'eta': eta_p}, {'step': 'wave check', 'eta': eta or 0.0}]}


def _element_record(s):
    if isinstance(s, wave.Plane):
        return {'kind': 'plane', 'z_um': s.z * 1e6, 'n_before': s.n_before, 'n_after': s.n_after}
    if isinstance(s, wave.Grin):
        return {'kind': 'grin', 'z_um': s.z * 1e6, 'length_um': s.length * 1e6, 'n0': s.n0, 'gradient_per_m': s.g,
                'core_radius_um': s.core_radius * 1e6, 'n_clad': s.n_clad}
    return {'kind': 'asphere', 'z_um': s.z * 1e6, 'curvature_per_m': s.curvature, 'conic': s.conic,
            'aspheric_even_si': list(s.aspheric), 'n_before': s.n_before, 'n_after': s.n_after, 'outside': s.outside,
            'clear_radius_um': s.radius * 1e6}


def _side_record(d):
    from . import fabrication
    notes = {k: v for k, v in d.notes.items() if k != 'aplanatic_fit'}
    return {'form': d.form, 'clear_radius_um': d.radius * 1e6, 'focal_length_um': d.focal_length * 1e6,
            'material': d.material.get('label') if d.material else None,
            'material_index': d.material.get('index') if d.material else None,
            'profile': d.profile, 'profile_label': fabrication.PROFILES[d.profile]['label'] if d.profile else None,
            'surfaces': [_element_record(s) for s in d.surfaces], **notes}
