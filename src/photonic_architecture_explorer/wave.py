"""P7a: coaxial scalar field check for lenses close to a Port (radial angular spectrum + thin ray slabs).

The ray check in `nonparaxial.py` maps every plane-wave direction of the Port mode to one ray from the Port point,
which is exact only when the first element lies many Rayleigh ranges from the Port. A lens a few Rayleigh ranges
from a fibre or an SSC facet (the only place it fits a 127 µm or 50 µm pitch) breaks that assumption, so close
lenses are checked here with fields instead.

Model (scalar, rotationally symmetric, coaxial; no polarization and no Fresnel coefficients, as the ray check):

* The field is a function of the radius r on the quasi-discrete Hankel transform grid of order 0
  (Guizar-Sicairos & Gutiérrez-Vega, J. Opt. Soc. Am. A 21, 53, 2004): N Bessel-zero samples inside a window
  radius; the transform is orthogonal, so power is conserved to rounding.
* Between surfaces the medium is homogeneous: exact angular-spectrum propagation, kz = √((k₀n)² − (2πν)²)
  (no paraxial approximation; evanescent components decay). Planar interfaces normal to the axis only change n.
* A curved surface (even asphere) is crossed in a thin slab from the plane just before its sag range to the plane
  just after it: every sample becomes a ray along the local phase gradient, is refracted exactly at the surface, and
  arrives with phase −k₀·OPL and amplitude from power conservation in annuli. The slab is ≲ 30 µm deep while the
  beam there is ≳ 10 µm wide, so diffraction inside it is small (Fresnel length ≫ slab); the reference tests check
  this against analytic Gaussian propagation and against the P3 ray check. Rays outside a lens's clear radius are
  dropped (clipped power).
* A smooth absorbing rim (outer 8 % of the window) removes light that leaves the window.

η is the overlap of the arriving field with the Target mode, normalized by the power launched by the Source Port
(light clipped by an aperture or absorbed at the rim counts as lost). Convergence: the sample count is doubled and
the window widened by 25 %; both must move η by less than WAVE_CONVERGENCE_LIMIT.
"""

from dataclasses import dataclass, field
import math

import numpy as np
from scipy.special import j0, j1, jn_zeros

from .gaussian import DomainError
from .nonparaxial import asphere_sag

WAVE_CONVERGENCE_LIMIT = 3e-3   # measured sampling change of the slab mapping ≤ 1.8e-3 on the P7a fixtures (docs/VALIDATION.md)
RIM = 0.08
SLAB_MARGIN = 0.2e-6
POWER_FLOOR = 1e-10          # samples weaker than this (relative intensity) carry no ray
FOLD_LIMIT = 1e-3            # power on a folded slab mapping (dropped, so counted as loss) above which the check is Invalid
MAX_SAMPLES = 4096
DEBUG = False


@dataclass
class Surface:
    """Rotationally symmetric even asphere crossing the axis at `z` (m along the axis from the Source Port).

    Sag along +z: z(r) = c r²/(1 + √(1 − (1+κ)c²r²)) + Σ a_i r^(2i). The medium changes from `n_before` to
    `n_after` inside the clear radius; light outside it is clipped. `outside` ('flat' = a lens formed on a face,
    'absent' = a free-standing lens) only matters for drawing and the body checks.
    """
    z: float
    curvature: float
    conic: float
    aspheric: tuple
    n_before: float
    n_after: float
    radius: float
    outside: str = 'absent'
    label: str = ''

    def sag(self, r):
        r = np.asarray(r, float)
        z, slope = asphere_sag(r ** 2, self.curvature, self.conic, self.aspheric)
        return z, slope * r

    def sag_range(self):
        z, _ = self.sag(np.linspace(0, self.radius, 400))
        return self.z + float(z.min()), self.z + float(z.max())


@dataclass
class Plane:
    """Planar interface normal to the axis at `z` (a block face)."""
    z: float
    n_before: float
    n_after: float
    label: str = ''


@dataclass
class Grin:
    """Graded-index segment from z to z + length: n(r) = n0·√(1 − (g r)²) inside the core radius, n_clad outside.
    Crossed by symmetric split steps (angular spectrum in n0, phase screen −k₀(n(r) − n0)·dz)."""
    z: float
    length: float
    n0: float
    g: float
    core_radius: float
    n_clad: float
    label: str = 'GRIN'

    @property
    def n_before(self):
        return self.n0

    @property
    def n_after(self):
        return self.n0

    def index(self, r):
        inside = np.clip(1 - (self.g * r) ** 2, 0, None)
        return np.where(r <= self.core_radius, self.n0 * np.sqrt(inside), self.n_clad)


