"""P3 stage 3: non-paraxial scalar check of a two-reflector relay (angular spectrum + exact rays).

The paraxial q model is trusted only inside the frozen guards. This module evaluates the same relay
without the paraxial approximation, in the regime where both waists are far (≫ Rayleigh range) from
the reflectors and the reflector patches are much larger than the wavelength:

1. The Source mode is expanded exactly into plane waves (scalar angular spectrum, no small-angle
   approximation). For a Gaussian with complex q-matrix q_s the spectrum is analytic,
   A(p) ∝ exp(i pᵀ q_s p / 2k), p the transverse wave vector.
2. Every plane-wave direction is followed as an exact ray from the Source point through the clipped
   quadric patches to the Target plane. In the far zone each direction is carried by one ray
   (stationary phase), so the arriving plane-wave component at the Target point has
     amplitude  |A| · √(k_z / q_z / J)   (flux conservation, J = |∂q/∂p|)
     phase      −k W,  W = OPL − d'·x_r  (optical path to the plane less the tilt across the plane).
3. The arriving spectrum is overlapped with the Target mode's spectrum (Parseval, exact):
     η = |∫ A B* e^{−ikW} √(J k_z/q_z) d²u|² / (∫ |A|² k_z/q_z d²u · ∫ |B|² d²u').

This is the scalar Debye (Richards–Wolf type) treatment: exact in the propagation angles, geometric
in the reflectors. It omits edge diffraction at the apertures (rays outside a patch are dropped and
reported as clipped power), polarization and the Fresnel coefficients, and the Target overlap is
normalized by the arriving field, as for the paraxial η. Convergence is checked by doubling the grid.
"""

import math

import numpy as np

from .gaussian import DomainError
from .geometry import cross, unit

GRID = 129                 # points per axis of the direction-cosine grid (doubled for the convergence check)
SCREEN_GRID = 65           # coarse grid used to rank many screened geometries
SCREEN_POINTS = 400        # at most this many feasible geometries are ranked by the non-paraxial overlap
SPECTRUM_SIGMAS = 3.6      # half-width of the grid in units of the 1/e² intensity half-angle (|A|² ≈ e^-26 at the edge)
MAX_DIRECTION_COSINE = 0.95
CONVERGENCE_LIMIT = 1e-4
FOLD_LIMIT = 1e-4         # beam power on a folded direction mapping (caustic) above which the ray picture is invalid
DEBYE_MIN_RAYLEIGH = 10.0  # P12: a powered element closer than this many Rayleigh ranges to a waist is outside the
                           # ray (Debye) picture: against a physical-optics integral a 45° fold of an SMF mode with its
                           # exact paraxial curvature reads 0.009 at 1 z_R, 0.855 at 3 z_R, 0.958 at 10 z_R (PO 0.996,
                           # 0.993, 0.979); a flat element is exact at any distance


def mirror_tuple(vertex, normal, second_axis, curvatures, half_aperture, poly=()):
    """Reflector for the bundle trace. `poly`: higher sag terms ((m, n, c), …), Δh = Σ c·u^m·v^n (m units)."""
    n = unit(normal)
    e2 = unit(second_axis)
    e1 = unit(cross(e2, n))
    return (np.array(vertex, float), np.array(n), np.array(e1), np.array(e2),
            float(curvatures[0]), float(curvatures[1]), float(half_aperture[0]), float(half_aperture[1]),
            tuple((int(m), int(q), float(c)) for m, q, c in poly))


def _poly(poly, u, v):
    """Higher sag terms and their u, v derivatives (powers built by multiplication: this is the hot loop)."""
    top = max((max(m, n) for m, n, _ in poly), default=0)
    up, vp = [np.ones_like(u), u], [np.ones_like(v), v]
    for _ in range(2, top + 1):
        up.append(up[-1] * u)
        vp.append(vp[-1] * v)
    value, du, dv = np.zeros_like(u), np.zeros_like(u), np.zeros_like(u)
    for m, n, c in poly:
        if c == 0:
            continue
        value += c * up[m] * vp[n]
        if m:
            du += (c * m) * up[m - 1] * vp[n]
        if n:
            dv += (c * n) * up[m] * vp[n - 1]
    return value, du, dv


