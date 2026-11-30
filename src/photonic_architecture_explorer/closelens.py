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
the substrate. Single-surface lenses use the exact point-to-collimated conic κ = −(n₁/n₂)²; singlets reuse the P4
aplanatic fit.
"""

from dataclasses import dataclass, field
import math

import numpy as np

from . import lens as lens_module, wave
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


def _native(document, name):
    p = document['ports'][name]
    block = document.get('medium_block')
    n = block['index'] if p.get('medium') == 'block' and block else document['ambient_index']
    wavelength = document['wavelength_nm'] * 1e-9
    mode = Gaussian.from_radii(tuple(v * 0.5e-6 for v in p['mfd_um']), wavelength, n,
                               tuple(p.get('wavefront_curvature_per_m') or (0.0, 0.0)))
    return Port(tuple(v * 1e-3 for v in p['position_mm']), tuple(unit(p['direction'])),
                tuple(unit(p['sagittal_axis'])), mode), n


def layout(document):
    """Coaxial layout, or (None, reason) when the Ports are not on one axis or a block face is oblique."""
    source, n_s = _native(document, 'source')
    target, n_t = _native(document, 'target')
    d = np.array(source.direction)
    rel = np.array(target.position) - np.array(source.position)
    along = float(rel @ d)
    lateral = float(np.linalg.norm(rel - along * d))
    angle = math.acos(max(-1.0, min(1.0, float(d @ np.array(target.direction)))))
    if along <= 0 or lateral > COAXIAL_LATERAL or angle > COAXIAL_ANGLE:
        return None, 'Ports are not on one axis (P7a close lenses are coaxial)'
    s = np.array(source.sagittal)
    t = np.cross(s, d)
    t /= np.linalg.norm(t)
    ts, tt = (p['waist_radius_m'] for p in target.mode.parameters())
    if abs(ts - tt) > 1e-3 * max(ts, tt) and abs(abs(float(np.array(target.sagittal) @ s)) - 1) > 1e-6:
        return None, 'elliptical Target mode rolled against the Source axes'
    planes, label = [], ''
    block = document.get('medium_block')
    if block:
        normal = np.array(unit(block['surface_normal']))
        point = np.array(block['surface_point_mm']) * 1e-3
        n_b, n_a = block['index'], document['ambient_index']
        thick = block['thickness_mm'] * 1e-3 if block.get('thickness_mm') else None
        label = block.get('label') or 'Glass'
        slope = -float(d @ normal)             # d(depth)/dz along the axis
        depth0 = -float((np.array(source.position) - point) @ normal)
        if abs(slope) < 1e-12:
            pass  # axis parallel to the faces: the medium is constant along it
        elif abs(abs(slope) - 1) > 1e-6:
            return None, 'block face oblique to the Port axis (P7a supports faces normal to the axis)'
        else:
            for level, name in ((0.0, 'surface'), (thick, 'bottom')):
                if level is None:
                    continue
                z = (level - depth0) / slope
                if 1e-9 < z < along - 1e-9:
                    inside_after = 0 <= depth0 + slope * (z + 1e-9) <= (thick if thick is not None else math.inf)
                    planes.append((z, n_a if inside_after else n_b, n_b if inside_after else n_a, f'{label} {name}'))
    planes.sort()
    q_t = target.mode.q
    return Layout(source.mode.wavelength, np.array(source.position), d, t, s, along, n_s, n_t, source.mode.q, q_t,
                  planes, source, target, label, block['index'] if block else None), None


# ----------------------------------------------------------------------------------------------- paraxial
def trace(q, n, elements, z_end, z_start=0.0, samples=None):
    """Physical q (t, s) at z_end after the elements [(z, n1, n2, c)] (reduced ABCD). `samples`: also return
    [(z, q, n)] at those positions."""
    qh = [v / n for v in q]
    z = z_start
    out = []
    marks = sorted([(e[0], 1, e) for e in elements if z_start <= e[0] <= z_end]
                   + [(s, 0, None) for s in (samples or [])])
    for zm, kind, e in marks:
        qh = [v + (zm - z) / n for v in qh]
        z = zm
        if kind == 1:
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
    surfaces: list              # wave.Surface in the side frame
    paraxial: list              # [(z, n1, n2, c)]
    n_port: float               # medium the Port launches into (lens material for a bonded lens)
    extent: tuple               # (z_min, z_max) of the lens body
    radius: float
    replaces_plane: float | None = None     # a block face consumed by a surface lens
    label: str = ''
    material: dict = field(default_factory=dict)
    focal_length: float = 0.0
    lens: object = None         # lens.Lens for a singlet (side frame)
    notes: dict = field(default_factory=dict)
    trim: float = 0.0           # paraxial power (surface/bonded) or position (singlet) trim, set by the pair fit

    def apply(self, trim):
        """(paraxial elements, wave surfaces) in the side frame with the trim applied: an axial shift of the
        singlet (m), or a relative power change of the last surface (a surface lens keeps its rim on the face)."""
        if self.form == 'singlet':
            par = [(z + trim, n1, n2, c) for z, n1, n2, c in self.paraxial]
            surfs = [wave.Surface(x.z + trim, x.curvature, x.conic, x.aspheric, x.n_before, x.n_after, x.radius,
                                  x.outside, x.label) for x in self.surfaces]
            return par, surfs
        x = self.surfaces[-1]
        c = x.curvature * (1 + trim)
        z = x.z
        if self.form == 'surface':
            z = self.replaces_plane - _sag_at(c, x.conic, x.radius)
        surf = wave.Surface(z, c, x.conic, x.aspheric, x.n_before, x.n_after, x.radius, x.outside, x.label)
        head = self.paraxial[:-1]
        _, n1, n2, _ = self.paraxial[-1]
        return [*head, (z, n1, n2, c)], [*self.surfaces[:-1], surf]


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
                  material=None):
    """Single convex surface: `surface` on a face at z_face (Port distance fixed), or `bonded` (lens body of index n1
    on the facet, surface at the distance that collimates to w_out)."""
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
        q_at, _ = trace(q_in, n_launch, [], z_v)
        w = max(radius(v, wavelength, n_launch) for v in q_at)
        R = margin * TAIL * w
        if R > r_max:
            R = r_max
        if R < MIN_MARGIN * TAIL * w * 0.999:
            raise DomainError(f'the beam at the surface (w {w * 1e6:.1f} µm) needs a clear radius '
                              f'{MIN_MARGIN * TAIL * w * 1e6:.1f} µm > {r_max * 1e6:.1f} µm')
        kappa = -(n1 / n2) ** 2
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
    return SideDesign(kind, [surf], elements, n_launch, extent, R, z_face if kind == 'surface' else None,
                      material=material or {}, focal_length=1 / phi,
                      notes={'beam_radius_at_surface_um': w * 1e6, 'rim_sag_um': rim * 1e6,
                             'port_distance_um': z_v * 1e6, 'conic': kappa})


def _singlet_side(q, n_port, wavelength, w_out, material, r_max, margin, z_limit, t_max):
    """Free-standing plano-convex singlet (aplanatic fit) collimating the Port mode to about w_out."""
    from .geometry import add, mul
    w0 = _w0(q, wavelength, n_port)
    lam_m = wavelength / n_port
    f = math.pi * w0 * w_out / lam_m                  # physical EFL in the Port medium
    n_rel = material['index'] / n_port
    t = min(lens_module.THICKNESS_FRACTION * f, t_max)
    d = f - t / n_rel
    if d < MIN_PORT_GAP:
        d = MIN_PORT_GAP
        t = n_rel * (f - d)
    if t < MIN_THICKNESS or t > t_max:
        raise DomainError(f'singlet thickness {t * 1e6:.0f} µm outside {MIN_THICKNESS * 1e6:.0f}–{t_max * 1e6:.0f} µm')
    port = Port((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0),
                Gaussian(*q, wavelength, n_port))
    lens = lens_module.Lens('source', (d, 0.0, 0.0), (1.0, 0.0, 0.0), t, n_rel, 1.0 / (f * (1 - n_rel)),
                            focal_length=f, port_distance=d)
    lens_module.set_bending(lens, 0.0)
    q_end = lens_module.equivalent_q(port, lens)
    w_lens = max(radius(v, wavelength, n_port) for v in q_end)
    R = min(margin * TAIL * w_lens, r_max)
    if R < MIN_MARGIN * TAIL * w_lens * 0.999:
        raise DomainError(f'singlet needs clear radius {MIN_MARGIN * TAIL * w_lens * 1e6:.1f} µm > {r_max * 1e6:.1f} µm')
    lens.radius = R
    angle = max(p['divergence_rad'] for p in port.mode.parameters())
    fit = lens_module.fit_aplanatic(lens, angle)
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
    return SideDesign('singlet', surfaces, paraxial, n_port, (lo, hi), lens.radius, None, material=material,
                      focal_length=f, lens=lens,
                      notes={'port_distance_um': lens.port_distance * 1e6, 'thickness_um': lens.thickness * 1e6,
                             'aplanatic_fit': fit, 'beam_radius_at_lens_um': w_lens * 1e6})


def _sag_rim(c, kappa, aspheric, r):
    from .nonparaxial import asphere_sag
    z, _ = asphere_sag(np.array([r * r]), c, kappa, aspheric)
    return float(z[0])


def side_options(q, n_port, wavelength, planes, limit, r_max, margin, t_max, port_for_material, forms):
    """Lens designs for one Port in its own frame. `planes`: block faces in this frame, nearest first."""
    out, reasons = [], []
    w0 = _w0(q, wavelength, n_port)
    material = lens_module.choose_material(port_for_material)
    w_cap = r_max / (margin * TAIL) if math.isfinite(r_max) else None
    w_relay = math.sqrt(wavelength * max(limit, 1e-6) / math.pi)  # waist whose reduced z_R ≈ the half distance
    w_top = min(w_cap, 1.4 * w_relay) if w_cap else 1.4 * w_relay
    widths = sorted({max(w_top * k, 1.5 * w0) for k in BEAM_FACTORS}, reverse=True)
    first = planes[0] if planes else None
    space = (first[0] if first else limit) - CLEARANCE
    if 'surface' in forms and first is not None:
        z_face, n1, n2, _ = first
        try:
            out.append(_surface_side('surface', q, n_port, wavelength, z_face, n1, n2, r_max, margin))
        except DomainError as exc:
            reasons.append(f'surface lens on {first[3]}: {exc}')
    contrast = abs(material['index'] - n_port) >= MIN_CONTRAST
    if not contrast and ('singlet' in forms or 'bonded' in forms):
        reasons.append(f"{material['label']} lens in a medium of index {n_port:.3f}: no index contrast")
    for w in widths:
        if not contrast:
            break
        if 'singlet' in forms:
            try:
                out.append(_singlet_side(q, n_port, wavelength, w, material, r_max, margin, space, t_max))
            except (DomainError, ValueError) as exc:
                reasons.append(f'singlet w′ {w * 1e6:.1f} µm: {exc}')
        if 'bonded' in forms:
            try:
                side = _surface_side('bonded', q, n_port, wavelength, None, material['index'], n_port, r_max, margin,
                                     w_out=w, material=material)
                if side.extent[1] + CLEARANCE > space:
                    raise DomainError(f'bonded lens {side.extent[1] * 1e6:.0f} µm long, space {space * 1e6:.0f} µm')
                if side.extent[1] > t_max:
                    raise DomainError(f'bonded lens {side.extent[1] * 1e6:.0f} µm > max thickness {t_max * 1e6:.0f} µm')
                out.append(side)
            except DomainError as exc:
                reasons.append(f'bonded w′ {w * 1e6:.1f} µm: {exc}')
    return out, reasons


# ----------------------------------------------------------------------------------------------- pair
def _mirror_surface(s, L):
    return wave.Surface(L - s.z, -s.curvature, s.conic, tuple(-a for a in s.aspheric), s.n_after, s.n_before,
                        s.radius, s.outside, s.label)


def _mirror_paraxial(elements, L):
    return [(L - z, n2, n1, -c) for z, n1, n2, c in elements]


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
    zs = [s.z for s in stack.elements if isinstance(s, wave.Surface)]
    _, _, rows = trace(q_s, src.n_port, par, lay.length, samples=[z - 1e-12 for z in zs])
    worst = math.inf
    for (z, q, n), s in zip(rows, sorted((e for e in stack.elements if isinstance(e, wave.Surface)), key=lambda e: e.z)):
        w = max(radius(v, lay.wavelength, n) for v in q)
        worst = min(worst, s.radius / (TAIL * w))
    return worst


def fit_pair(lay, src, tgt):
    """Trim each lens (power or position) to maximize the paraxial overlap, keeping the aperture ≥ 2.63 w."""
    from scipy.optimize import minimize
    scale = (src.focal_length * 0.05 if src.form == 'singlet' else 0.05,
             tgt.focal_length * 0.05 if tgt.form == 'singlet' else 0.05)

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
    p = lay.origin + lay.axis * z
    return p if radial is None else p + radial


def lens_entries(lay, src, tgt, trim):
    """Scene lens records (world frame, mm) for both sides."""
    out = []
    for side, design, t in (('source', src, trim[0]), ('target', tgt, trim[1])):
        _, surfaces = design.apply(t)
        if side == 'target':
            surfaces = [_mirror_surface(x, lay.length) for x in surfaces]
        out.append(_entry(lay, side, design, surfaces))
    return out


def _profile(s, r):
    from .nonparaxial import asphere_sag
    z, _ = asphere_sag(r * r, s.curvature, s.conic, s.aspheric)
    return s.z + z


def _entry(lay, side, design, surfaces):
    """Lens body outline for drawing and constraint checks (two meridional loops and rim circles, as lens.outline)."""
    surfaces = sorted(surfaces, key=lambda s: s.z)
    R = design.radius
    r = np.linspace(-R, R, 49)
    if design.form == 'singlet':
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
        lines.append((((lay.origin + lay.axis * z) + R * ring) * 1e3).tolist())
    z_front, z_back = float(front[len(front) // 2]), float(back[len(back) // 2])
    axis_out = lay.axis if side == 'source' else -lay.axis
    flat_z, curved_z = (z_front, z_back) if side == 'source' else (z_back, z_front)
    if design.form == 'surface':
        flat_z, curved_z = float(_profile(surfaces[0], np.array([R]))[0]), surfaces[0].z
    kind_label = {'singlet': 'aspheric', 'surface': 'surface', 'bonded': 'bonded'}[design.form]
    entry = {'id': 'L1' if side == 'source' else 'L2', 'side': side, 'kind': kind_label,
             'flat_vertex_mm': list(_world(lay, flat_z) * 1e3), 'curved_vertex_mm': list(_world(lay, curved_z) * 1e3),
             'axis': list(axis_out), 'focal_length_um': design.focal_length * 1e6,
             'thickness_um': abs(curved_z - flat_z) * 1e6, 'clear_radius_um': R * 1e6,
             'port_distance_um': design.notes.get('port_distance_um'),
             'relative_index': (design.material.get('index') or 0) / design.n_port if design.material else None,
             'material': design.material.get('label') if design.material else lay.block_label,
             'material_source': design.material.get('source') if design.material else None,
             'uncoated_transmission': design.material.get('uncoated_normal_transmission_two_faces') if design.material else None,
             'form': design.form, 'outline_mm': lines}
    return entry


def channel_offsets(spec, lay):
    if not spec:
        return [np.zeros(3)]
    axis = np.array(unit(spec.get('source_axis') or list(lay.s_axis)))
    axis = axis - (axis @ lay.axis) * lay.axis
    axis /= np.linalg.norm(axis)
    n, pitch = spec['channels'], spec['pitch_um'] * 1e-6
    return [axis * pitch * (i - (n - 1) / 2) for i in range(n)]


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
    for entry in entries:
        base = lens_module.body_points(entry)
        for off in offsets:
            pts = base + off
            points_all.append(pts)
            if constraints is not None and constraints.bodies is not None and reason is None:
                bodies = constraints.bodies
                if entry.get('form') == 'bonded':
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
        a = (np.array(e['flat_vertex_mm']) * 1e-3 - lay.origin) @ lay.axis
        b = (np.array(e['curved_vertex_mm']) * 1e-3 - lay.origin) @ lay.axis
        lens_ranges.append((min(a, b), max(a, b)))
    cuts = sorted({0.0, L, *(z for r in lens_ranges for z in r), *(z for z, *_ in lay.planes)})
    cuts = [z for z in cuts if 0 <= z <= L]

    def medium(z):
        if any(lo - 1e-12 <= z <= hi + 1e-12 for lo, hi in lens_ranges):
            return 'lens'
        n = lay.n_source
        for zp, n1, n2, _ in lay.planes:
            if zp < z:
                n = n2
        return 'block' if lay.block_index is not None and abs(n - lay.block_index) < 1e-12 else None
    segments = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        if b - a < 1e-12:
            continue
        mid = 0.5 * (a + b)
        seg = {'start_mm': list(_world(lay, a) * 1e3), 'end_mm': list(_world(lay, b) * 1e3), 'length_mm': (b - a) * 1e3,
               'direction': list(lay.axis), 't_axis': list(lay.t_axis), 's_axis': list(lay.s_axis)}
        m = medium(mid)
        if m:
            seg['medium'] = m
        segments.append(seg)
    beam = []
    for z, q, n in rows:
        k = next((i for i, (a, b) in enumerate(zip(cuts[:-1], cuts[1:])) if a - 1e-12 <= z <= b + 1e-12), len(segments) - 1)
        beam.append({'segment': min(k, len(segments) - 1), 'distance_mm': z * 1e3, 'point_mm': list(_world(lay, z) * 1e3),
                     'radius_t_um': radius(q[0], lay.wavelength, n) * 1e6,
                     'radius_s_um': radius(q[1], lay.wavelength, n) * 1e6})
    points = [list(_world(lay, z) * 1e3) for z in cuts]
    return {'mirrors': [], 'lenses': entries,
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
        pitch_r = fill * array['pitch_um'] * 0.5e-6
        if pitch_r < r_max:
            r_max, why = pitch_r, f'array pitch {array["pitch_um"]:g} µm × fill {fill:g}'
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


def study(document, constraints):
    """All lens-form pairs for a coaxial layout; returns the Family dict for api.extra_families."""
    lay, reason = applies(document)
    if lay is None:
        return None
    r_max, r_why, margin, t_max, forms = limits(document, lay)
    L = lay.length
    rev_planes, q_rev = _reversed(lay)
    half = L / 2
    src_opts, src_reasons = side_options(lay.q_source, lay.n_source, lay.wavelength,
                                         [p for p in lay.planes if p[0] < L], half, r_max, margin, t_max,
                                         lay.source, forms)
    tgt_opts, tgt_reasons = side_options(q_rev, lay.n_target, lay.wavelength,
                                         [p for p in rev_planes if p[0] < L], half, r_max, margin, t_max,
                                         lay.target, forms)
    base = {'key': 'close_lens', 'label': '근접 Lens 직결', 'elements': 2,
            'limits': {'max_clear_radius_um': r_max * 1e6 if math.isfinite(r_max) else None, 'radius_from': r_why,
                       'aperture_margin': margin, 'max_thickness_um': t_max * 1e6, 'forms': list(forms)},
            'side_reasons': {'source': src_reasons, 'target': tgt_reasons}, 'physics': pitch_physics(lay, r_max)}
    if not src_opts or not tgt_opts:
        side = 'Source' if not src_opts else 'Target'
        first = (src_reasons if not src_opts else tgt_reasons)[:1]
        return {**base, 'status': 'Fail', 'accepted': [], 'candidates': [],
                'reason': f'no close lens fits the {side} Port' + (f' ({first[0]})' if first else '')}
    pairs = []
    for a in src_opts:
        for b in tgt_opts:
            if a.extent[1] + CLEARANCE > L - b.extent[1]:
                continue
            try:
                trim, eta = fit_pair(lay, a, b)
            except (DomainError, ValueError, ZeroDivisionError):
                continue
            pairs.append((eta, a, b, trim))
    if not pairs:
        return {**base, 'status': 'Fail', 'accepted': [], 'candidates': [],
                'reason': 'the two lenses do not fit between the Ports'}
    pairs.sort(key=lambda p: -p[0])
    ranked = []
    for eta_p, a, b, trim in _distinct(pairs)[:WAVE_RANK]:
        q_s = _port_q(lay.q_source, lay.n_source, a.n_port)
        q_t = _port_q(lay.q_target, lay.n_target, b.n_port)
        widest = _widest(lay, a, b, trim)
        try:
            trim, _ = refine_pair(lay, a, b, trim, q_s, q_t, widest)
            _, stack = assemble(lay, a, b, trim)
            quick = wave.coupling(stack, lay.wavelength, q_s, q_t, _widest(lay, a, b, trim))['eta']
        except DomainError as exc:
            base['side_reasons'].setdefault('pairs', []).append(f'{a.form}+{b.form}: {exc}')
            continue
        widest = _widest(lay, a, b, trim)
        _, stack = assemble(lay, a, b, trim)
        ranked.append((quick, paraxial_eta(lay, a, b, trim), a, b, trim, stack, q_s, q_t, widest))
    if not ranked:
        return {**base, 'status': 'Fail', 'accepted': [], 'candidates': [],
                'reason': 'the field check could not follow any lens pair'}
    ranked.sort(key=lambda r: -r[0])
    spec = document.get('array')
    offsets = channel_offsets(spec, lay)
    candidates = []
    for i, (quick, eta_p, a, b, trim, stack, q_s, q_t, widest) in enumerate(ranked):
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
    return {**base, 'status': 'Computed' if accepted else 'Fail', 'accepted': accepted, 'candidates': candidates,
            'reason': why}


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


def refine_pair(lay, a, b, trim, q_s, q_t, widest):
    """Trim both lenses on the field check itself (Nelder–Mead from the paraxial trim). At SSC-class divergence a
    single conic surface leaves a defocus that the paraxial model does not see; the field check does."""
    from scipy.optimize import minimize
    scale = (a.focal_length * 0.03 if a.form == 'singlet' else 0.03,
             b.focal_length * 0.03 if b.form == 'singlet' else 0.03)

    def eta(x):
        t = (trim[0] + x[0] * scale[0], trim[1] + x[1] * scale[1])
        try:
            _, stack = assemble(lay, a, b, t)
            return wave.coupling(stack, lay.wavelength, q_s, q_t, widest, refine=0.5)['eta']
        except (DomainError, ValueError, ZeroDivisionError, FloatingPointError):
            return 0.0
    start = eta([0.0, 0.0])
    run = minimize(lambda x: -eta(x), [0.0, 0.0], method='Nelder-Mead',
                   options={'xatol': 1e-3, 'fatol': 1e-5, 'maxiter': 40, 'initial_simplex': [[0, 0], [0.5, 0], [0, 0.5]]})
    if -run.fun <= start:
        if start <= 0:
            raise DomainError('the field check fails for this pair')
        return trim, start
    return (trim[0] + run.x[0] * scale[0], trim[1] + run.x[1] * scale[1]), -run.fun


FORM_KO = {'singlet': '독립 Lens', 'surface': '면 형성 Lens', 'bonded': '끝면 접합 Lens'}


def _record(lay, a, b, trim, eta_p, check, entries, violation, margins, spec, rank):
    eta = check.get('normalized_mode_overlap')
    scene = build_scene(lay, a, b, trim, entries)
    accepted = check['status'] == 'Computed' and violation is None and (eta or 0) >= ACCEPT_ETA
    radii = [max(s['radius_t_um'], s['radius_s_um']) for s in scene['beam']['samples']]
    widest = max(a.radius, b.radius) * 2e6
    array = None
    if spec:
        pitch = spec['pitch_um']
        spill = max(math.exp(-2 * (pitch * 0.5e-6) ** 2 / (s.radius / (DEFAULT_MARGIN * TAIL)) ** 2) for s in (a, b))
        tp = spec.get('target_pitch_um')
        array = {'channels': spec['channels'], 'pitch_um': pitch, 'per_channel_optics': True,
                 'widest_element_um': widest, 'fits': widest <= pitch * 1.0 + 1e-9,
                 'target_pitch_matches': tp is None or abs(tp - pitch) < 1e-6,
                 'worst_eta': eta if (tp is None or abs(tp - pitch) < 1e-6) else None,
                 'neighbour_spill_bound': spill,
                 'note': 'identical coaxial channels: every channel has the same η; spill = Gaussian tail beyond '
                         'half a pitch at the lens'}
        if not array['target_pitch_matches']:
            accepted = False
            violation = violation or 'Target pitch differs from the Source pitch (coaxial lens array needs equal pitch)'
    label = f"{FORM_KO[a.form]} + {FORM_KO[b.form]}"
    return {
        'id': f'CL-{a.form[0].upper()}{b.form[0].upper()}-{rank + 1}', 'family': 'close_lens', 'model': 'coaxial_wave',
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
        'alignment': {'status': 'Uncomputed', 'reason': 'P7a: close-lens tolerances come with the P8 array Monte Carlo'},
        'fit_history': [{'step': 'paraxial pair', 'eta': eta_p}, {'step': 'wave check', 'eta': eta or 0.0}]}


def _side_record(d):
    notes = {k: v for k, v in d.notes.items() if k != 'aplanatic_fit'}
    return {'form': d.form, 'clear_radius_um': d.radius * 1e6, 'focal_length_um': d.focal_length * 1e6,
            'material': d.material.get('label') if d.material else None,
            'material_index': d.material.get('index') if d.material else None,
            'surfaces': [{'z_um': s.z * 1e6, 'curvature_per_m': s.curvature, 'conic': s.conic,
                          'aspheric_even_si': list(s.aspheric), 'n_before': s.n_before, 'n_after': s.n_after,
                          'outside': s.outside} for s in d.surfaces], **notes}
