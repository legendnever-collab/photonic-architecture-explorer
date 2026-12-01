"""P8: array position errors (Monte Carlo) for a coaxial close-lens array.

Every channel of a close-lens array has the same optics, so the nominal η is the same; what differs between channels
and between assemblies is where the parts actually sit. The errors are drawn per trial:

* per channel (independent): the Source channel core position (fibre core concentricity and V-groove position),
  the position of the channel's lens in each lens array, the Target channel (waveguide) position — all lateral;
* per array (shared by all channels of one assembly): a lateral shift and an axial shift of the Source array
  against the lens arrays and the Target, and a rotation of the Source array about the optical axis (a channel at
  radius ρ from the array centre moves by ρ·θ).

Propagation is paraxial: the beam centroid follows the reduced ray matrices of the designed pair (a decentred
element acts on the ray relative to its own axis), the beam parameter q follows the same elements, and the coupling
is the exact overlap of two Gaussians with a lateral offset and a tilt (closed form, each transverse axis). The
nominal near-field η (field check) is scaled by the ratio paraxial η(errors) / paraxial η(nominal).
"""

from __future__ import annotations

import math

import numpy as np

from .gaussian import DomainError

# σ of each error (1σ, Gaussian); values are assumptions unless a source is given
DEFAULTS = {
    'source_channel_um': 0.3,      # fibre core concentricity ≤ 0.6 µm (ITU-T G.652, max) and V-groove position
    'lens_channel_um': 0.1,        # lithographic lens array placement (assumed)
    'target_channel_um': 0.05,     # PIC waveguide lithography (assumed)
    'array_shift_um': 0.5,         # active-alignment residual of the Source array (assumed)
    'array_axial_um': 1.0,         # axial residual of the Source array (assumed)
    'array_rotation_mrad': 0.2,    # roll of the Source array about the optical axis (assumed)
    'trials': 2000,
}
SOURCES = {
    'source_channel_um': ('assumed', 'ITU-T G.652: core concentricity error ≤ 0.6 µm (maximum); V-groove position '
                                     'not from a public specification'),
    'lens_channel_um': ('assumed', ''), 'target_channel_um': ('assumed', ''), 'array_shift_um': ('assumed', ''),
    'array_axial_um': ('assumed', ''), 'array_rotation_mrad': ('assumed', ''), 'trials': ('setting', ''),
}
SEED = 20261201


def overlap_1d(q1, q2, k, offset, tilt):
    """|∫ u1 u2*|² / (∫|u1|² ∫|u2|²) for u1 = exp(−ik(x − Δ)²/(2q1) − ikθx), u2 = exp(−ikx²/(2q2)) (e^{−ikz};
    physical q, k = 2πn/λ). Arrays allowed for Δ, θ (and q1)."""
    A1 = 0.5j * k / np.asarray(q1)
    A2 = 0.5j * k / complex(q2)
    a = A1 + np.conj(A2)
    b = 2 * A1 * offset - 1j * k * tilt
    c = -A1 * offset ** 2
    # ∫ exp(−a x² + b x + c) dx = √(π/a) exp(b²/4a + c); the norms are √(π/(2 Re A))
    log_mag = np.real(b * b / (4 * a) + c)
    return 2 * np.sqrt(A1.real * A2.real) / np.abs(a) * np.exp(2 * log_mag)


def _ray(elements, groups, decentre, y, u, n, z_start, z_end):
    """Reduced ray (y, u = nθ) from z_start to z_end through [(z, n1, n2, c)] and GRIN tuples; `groups[i]` names the
    decentre (index into `decentre`, or None) of element i. Vectorised over the leading axes of y, u, decentre."""
    z = z_start
    for e, g in zip(elements, groups):
        if e[0] < z_start - 1e-15 or e[0] > z_end:
            continue
        y = y + (e[0] - z) / n * u
        z = e[0]
        d = 0.0 if g is None else decentre[g]
        if e[1] == 'grin':
            _, _, n0, gg, length = e
            c, s = math.cos(gg * length), math.sin(gg * length)
            r = y - d
            y, u = d + c * r + s / (n0 * gg) * u, -n0 * gg * s * r + c * u
            n, z = n0, e[0] + length
        else:
            _, n1, n2, c = e
            u = u - (n2 - n1) * c * (y - d)
            n = n2
    y = y + (z_end - z) / n * u
    return y, u, n