def refracting_surface(vertex, axis, curvature, conic, aspheric, n_before, n_after, radius, profile=None, half_length=None):
    """Refracting surface for the bundle trace (indices relative to the ambient medium).

    Sag along `axis` (the forward propagation direction): z(r) = c r²/(1 + √(1 − (1+κ)c²r²)) + Σ a_i r^(2i), i = 2, 3, …
    Rotationally symmetric (r = distance from the axis, clear radius `radius`) unless `profile` is given (P4d):
    then the surface is a cylinder, r is the coordinate along `profile` (⟂ axis), the clear aperture is the
    rectangle |r| ≤ radius, |along the generator| ≤ half_length.
    """
    if profile is not None:
        profile = np.array(unit(profile))
        profile = profile - np.array(unit(axis)) * (profile @ np.array(unit(axis)))
        profile /= np.linalg.norm(profile)
    return ('refract', np.array(vertex, float), np.array(unit(axis)), float(curvature), float(conic),
            tuple(float(a) for a in aspheric), float(n_before), float(n_after), float(radius), profile,
            None if half_length is None else float(half_length))


def asphere_sag(r2, c, kappa, aspheric):
    """Sag and (dz/dr)/r as functions of r²."""
    root = np.sqrt(np.clip(1 - (1 + kappa) * c * c * r2, 1e-12, None))
    z = c * r2 / (1 + root)
    slope = c / root
    for i, a in enumerate(aspheric, start=2):
        z = z + a * r2 ** i
        slope = slope + 2 * i * a * r2 ** (i - 1)
    return z, slope


def _refract(element, o, d, alive, opl, index, target_direction):
    _, vertex, axis, c, kappa, aspheric, n1, n2, radius = element[:9]
    profile = element[9] if len(element) > 9 else None
    half_length = element[10] if len(element) > 10 else None

    def radial(rel, z):
        rho = rel - z[:, None] * axis
        if profile is None:
            return rho, rho
        u = rho @ profile
        return rho, u[:, None] * profile  # cylinder: only the profile coordinate carries sag
    den = d @ axis
    with np.errstate(divide='ignore', invalid='ignore'):
        t = ((vertex - o) @ axis) / den
    for _ in range(10):  # Newton on z(p) − sag(r(p)) = 0 from the vertex-plane intersection
        p = o + d * t[:, None]
        rel = p - vertex
        z = rel @ axis
        _, rho = radial(rel, z)
        sag, slope = asphere_sag((rho * rho).sum(1), c, kappa, aspheric)
        g = z - sag
        dd = d - den[:, None] * axis
        if profile is not None:
            dd = (dd @ profile)[:, None] * profile
        dg = den - slope * (rho * dd).sum(1)
        with np.errstate(divide='ignore', invalid='ignore'):
            t = t - g / dg
    p = o + d * t[:, None]
    rel = p - vertex
    z = rel @ axis
    full, rho = radial(rel, z)
    r2 = (rho * rho).sum(1)
    sag, slope = asphere_sag(r2, c, kappa, aspheric)
    if profile is None:
        inside_aperture = r2 <= radius * radius
    else:
        along = full - rho
        inside_aperture = (r2 <= radius * radius) & ((along * along).sum(1) <= (half_length or radius) ** 2)
    with np.errstate(invalid='ignore'):
        ok = alive & np.isfinite(t) & (t > -1e-15) & (np.abs(z - sag) < 1e-13) & inside_aperture \
            & ((1 + kappa) * c * c * r2 < 1)
    normal = axis[None, :] - slope[:, None] * rho
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    cos_i = (d * normal).sum(1)
    eta = n1 / n2
    inside = 1 - eta * eta * (1 - cos_i * cos_i)
    ok &= (inside > 0) & (cos_i > 0)
    root = np.sqrt(np.clip(inside, 0, None))
    refracted = eta * d + (root - eta * cos_i)[:, None] * normal
    opl = opl + np.where(ok, n1 * t, 0.0)
    o = np.where(ok[:, None], p, o)
    d = np.where(ok[:, None], refracted, np.array(target_direction))
    return o, d, ok, opl