GRIN_STEP_M = 2.0e-6


@dataclass
class Stack:
    """Everything between the Source Port (z = 0) and the Target Port (z = length)."""
    length: float
    n_source: float
    elements: list = field(default_factory=list)

    def medium_after(self, z):
        n = self.n_source
        for e in sorted(self.elements, key=lambda e: e.z):
            if e.z <= z:
                n = e.n_after
        return n


_KERNELS = {}


def _kernel(n):
    """Bessel zeros and the transform matrix of an n-sample QDHT (independent of the window radius; cached)."""
    if n not in _KERNELS:
        zeros = jn_zeros(0, n + 1)
        S, j = zeros[-1], zeros[:-1]
        J1 = np.abs(j1(j))
        T = (2 / S) * j0(np.outer(j, j) / S) / np.outer(J1, J1)
        if len(_KERNELS) > 8:
            _KERNELS.pop(next(iter(_KERNELS)))
        _KERNELS[n] = (S, j, J1, T)
    return _KERNELS[n]


class Radial:
    """Order-0 quasi-discrete Hankel transform grid (N samples, window radius R)."""

    def __init__(self, n, window):
        self.S, self.j, self.J1, self.T = _kernel(n)
        self.n, self.window_radius = n, window
        self.r = self.j * window / self.S
        self.nu = self.j / (2 * np.pi * window)
        self.weight = 2 * window ** 2 / (self.S ** 2 * self.J1 ** 2)   # ∫ g r dr ≈ Σ g w
        edge = RIM * window
        d = window - self.r
        self.taper = np.where(d >= edge, 1.0, np.sin(np.clip(d / edge, 0, 1) * np.pi / 2) ** 2)

    def power(self, E):
        return float(np.sum(np.abs(E) ** 2 * self.weight))

    def inner(self, A, B):
        return complex(np.sum(A * np.conj(B) * self.weight))

    def propagate(self, E, dz, index, wavelength):
        if dz == 0:
            return E
        k = 2 * np.pi * index / wavelength
        kz = np.conj(np.sqrt((k * k - (2 * np.pi * self.nu) ** 2).astype(complex)))  # Im kz ≤ 0: e^{−ikz} decays
        F = self.T @ (E / self.J1)
        return (self.T @ (F * np.exp(-1j * kz * dz))) * self.J1 * self.taper


def gaussian(grid, q, wavelength, index):
    """Circular Gaussian (1/q = 1/R − iλ/(πnw²), physical lengths, e^{−ikz} convention) on the radial grid."""
    k = 2 * np.pi * index / wavelength
    return np.exp(-0.5j * k * grid.r ** 2 / q)


def _intersect(surface, r0, z0, st, ct):
    """Path length s from (r0, z0) along (st, ct) to the surface (Newton from the vertex plane)."""
    s = (surface.z - z0) / ct
    for _ in range(40):
        rho = r0 + s * st
        z, dz = surface.sag(np.abs(rho))
        dz = dz * np.sign(rho)
        g = z0 + s * ct - (surface.z + z)
        step = g / (ct - dz * st)
        s = s - step
        if np.nanmax(np.abs(step)) < 1e-15:
            break
    return s