def study(lay, src, tgt, trim, offsets, eta_nominal, errors=None, contributions=True):
    """Monte Carlo of the array position errors. `offsets`: Source-side channel offsets (m, world). `contributions`:
    also the extra loss with each error alone (the budget's largest term)."""
    from . import closelens as cl
    sigma = {**DEFAULTS, **(errors or {})}
    trials = int(sigma['trials'])
    rng = np.random.default_rng(SEED)
    par, _ = cl.assemble(lay, src, tgt, trim)
    ps, _ = src.apply(trim[0])
    pt, _ = tgt.apply(trim[1])
    mirrored = cl._mirror_paraxial(pt, lay.length)
    def side(e):
        if any(e == x for x in ps):
            return 0
        if any(e == x for x in mirrored):
            return 1
        return None
    groups = [side(e) for e in par]
    q_s = cl._port_q(lay.q_source, lay.n_source, src.n_port)
    q_t = cl._port_q(lay.q_target, lay.n_target, tgt.n_port)
    q_end0, n_end = cl.trace(q_s, src.n_port, par, lay.length)
    k = 2 * math.pi * n_end / lay.wavelength
    eta_p0 = cl.overlap_axes(q_end0, q_t, lay.wavelength, n_end)
    first = min(e[0] for e in par) if par else lay.length
    # channel coordinates in the (t, s) transverse frame
    xy = np.array([[float(o @ lay.t_axis), float(o @ lay.s_axis)] for o in offsets])     # (N, 2)
    N = len(xy)
    um = 1e-6
    e_src = rng.normal(0, sigma['source_channel_um'] * um, (trials, N, 2))
    e_la = rng.normal(0, sigma['lens_channel_um'] * um, (trials, N, 2))
    e_lb = rng.normal(0, sigma['lens_channel_um'] * um, (trials, N, 2))
    e_tgt = rng.normal(0, sigma['target_channel_um'] * um, (trials, N, 2))
    shift = rng.normal(0, sigma['array_shift_um'] * um, (trials, 1, 2))
    axial = rng.normal(0, sigma['array_axial_um'] * um, trials)
    roll = rng.normal(0, sigma['array_rotation_mrad'] * 1e-3, (trials, 1))
    rolled = np.stack([-xy[None, :, 1] * roll, xy[None, :, 0] * roll], axis=-1)       # ρ·θ, perpendicular to ρ
    y0 = e_src + shift + rolled
    decentre = np.stack([e_la, e_lb])                                                  # (2, T, N, 2)
    # the axial shift changes q at the Target (nonlinear): one trace per trial, centroids from a nearly linear map
    axial = np.clip(axial, -0.9 * first, 0.9 * first)
    eta = np.empty((trials, N))
    for t in range(trials):
        q_end, _ = cl.trace(q_s, src.n_port, par, lay.length, z_start=-axial[t])
        y, u, _ = _ray(par, groups, decentre[:, t], y0[t], np.zeros((N, 2)), src.n_port, -axial[t], lay.length)
        offset = y - e_tgt[t]
        tilt = u / n_end
        eta[t] = overlap_1d(q_end[0], q_t[0], k, offset[:, 0], tilt[:, 0]) * \
            overlap_1d(q_end[1], q_t[1], k, offset[:, 1], tilt[:, 1])
    if not np.isfinite(eta).all():
        raise DomainError('array tolerance: non-finite overlap')
    eta_total = eta_nominal * eta / eta_p0
    loss = -10 * np.log10(np.maximum(eta_total, 1e-300))
    worst = loss.max(axis=1)
    nominal_db = -10 * math.log10(eta_nominal)
    per_channel = [{'channel': j + 1, 'mean_db': float(loss[:, j].mean()), 'p90_db': float(np.percentile(loss[:, j], 90))}
                   for j in range(N)]
    alone = []
    if contributions:
        for key in DEFAULTS:
            if key == 'trials' or not sigma[key]:
                continue
            only = {k: 0.0 for k in DEFAULTS if k != 'trials'}
            only.update({key: sigma[key], 'trials': trials})
            r = study(lay, src, tgt, trim, offsets, eta_nominal, only, contributions=False)
            alone.append({'error': key, 'sigma': sigma[key], 'worst_p90_extra_db': r['extra_loss_db']['worst_p90'],
                          'all_p90_extra_db': r['extra_loss_db']['all_p90']})
        alone.sort(key=lambda x: -x['worst_p90_extra_db'])
    return {'status': 'Computed', 'trials': trials, 'seed': SEED, 'channels': N,
            'sigma': {key: sigma[key] for key in DEFAULTS if key != 'trials'},
            'provenance': {key: {'kind': v[0], 'source': v[1]} for key, v in SOURCES.items()},
            'nominal_loss_db': nominal_db,
            'worst_channel_loss_db': {'p50': float(np.percentile(worst, 50)), 'p90': float(np.percentile(worst, 90)),
                                      'p99': float(np.percentile(worst, 99))},
            'all_channels_loss_db': {'p50': float(np.percentile(loss, 50)), 'p90': float(np.percentile(loss, 90))},
            'extra_loss_db': {'worst_p90': float(np.percentile(worst, 90) - nominal_db),
                              'all_p90': float(np.percentile(loss, 90) - nominal_db)},
            'yield_worst_extra': {'0.5_db': float(np.mean(worst - nominal_db <= 0.5)),
                                  '1_db': float(np.mean(worst - nominal_db <= 1.0))},
            'per_channel': per_channel, 'contributions': alone,
            'meaning': ('Monte Carlo of channel and array position errors (σ above, Gaussian). Paraxial centroid and '
                        'beam propagation through the designed pair; exact Gaussian overlap with offset and tilt; '
                        'scaled to the nominal near-field η. Polarisation, Fresnel losses and lens shape errors are '
                        'not included.')}