def trace_bundle(origin, directions, mirrors, target_position, target_basis, target_direction):
    """Vectorised exact rays through clipped patches (quadric plus optional higher sag terms) to the Target plane.

    With higher terms, each quadric root is refined by Newton steps on the full sag. Also returns,
    per reflector, the hit coordinates (u, v) on its principal axes and the local incidence cosine.
    """
    o = np.broadcast_to(np.array(origin, float), directions.shape).copy()
    d = directions.copy()
    alive = np.ones(len(d), bool)
    opl = np.zeros(len(d))
    hits = []
    index = 1.0  # relative to the ambient medium (refracting elements change it; OPL is in ambient units)
    for element in mirrors:
        if isinstance(element[0], str):  # ('refract', vertex, axis, c, kappa, aspheric, n_before, n_after, radius)
            o, d, alive, opl = _refract(element, o, d, alive, opl, index, target_direction)
            index = element[7]
            continue
        vertex, n, e1, e2, k1, k2, h1, h2, *rest = element
        poly = rest[0] if rest else ()
        rel = o - vertex
        u, v, h = rel @ e1, rel @ e2, rel @ n
        du, dv, dh = d @ e1, d @ e2, d @ n
        a = -(k1 * du * du + k2 * dv * dv) / 2
        b = dh - k1 * u * du - k2 * v * dv
        c = h - (k1 * u * u + k2 * v * v) / 2
        with np.errstate(divide='ignore', invalid='ignore'):
            disc = b * b - 4 * a * c
            sq = np.sqrt(np.where(disc >= 0, disc, np.nan))
            qq = -0.5 * (b + np.copysign(sq, b))
            linear = np.abs(a) < 1e-14
            r1 = np.where(linear, -c / b, qq / a)
            r2 = np.where(linear, np.nan, c / qq)
        best = np.full(len(d), np.inf)
        margin = 1.2 if poly else 1.0  # the quadric root seeds the higher-order surface; final aperture test below
        for r in (r1, r2):
            ok = np.isfinite(r) & (r > 1e-12)
            uu, vv = u + r * du, v + r * dv
            ok &= (np.abs(uu) <= margin * h1) & (np.abs(vv) <= margin * h2)
            best = np.where(ok & (r < best), r, best)
        if poly:  # Newton on the full sag from the chosen quadric root only
            r = np.where(np.isfinite(best), best, 0.0)
            for _ in range(8):
                uu, vv = u + r * du, v + r * dv
                extra, pu, pv = _poly(poly, uu, vv)
                g = h + r * dh - (k1 * uu * uu + k2 * vv * vv) / 2 - extra
                slope = dh - (k1 * uu + pu) * du - (k2 * vv + pv) * dv
                with np.errstate(divide='ignore', invalid='ignore'):
                    r = r - g / slope
            uu, vv = u + r * du, v + r * dv
            extra, _, _ = _poly(poly, uu, vv)
            with np.errstate(invalid='ignore'):
                good = (np.isfinite(best) & np.isfinite(r) & (r > 1e-12)
                        & (np.abs(h + r * dh - (k1 * uu * uu + k2 * vv * vv) / 2 - extra) < 1e-13)
                        & (np.abs(uu) <= h1) & (np.abs(vv) <= h2))
            best = np.where(good, r, np.inf)
        alive &= np.isfinite(best)
        best = np.where(np.isfinite(best), best, 0.0)
        d = np.where(alive[:, None], d, np.array(target_direction))  # dead rays: keep finite placeholders
        o = o + d * best[:, None]
        opl += best
        opl += (index - 1.0) * best  # reflectors inside a medium other than the ambient one
        rel = o - vertex
        u, v = rel @ e1, rel @ e2
        _, pu, pv = _poly(poly, u, v) if poly else (0.0, 0.0, 0.0)
        normal = n[None, :] - (k1 * u + pu)[:, None] * e1[None, :] - (k2 * v + pv)[:, None] * e2[None, :]
        normal /= np.linalg.norm(normal, axis=1)[:, None]
        cosine = -(d * normal).sum(1)
        hits.append({'u': np.where(alive, u, 0.0), 'v': np.where(alive, v, 0.0), 'cos': np.where(alive, cosine, 1.0)})
        d = d - 2 * (d * normal).sum(1)[:, None] * normal
    den = d @ target_direction
    alive &= den > 1e-9
    with np.errstate(divide='ignore', invalid='ignore'):
        t = ((np.array(target_position) - o) @ target_direction) / den
    alive &= t > 0
    t = np.where(alive, t, 0.0)
    x = o + d * t[:, None] - np.array(target_position)
    opl += index * t
    keep = alive[:, None]
    return {'alive': alive, 'opl': np.where(alive, opl, 0.0), 'x': np.where(keep, x @ target_basis, 0.0),
            'u': np.where(keep, d @ target_basis, 0.0), 'hits': hits}