def through_surface(grid, E, z_a, z_b, surface, wavelength):
    """Field at plane z_b (medium n_after) from the field at plane z_a (medium n_before) across one curved surface.
    Returns (field, clipped power, folded power fraction)."""
    k0 = 2 * np.pi / wavelength
    n1, n2 = surface.n_before, surface.n_after
    r = grid.r
    edge = np.clip((surface.radius - r) / wavelength, 0, 1)   # aperture edge smoothed over one wavelength
    E = E * np.sin(edge * np.pi / 2)
    intensity = np.abs(E) ** 2
    aperture = r <= surface.radius          # the slab is thin: light outside the clear radius misses the lens
    live = aperture & (intensity > POWER_FLOOR * intensity.max())
    phase = np.unwrap(np.angle(np.where(live, E, 1.0)))
    kr = -np.gradient(phase, r)                     # E ∝ exp(−i k_r r)
    st = np.clip(kr / (k0 * n1), -0.999, 0.999)
    ct = np.sqrt(1 - st * st)
    with np.errstate(invalid='ignore', divide='ignore'):
        s1 = _intersect(surface, r, z_a, st, ct)
    rho = r + s1 * st
    z_hit = z_a + s1 * ct
    inside = live & np.isfinite(s1) & (np.abs(rho) <= surface.radius) & (s1 > -1e-12)
    _, slope = surface.sag(np.abs(np.where(np.isfinite(rho), rho, 0)))
    slope = slope * np.sign(rho)
    nr, nz = -slope, np.ones_like(slope)     # normal along +z in the meridional plane (radial, axial)
    norm = np.sqrt(nr * nr + nz * nz)
    nr, nz = nr / norm, nz / norm
    cos_i = st * nr + ct * nz
    ratio = n1 / n2
    sin2 = ratio * ratio * (1 - cos_i * cos_i)
    inside &= sin2 < 1
    cos_t = np.sqrt(np.clip(1 - sin2, 0, None))
    dr = ratio * st + (cos_t - ratio * cos_i) * nr
    dzv = ratio * ct + (cos_t - ratio * cos_i) * nz
    with np.errstate(invalid='ignore', divide='ignore'):
        s2 = (z_b - z_hit) / dzv
    r_b = rho + s2 * dr
    opl = n1 * s1 + n2 * s2
    phase_b = phase - k0 * opl
    clipped = float(np.sum(np.where(~inside, intensity, 0) * grid.weight))
    keep = inside & np.isfinite(r_b) & (r_b >= 0)
    if keep.sum() < 4:
        raise DomainError('no ray crosses the lens surface')
    ra = r[keep]
    rb, drb = _smooth_map(ra, r_b[keep], intensity[keep], 0.5 * wavelength / n1)
    total = max(grid.power(E), 1e-300)
    # a ray that lands behind an earlier one (r_b not increasing) means a fold (caustic) in the slab mapping
    ahead = np.maximum.accumulate(rb)
    bad = (drb <= 0) | (rb < ahead - 1e-12)
    power_a = intensity[keep] * grid.weight[keep]
    folded = float(np.sum(np.where(bad, power_a, 0)) / total)
    good = ~bad
    if good.sum() < 4:
        raise DomainError('the surface mapping folds everywhere')
    rb, ph, power_a = rb[good], phase_b[keep][good], power_a[good]
    # power-conserving amplitude: the cumulative power carried by the rays, read on the output grid between
    # neighbouring samples (no derivative of the ray positions, so position noise cannot create power)
    cum = np.concatenate([[0.0], np.cumsum(power_a)])
    edges = np.concatenate([[0.0], 0.5 * (r[1:] + r[:-1]), [r[-1] + 0.5 * (r[-1] - r[-2])]])
    mids = np.concatenate([[max(0.0, rb[0] - 0.5 * (rb[1] - rb[0]))], 0.5 * (rb[1:] + rb[:-1]),
                           [rb[-1] + 0.5 * (rb[-1] - rb[-2])]])
    c_out = np.interp(edges, mids, cum)
    amp = np.sqrt(np.clip(np.diff(c_out), 0, None) / grid.weight)
    out = amp * np.exp(1j * np.interp(r, rb, ph))
    return out * grid.taper, clipped, folded


def _smooth_map(ra, rb, weight, sigma):
    """Smoothed slab mapping r_b(r_a) and its slope: the ray displacement r_b − r_a is low-pass filtered with a
    Gaussian of width `sigma` (half a wavelength in the medium; ray optics carries no structure below that). The
    mapping of a lens slab is smooth, but its sample-to-sample noise (ray directions from the numerical phase
    gradient, aperture-diffraction ripple in the weak tails) would otherwise become amplitude ripple and folds."""
    from scipy.ndimage import gaussian_filter1d
    step = float(np.median(np.diff(ra))) if len(ra) > 1 else sigma
    shift = gaussian_filter1d(rb - ra, max(sigma / step, 0.5), mode='nearest')
    smooth = ra + shift
    slope = 1 + np.gradient(shift, ra)
    return smooth, slope