def _spectrum(qmatrix, k, u):
    """Plane-wave amplitude of a Gaussian with q-matrix (= Q⁻¹) at direction cosines u (…, 2)."""
    p = k * u
    return np.exp(1j * np.einsum('...i,ij,...j', p, qmatrix, p) / (2 * k))


def _derivative(values, alive, step, axis):
    """∂values/∂axis from alive neighbours only: central inside, one-sided next to a clipped ray, so that the
    Jacobian at the edge of a hard aperture does not use the placeholders of dead rays."""
    v = np.moveaxis(values, axis, 0)
    a = np.moveaxis(alive, axis, 0)
    out = np.zeros_like(v)
    prev_ok = np.zeros_like(a)
    next_ok = np.zeros_like(a)
    prev_ok[1:] = a[:-1]
    next_ok[:-1] = a[1:]
    back = np.zeros_like(v)
    ahead = np.zeros_like(v)
    back[1:] = v[1:] - v[:-1]
    ahead[:-1] = v[1:] - v[:-1]
    both = prev_ok & next_ok
    out[both] = (back[both] + ahead[both]) / (2 * step)
    only_prev = prev_ok & ~next_ok
    out[only_prev] = back[only_prev] / step
    only_next = next_ok & ~prev_ok
    out[only_next] = ahead[only_next] / step
    return np.moveaxis(out, 0, axis)


def field(source_q, source_basis, source_position, source_direction, target_q, target_basis, target_position,
          target_direction, mirrors, k, half_angle, grid=GRID):
    """Terms of the overlap integral on one direction grid: η = |Σ amplitude·e^{i phase}|² · step⁴ / norm."""
    limit = min(MAX_DIRECTION_COSINE, SPECTRUM_SIGMAS * half_angle)
    axis = np.linspace(-limit, limit, grid)
    step = axis[1] - axis[0]
    uu, vv = np.meshgrid(axis, axis, indexing='ij')
    inside = uu ** 2 + vv ** 2 < limit ** 2
    kz = np.sqrt(np.clip(1 - uu ** 2 - vv ** 2, 0, None))
    directions = (uu[..., None] * source_basis[:, 0] + vv[..., None] * source_basis[:, 1]
                  + kz[..., None] * np.array(source_direction))
    ray = trace_bundle(source_position, directions.reshape(-1, 3), mirrors, target_position, target_basis,
                       np.array(target_direction))
    shape = uu.shape
    alive = ray['alive'].reshape(shape) & inside
    uq = ray['u'].reshape(shape + (2,))
    xr = ray['x'].reshape(shape + (2,))
    qz = np.sqrt(np.clip(1 - (uq ** 2).sum(-1), 1e-300, None))
    w = ray['opl'].reshape(shape) - (uq * xr).sum(-1)
    signed = (_derivative(uq[..., 0], alive, step, 0) * _derivative(uq[..., 1], alive, step, 1)
              - _derivative(uq[..., 0], alive, step, 1) * _derivative(uq[..., 1], alive, step, 0))
    jac = np.abs(signed)
    a = _spectrum(source_q, k, np.stack([uu, vv], -1))
    power = np.where(alive, abs(a) ** 2, 0.0)
    centre = np.sign(signed[grid // 2, grid // 2]) or 1.0
    # direction mapping folded (caustic); differences that reach a dead (clipped) ray are not folds
    interior = alive.copy()
    interior[1:] &= alive[:-1]
    interior[:-1] &= alive[1:]
    interior[:, 1:] &= alive[:, :-1]
    interior[:, :-1] &= alive[:, 1:]
    fold = float(power[interior & (np.sign(signed) != centre)].sum() / max(power.sum(), 1e-300))
    b = _spectrum(target_q, k, uq)
    weight = np.where(alive, np.sqrt(np.nan_to_num(jac) * kz / qz), 0.0)
    arriving = (np.where(alive, abs(a) ** 2 * kz / qz, 0.0)).sum() * step * step
    launched = (np.where(inside, abs(a) ** 2 * kz, 0.0)).sum() * step * step
    flux = (np.where(alive, abs(a) ** 2 * kz, 0.0)).sum() * step * step
    m = target_q.imag * k  # |B|² = exp(-uᵀ (k Im q_t) u) in direction-cosine units
    target_norm = math.pi / math.sqrt(np.linalg.det(m))
    if arriving <= 0:
        raise DomainError('no ray reaches the Target plane')
    keep = alive.reshape(-1)
    return {'amplitude': (a * b.conj() * weight).reshape(-1)[keep], 'phase': (-k * w).reshape(-1)[keep],
            'hits': [{key: value[keep] for key, value in hit.items()} for hit in ray['hits']],
            'norm': arriving * target_norm / (step * step) ** 2, 'clipped_power_fraction': float(1 - flux / launched),
            'folded_power_fraction': fold,
            'grid': grid, 'max_direction_cosine': float(limit)}


def overlap(*args, grid=GRID):
    """Non-paraxial η, clipped power fraction and the mapped region, for one grid size."""
    f = field(*args, grid=grid)
    eta = abs((f['amplitude'] * np.exp(1j * f['phase'])).sum()) ** 2 / f['norm']
    return {'eta': float(eta), 'clipped_power_fraction': f['clipped_power_fraction'], 'grid': grid,
            'max_direction_cosine': f['max_direction_cosine'], 'folded_power_fraction': f['folded_power_fraction']}


def _vertex(element):
    return element[1] if isinstance(element[0], str) else element[0]


def _powered(element):
    if isinstance(element[0], str):   # refracting surface: curvature or aspheric terms
        return element[3] != 0 or any(a != 0 for a in element[5])
    return element[4] != 0 or element[5] != 0 or any(c != 0 for _, _, c in element[8])


def debye_domain(source_q, source_position, target_q, target_position, elements):
    """P12: distance of the first and last powered reflector from the Source and Target waists, in Rayleigh ranges
    (smallest principal axis), as (ratio, side); None when no side applies.

    Only reflectors count. The measured failure (docs/VALIDATION.md, P12) is a reflector with the paraxial curvature
    near a waist, where the ray check is far too low. Lenses are designed by ray fits from the Port point and keep
    their own validated rules (P7a: ray vs field at 6 z_R 1.0000 vs 0.99998, at 2 z_R 1.000 vs 0.980; `direct`
    FAR_ZONE; close lenses use the field check). A side whose first powered element is a lens re-images the waist,
    so that side is not tested here."""
    powered = [i for i, e in enumerate(elements) if _powered(e)]
    reflectors = [i for i in powered if not isinstance(elements[i][0], str)]
    if not reflectors:
        return None
    points = [np.asarray(source_position, float), *(np.asarray(_vertex(e), float) for e in elements),
              np.asarray(target_position, float)]
    hops = [float(np.linalg.norm(b - a)) for a, b in zip(points[:-1], points[1:])]
    sides = []
    if powered[0] == reflectors[0]:
        sides.append((source_q, sum(hops[:reflectors[0] + 1]), 'Source'))
    if powered[-1] == reflectors[-1]:
        sides.append((target_q, sum(hops[reflectors[-1] + 1:]), 'Target'))
    out = []
    for q, along, side in sides:
        for value in np.linalg.eigvals(np.asarray(q, complex)):
            # Source: q = z from the waist at the Port; Target: the arriving q at the Port (z past its waist)
            gap = along + value.real if side == 'Source' else along - value.real
            out.append((abs(gap) / max(value.imag, 1e-30), side))
    return min(out) if out else None


def check(source_q, source_basis, source_position, source_direction, target_q, target_basis, target_position,
          target_direction, mirrors, k, half_angle, domain_test=True):
    """η at GRID and 2·GRID−1 points per axis; converged when two successive grids agree to 1e-4.

    Strongly varying phase (large corrections, several aspheric lenses and reflectors) gets up to two more
    doublings (513², then 1025²; P5: the 1025² step settles five-element relays whose 257²→513² change is just
    above the limit). The limit itself is unchanged.
    """
    args = (source_q, source_basis, source_position, source_direction, target_q, target_basis, target_position,
            target_direction, mirrors, k, half_angle)
    domain = debye_domain(source_q, source_position, target_q, target_position, mirrors) if domain_test else None
    if domain is not None and domain[0] < DEBYE_MIN_RAYLEIGH:
        return {'status': 'Outside domain', 'rayleigh_distance': domain[0], 'near_waist': domain[1],
                'reason': (f'a powered element is {domain[0]:.1f} Rayleigh ranges from the {domain[1]} waist '
                           f'(< {DEBYE_MIN_RAYLEIGH:g}): the ray (Debye) check needs the waists far from curved '
                           'elements; the paraxial η stands'),
                'method': 'domain test before the angular-spectrum ray check (P12)'}
    coarse = overlap(*args, grid=GRID)
    fine = overlap(*args, grid=2 * GRID - 1)
    change = abs(fine['eta'] - coarse['eta'])
    for factor in (4, 8):
        if change <= CONVERGENCE_LIMIT:
            break
        coarse, fine = fine, overlap(*args, grid=factor * (GRID - 1) + 1)
        change = abs(fine['eta'] - coarse['eta'])
    valid = fine['folded_power_fraction'] <= FOLD_LIMIT and fine['eta'] <= 1 + CONVERGENCE_LIMIT
    return {'status': ('Computed' if change <= CONVERGENCE_LIMIT else 'Unconverged') if valid else 'Invalid',
            'folded_power_fraction': fine['folded_power_fraction'],
            'normalized_mode_overlap': fine['eta'], 'grid_change': change,
            'clipped_power_fraction': fine['clipped_power_fraction'], 'max_direction_cosine': fine['max_direction_cosine'],
            'grid': fine['grid'],
            'method': ('scalar angular spectrum of both modes, exact rays through the reflector patches, '
                       f'{fine["grid"]}² directions (convergence vs {coarse["grid"]}²)'),
            'omits': 'aperture-edge diffraction, polarization, Fresnel coefficients, multiple reflections'}


# ---------- adapters for both candidate kinds ----------

def ports_q(ports):
    from .qtensor import port_beam
    qs, a_s = port_beam(ports.source)
    qt, a_t = port_beam(ports.target)
    return np.linalg.inv(qs), a_s, np.linalg.inv(qt), a_t


def half_angle(ports):
    return max(p['divergence_rad'] for port in (ports.source, ports.target) for p in port.mode.parameters())


def check_mirrors(ports, mirrors):
    """mirrors: objects with vertex, normal, curvatures, half_aperture and an `axis` (or the Source sagittal)."""
    q_s, a_s, q_t, a_t = ports_q(ports)
    tuples = [mirror_tuple(m.vertex, m.normal, getattr(m, 'axis', None) or ports.source.sagittal,
                           m.curvatures, m.half_aperture) for m in mirrors]
    k = 2 * math.pi * ports.source.mode.index / ports.source.mode.wavelength
    return check(q_s, a_s, ports.source.position, ports.source.direction, q_t, a_t, ports.target.position,
                 ports.target.direction, tuples, k, half_angle(ports))


def check_candidate(candidate, engine_document):
    """Non-paraxial check of one accepted candidate (separable engine prescription or q-tensor record)."""
    from .external import adapt_external, adapt_ports
    from .qtensor import TensorReflector
    if candidate.get('model') == 'qtensor':
        ports = adapt_ports(engine_document)
        mirrors = [TensorReflector(r['vertex_m'], r['normal'], r['curvatures_per_m'], r['half_aperture_m'],
                                   r['principal_axes'][1]) for r in candidate['prescription']['reflectors']]
    else:
        design = adapt_external(candidate['prescription'])
        ports, mirrors = design, design.reflectors
    return check_mirrors(ports, mirrors)


def point_mirrors(ports, point):
    """Reflector tuples for a screened search.Point (separable curvature pairs or q-tensor reflectors)."""
    vertices, normals, _, curvatures = point.prescription
    out = []
    for j in (0, 1):
        item = curvatures[j]
        if hasattr(item, 'curvatures'):
            out.append(mirror_tuple(item.vertex, item.normal, item.axis, item.curvatures, item.half_aperture))
        else:  # separable pair (κ_t, κ_s); apertures are not part of the screened point, so none are applied
            out.append(mirror_tuple(vertices[j], normals[j], ports.source.sagittal, item, (1.0, 1.0)))
    return out


def screen(ports, points):
    """Coarse non-paraxial η for up to SCREEN_POINTS feasible geometries (evenly thinned), best first."""
    q_s, a_s, q_t, a_t = ports_q(ports)
    k = 2 * math.pi * ports.source.mode.index / ports.source.mode.wavelength
    angle = half_angle(ports)
    chosen = points[::max(1, math.ceil(len(points) / SCREEN_POINTS))]
    ranked = []
    for point in chosen:
        try:
            mirrors = point_mirrors(ports, point)
            domain = debye_domain(q_s, ports.source.position, q_t, ports.target.position, mirrors)
            if domain is not None and domain[0] < DEBYE_MIN_RAYLEIGH:
                continue   # P12: outside the ray (Debye) picture, not ranked by it
            eta = overlap(q_s, a_s, ports.source.position, ports.source.direction, q_t, a_t, ports.target.position,
                          ports.target.direction, mirrors, k, angle, grid=SCREEN_GRID)['eta']
        except (DomainError, ValueError, FloatingPointError, np.linalg.LinAlgError):
            continue
        if math.isfinite(eta):
            point.metrics['nonparaxial_overlap_screen'] = eta
            ranked.append(point)
    return sorted(ranked, key=lambda p: -p.metrics['nonparaxial_overlap_screen'])


_GUARD_ERRORS = (DomainError, ValueError, ArithmeticError, np.linalg.LinAlgError)


def _guard_case(ports, constraints, prescription, k):
    """One guard-study geometry: its apertured mirrors if it clears the space checks, else None (or the error)."""
    from . import qtensor
    from .search import CLEARANCE_TAIL_FACTOR, constraint_violation
    vertices, _, lengths, mirrors = prescription
    try:
        run = qtensor.chain(ports, mirrors, lengths, k)
        mirrors = qtensor.with_apertures(mirrors, run['footprints'], CLEARANCE_TAIL_FACTOR)
        if qtensor.obstruction(ports, vertices, lengths, mirrors, run, k) or constraint_violation(ports, constraints, vertices, mirrors):
            return None
    except _GUARD_ERRORS:
        return None
    return mirrors


def _guard_cases(ports, constraints, prescriptions, k):
    return [_guard_case(ports, constraints, p, k) for p in prescriptions]


def _guard_check(ports, mirrors):
    try:
        return check_mirrors(ports, mirrors)
    except _GUARD_ERRORS:
        return None


def _guard_row(point, lengths, result):
    return {'a_mm': point.a * 1e3, 'c_mm': point.c * 1e3, 'total_path_mm': sum(lengths) * 1e3,
            'max_3w_footprint_curvature': point.metrics['max_footprint_slope'],
            'max_divergence_rad': point.metrics['max_divergence_rad'],
            'incidence_deg': point.metrics['incidence_deg'], 'paraxial_overlap': point.metrics['normalized_mode_overlap'],
            'nonparaxial_overlap': result.get('normalized_mode_overlap'), 'nonparaxial_status': result['status'],
            'clipped_power_fraction': result.get('clipped_power_fraction')}


def guard_study(engine_document, constraints, cases=4):
    """Ports beyond the paraxial divergence guard: how far off is the best paraxial two-reflector design?

    The frozen guards stay in force, so nothing here is a candidate. Exact-q geometries are screened with
    the guards switched off (space constraints and reflector clearance still apply); the ones closest to
    the 3w·|κ| guard are evaluated with the non-paraxial check. Apertures are the 1e-6 power-tail
    radius (2.63 w) rather than the 4 w prescription, so the study asks for the smallest clear patch.
    The result is evidence for a decision (another family, or a reviewed guard change), not a design.
    """
    from . import parallel, qtensor
    from .external import adapt_ports
    from .geometry import norm, sub
    from .search import grid_values
    ports = adapt_ports(engine_document)
    lam_n = ports.source.mode.wavelength / (math.pi * ports.source.mode.index)
    k = 2 / lam_n
    scale = norm(sub(ports.target.position, ports.source.position))
    pool = []
    for a in grid_values(scale):
        for c in grid_values(scale):
            for point in qtensor.evaluate_point(ports, constraints, a, c, lam_n):
                if point.metrics and (point.status == 'ok' or (point.status == 'domain' and point.prescription)):
                    pool.append(point)
    pool.sort(key=lambda p: p.metrics['max_footprint_slope'])
    chosen, rows = [], []

    def near(point):
        return any(abs(math.log(point.a / q.a)) < 0.2 and abs(math.log(point.c / q.c)) < 0.2 for q in chosen)
    # P11: the clearance checks of the next points run in worker processes (chunks of points per job), then the
    # non-paraxial checks of the points the walk will most likely accept; the walk itself takes the points in pool
    # order exactly as one point at a time would (chosen only grows, so a skipped point stays skipped)
    n = parallel.workers() if parallel.active() else 1
    chunk = 1 if n <= 1 else 48
    i = 0
    while i < len(pool) and len(chosen) < cases:
        batch = []
        while i < len(pool) and len(batch) < chunk * n:
            if not near(pool[i]):
                batch.append(pool[i])
            i += 1
        parts = [batch[j:j + chunk] for j in range(0, len(batch), chunk)]
        clear = [m for part in parallel.pmap(_guard_cases, [(ports, constraints, [p.prescription for p in part], k)
                                                             for part in parts]) for m in part]
        likely, tentative = [], list(chosen)
        for point, mirrors in zip(batch, clear):
            if len(chosen) + len(likely) >= cases:
                break
            if mirrors is not None and not any(abs(math.log(point.a / q.a)) < 0.2 and abs(math.log(point.c / q.c)) < 0.2
                                               for q in tentative):
                likely.append(point)
                tentative.append(point)
        checks = dict(zip((id(p) for p in likely),
                          parallel.pmap(_guard_check, [(ports, clear[batch.index(p)]) for p in likely])))
        for point, mirrors in zip(batch, clear):
            if len(chosen) >= cases:
                break
            if mirrors is None or near(point):
                continue
            result = checks[id(point)] if id(point) in checks else _guard_check(ports, mirrors)
            if result is None:
                continue
            rows.append(_guard_row(point, point.prescription[2], result))
            chosen.append(point)
    if not rows:
        return {'status': 'Uncomputed', 'reason': 'no exact-q geometry clears the space constraints', 'cases': [],
                'message': ('Port 발산각이 Guard(0.1 rad)를 넘어 후보는 내지 않았습니다. Guard를 끈 근축 Exact 설계도 '
                            'Port 뒤 공간·반사면 가림 같은 공간 조건을 통과하지 못해 비근축 검산을 하지 않았습니다. '
                            '두 반사면 Family 밖(렌즈·고차 곡면, P4)의 문제입니다.')}
    best = max(r['nonparaxial_overlap'] for r in rows)
    return {'status': 'Study', 'cases': rows,
            'summary': {'cases': len(rows), 'best_nonparaxial_overlap': best,
                        'source_divergence_rad': max(p['divergence_rad'] for p in ports.source.mode.parameters()),
                        'target_divergence_rad': max(p['divergence_rad'] for p in ports.target.mode.parameters())},
            'meaning': ('Exact-q two-reflector geometries outside the frozen paraxial guards, evaluated with the '
                        'non-paraxial scalar check (apertures 2.63 w). Not candidates; evidence for the next decision.'),
            'message': (f'Port 발산각이 Guard(0.1 rad)를 넘어 후보는 내지 않았습니다. 대신 Guard를 끈 근축 Exact 설계 중 '
                        f'3w·|κ|가 가장 작은 {len(rows)}개를 비근축 Scalar로 검산했습니다: 최고 η {best:.3f}. '
                        + ('두 반사면(국소 이차곡면) Family로는 이 Mode 쌍을 근축 예측만큼 결합할 수 없습니다. '
                           '렌즈·고차 곡면 Family(P4)가 필요합니다.' if best < 0.9 else
                           '비근축 검산 결과가 좋아 Guard 재검토 근거가 될 수 있습니다(Guard 변경은 사용자 승인 사항).'))}