def run(stack, grid, E, wavelength):
    """Carry the field from z = 0 to z = stack.length. Returns (field, clipped power, folded power fraction)."""
    items = sorted(stack.elements, key=lambda e: e.z if isinstance(e, (Plane, Grin)) else e.sag_range()[0])
    z, n = 0.0, stack.n_source
    clipped, folded = 0.0, 0.0
    for e in items:
        if isinstance(e, Grin):
            if abs(n - e.n0) > 1e-9:
                raise DomainError('medium before a GRIN segment does not match the stack')
            E = grid.propagate(E, e.z - z, n, wavelength)
            steps = max(1, int(math.ceil(e.length / GRIN_STEP_M)))
            dz = e.length / steps
            screen = np.exp(-1j * 2 * np.pi / wavelength * (e.index(grid.r) - e.n0) * dz)
            E = grid.propagate(E, dz / 2, e.n0, wavelength)
            for i in range(steps):
                E = E * screen
                E = grid.propagate(E, dz if i < steps - 1 else dz / 2, e.n0, wavelength)
            z, n = e.z + e.length, e.n0
            continue
        if isinstance(e, Plane):
            if e.z < z - 2 * SLAB_MARGIN - 1e-12:
                raise DomainError('a planar interface lies inside a lens surface slab')
            E = grid.propagate(E, max(e.z - z, 0.0), n, wavelength)   # a lens layer's face at its slab edge
            z, n = max(e.z, z), e.n_after
            continue
        lo, hi = e.sag_range()
        z_a, z_b = lo - SLAB_MARGIN, hi + SLAB_MARGIN
        if z_a < z - 2 * SLAB_MARGIN - 1e-12:
            raise DomainError('lens surfaces overlap along the axis')
        z_a = max(z_a, z)
        if abs(n - e.n_before) > 1e-9:
            raise DomainError('medium before a lens surface does not match the stack')
        E = grid.propagate(E, z_a - z, n, wavelength)
        E, c, f = through_surface(grid, E, z_a, z_b, e, wavelength)
        clipped += c
        folded = max(folded, f)
        z, n = z_b, e.n_after
    if z > stack.length + 1e-12:
        raise DomainError('a lens surface reaches past the Target plane')
    E = grid.propagate(E, stack.length - z, n, wavelength)
    return E, clipped, folded


def _beam_radius(q, wavelength, index):
    return math.sqrt(-wavelength / (math.pi * index * (1 / complex(q)).imag))


def choose_grid(stack, wavelength, q_source, q_target, widest, n_max, refine=1, wider=1.0):
    """Window radius: the widest aperture or beam (× 1.3 / 2) or 6 Port radii, plus the rim. Sample spacing: the
    smaller of λ/(12 n_max) and w/12 of the narrower Port mode (the ray slabs need the phase gradient well resolved;
    measured: coarser spacing moves η by > 1e-3 behind an SSC-class singlet), divided by `refine`."""
    w_s = _beam_radius(q_source, wavelength, stack.n_source)
    w_t = _beam_radius(q_target, wavelength, stack.medium_after(stack.length))
    w_min = min(w_s, w_t)
    window = wider * max(1.3 * widest / 2, 6 * w_min) / (1 - RIM)
    dr = min(wavelength / (12 * n_max), w_min / 12) / refine
    n = int(min(MAX_SAMPLES, max(256, 256 * math.ceil(window / dr / 256))))  # multiples of 256: cached kernels
    return Radial(n, window)


def circular(q):
    return abs(q[0] - q[1]) <= 1e-6 * abs(q[0])


def coupling(stack, wavelength, q_source, q_target, widest, refine=1, wider=1.0):
    """η (normalized by the launched power), power at the Target plane, clipped and folded power.

    P10: elliptical (or astigmatic) modes through the rotationally symmetric stack are evaluated per principal axis:
    the radial check of the round beam with the t-axis q (and again with the s-axis q) gives η_t² and η_s² of a
    separable system, so η = √(η_t² · η_s²). Exact for separable (paraxial) propagation; the cross terms of the
    aberrations between the two axes are not included."""
    if not (circular(q_source) and circular(q_target)):
        rt = coupling(stack, wavelength, (q_source[0],) * 2, (q_target[0],) * 2, widest, refine, wider)
        rs = coupling(stack, wavelength, (q_source[1],) * 2, (q_target[1],) * 2, widest, refine, wider)
        return {'eta': math.sqrt(rt['eta'] * rs['eta']),
                'power_at_target': math.sqrt(rt['power_at_target'] * rs['power_at_target']),
                'clipped_power_fraction': max(rt['clipped_power_fraction'], rs['clipped_power_fraction']),
                'folded_power_fraction': max(rt['folded_power_fraction'], rs['folded_power_fraction']),
                'samples': max(rt['samples'], rs['samples']),
                'window_radius_um': max(rt['window_radius_um'], rs['window_radius_um']),
                'elliptical': {'eta_t_axis': math.sqrt(rt['eta']), 'eta_s_axis': math.sqrt(rs['eta'])}}
    n_max = max([stack.n_source] + [max(e.n_before, e.n_after) for e in stack.elements])
    grid = choose_grid(stack, wavelength, q_source[0], q_target[0], widest, n_max, refine, wider)
    E0 = gaussian(grid, q_source[0], wavelength, stack.n_source)
    launched = grid.power(E0)
    E, clipped, folded = run(stack, grid, E0, wavelength)
    T = gaussian(grid, q_target[0], wavelength, stack.medium_after(stack.length))
    eta = abs(grid.inner(E, T)) ** 2 / (grid.power(T) * launched)
    return {'eta': float(eta), 'power_at_target': grid.power(E) / launched, 'clipped_power_fraction': clipped / launched,
            'folded_power_fraction': folded, 'samples': grid.n, 'window_radius_um': grid.window_radius * 1e6}


def _element_end(e):
    if isinstance(e, Grin):
        return e.z + e.length
    if isinstance(e, Plane):
        return e.z
    return e.sag_range()[1]


def disk_fraction(r, distance, radius):
    """Fraction of the circle of radius r (centred on the axis) that lies inside a disk of `radius` centred `distance`
    off the axis (the azimuthal weight of a radial intensity on an off-axis aperture)."""
    r = np.asarray(r, float)
    if distance <= 0:
        return np.where(r <= radius, 1.0, 0.0)
    with np.errstate(invalid='ignore', divide='ignore'):
        cos = (r * r + distance * distance - radius * radius) / (2 * r * distance)
    out = np.where(cos <= -1, 1.0, np.where(cos >= 1, 0.0, np.arccos(np.clip(cos, -1, 1)) / np.pi))
    return np.where(r <= 0, 1.0 if distance <= radius else 0.0, out)


def neighbour_power(stack, wavelength, q_source, z_plane, distance, radius, refine=1, wider=1.0):
    """P8 crosstalk bound: the field of one channel carried to z_plane (all elements before it, rim diffraction of
    the clipped apertures included) and the fraction of the launched power that falls on a neighbouring aperture of
    `radius` centred `distance` off axis. Returns (fraction, samples, window radius)."""
    if not circular(q_source):   # P10: elliptical: the larger of the two principal-axis round beams (conservative)
        runs = [neighbour_power(stack, wavelength, (q, q), z_plane, distance, radius, refine, wider) for q in q_source]
        return max(runs, key=lambda r: r[0])
    part = Stack(z_plane, stack.n_source, [e for e in stack.elements
                                           if _element_end(e) < z_plane])
    n_max = max([part.n_source] + [max(e.n_before, e.n_after) for e in part.elements])
    w_s = _beam_radius(q_source[0], wavelength, part.n_source)
    window = wider * (distance + radius + 6 * w_s) / (1 - RIM)
    dr = min(wavelength / (12 * n_max), w_s / 12) / refine
    n = int(min(MAX_SAMPLES, max(256, 256 * math.ceil(window / dr / 256))))
    grid = Radial(n, window)
    E0 = gaussian(grid, q_source[0], wavelength, part.n_source)
    E, _, _ = run(part, grid, E0, wavelength)
    weight = disk_fraction(grid.r, distance, radius)
    return float(np.sum(np.abs(E) ** 2 * grid.weight * weight) / grid.power(E0)), n, window


def check(stack, wavelength, q_source, q_target, widest):
    """Coupling with a convergence test (samples doubled; window widened by 25 %)."""
    base = coupling(stack, wavelength, q_source, q_target, widest)
    finer = coupling(stack, wavelength, q_source, q_target, widest, refine=2)
    wider = coupling(stack, wavelength, q_source, q_target, widest, wider=1.25)
    change = max(abs(finer['eta'] - base['eta']), abs(wider['eta'] - base['eta']))
    valid = finer['folded_power_fraction'] <= FOLD_LIMIT and finer['eta'] <= 1 + WAVE_CONVERGENCE_LIMIT
    status = ('Computed' if change <= WAVE_CONVERGENCE_LIMIT else 'Unconverged') if valid else 'Invalid'
    return {'status': status, 'normalized_mode_overlap': finer['eta'], 'eta_base': base['eta'],
            'convergence_change': change, 'convergence_limit': WAVE_CONVERGENCE_LIMIT,
            'power_at_target': finer['power_at_target'], 'clipped_power_fraction': finer['clipped_power_fraction'],
            'folded_power_fraction': finer['folded_power_fraction'], 'samples': finer['samples'],
            'window_radius_um': base['window_radius_um'],
            'method': 'radial angular spectrum (order-0 QDHT) between surfaces, exact rays through each thin surface slab',
            'omits': 'polarization, Fresnel coefficients, diffraction inside the ≲ 30 µm surface slabs',
            **({'elliptical': finer['elliptical'],
                'method_elliptical': 'per principal axis (separable): η = √(η_t² η_s²), aberration cross terms omitted'}
               if 'elliptical' in finer else {})}
