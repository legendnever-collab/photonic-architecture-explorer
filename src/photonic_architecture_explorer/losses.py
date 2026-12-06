"""P9: loss budget and Total Coupling along the chief ray of a designed candidate.

The mode overlap η (Gaussian, near-field or non-paraxial, as used to rank the candidates) is the coupling of the
beam shapes. Total Coupling multiplies it with what the surfaces and media do to the power, followed along the chief
ray of the candidate's scene path:

* refraction at every interface (index change between path segments): plane-wave Fresnel power transmission for s
  and p at the local incidence angle; an AR-coated interface leaves a residual reflectance R_ar (assumed, user input);
* reflection at every mirror: Fresnel reflection of a metal from its complex index (Johnson & Christy 1972 Au, Ag;
  Rakić 1995 Al; tables CC0 from refractiveindex.info), total internal reflection when the mirror sits in the block
  beyond the critical angle, or an ideal mirror;
* Port facets (optional): the fibre end face (SMF-28 n_eff 1.4677 at 1310 nm, Corning) into the Port medium;
* bulk absorption: a user-given attenuation [dB/mm] per medium class (default 0: no public data is assumed);
* polarization: 3D polarization ray tracing (Chipman's P matrices) with complex amplitude coefficients, so a
  non-planar fold mixes s and p as it does physically; Total Coupling is given for the input E along the Source
  Port's sagittal axis, along its tangential axis and their average (unpolarized), with the PDL.

Items in the breakdown use each interface's s/p-averaged transmission (an incoherent product); the totals per
polarization come from the polarization ray trace. Multiple reflections, coating dispersion, scattering and the
change of the Fresnel coefficients across the beam (plane-wave values on the chief ray) are not modelled.
"""

from __future__ import annotations

import cmath
import math

import numpy as np

AR_REFLECTANCE = 0.0025          # residual reflectance of an AR coating per surface (assumed)
SMF_FACET_INDEX = 1.4677         # SMF-28 effective group index at 1310 nm (Corning SMF-28 datasheet), used for the facet
# (wavelength µm, n, k); public-domain tables (refractiveindex.info, CC0)
METALS = {
    'gold': ('Johnson & Christy, Phys. Rev. B 6, 4370 (1972)',
             [(0.984, 0.22, 6.35), (1.088, 0.27, 7.15), (1.216, 0.35, 8.145), (1.393, 0.43, 9.519),
              (1.61, 0.56, 11.21), (1.937, 0.92, 13.78)]),
    'silver': ('Johnson & Christy, Phys. Rev. B 6, 4370 (1972)',
               [(0.984, 0.04, 6.992), (1.088, 0.04, 7.795), (1.216, 0.09, 8.828), (1.393, 0.13, 10.1),
                (1.61, 0.15, 11.85), (1.937, 0.24, 14.08)]),
    'aluminum': ('Rakić, Appl. Opt. 34, 4755 (1995)',
                 [(0.9686, 1.4867, 9.0655), (0.9999, 1.4359, 9.4939), (1.0332, 1.3998, 9.8914), (1.1271, 1.3281, 10.969),
                  (1.2399, 1.3157, 12.245), (1.3776, 1.3899, 13.784), (1.5498, 1.5782, 15.656), (1.7712, 1.9205, 17.991),
                  (2.0664, 2.4738, 20.982)]),
}
MIRRORS = ('gold', 'silver', 'aluminum', 'ideal', 'tir')
COATINGS = ('uncoated', 'ar')
DEFAULTS = {'lens_coating': 'uncoated', 'block_coating': 'uncoated', 'mirror': 'gold', 'ar_reflectance': AR_REFLECTANCE,
            'port_facets': 'fibre', 'absorption_db_per_mm': {}}


class LossError(ValueError):
    pass


def metal_index(name, wavelength):
    source, rows = METALS[name]
    lam = wavelength * 1e6
    if not rows[0][0] <= lam <= rows[-1][0]:
        raise LossError(f'{name}: no optical constants at {lam:.3f} µm (table {rows[0][0]}–{rows[-1][0]} µm)')
    w = [r[0] for r in rows]
    return complex(float(np.interp(lam, w, [r[1] for r in rows])), float(np.interp(lam, w, [r[2] for r in rows]))), source


def fresnel(n1, n2, cos_i):
    """Amplitude coefficients (r_s, r_p, t_s, t_p) and power transmittances (T_s, T_p) for a plane wave from n1 into
    n2 (complex n2 allowed); r_p with the convention r_p = (n2 cos_i − n1 cos_t)/(n2 cos_i + n1 cos_t)."""
    sin_i2 = 1 - cos_i * cos_i
    cos_t = cmath.sqrt(1 - (n1 / n2) ** 2 * sin_i2)
    if cos_t.imag < 0:
        cos_t = -cos_t
    rs = (n1 * cos_i - n2 * cos_t) / (n1 * cos_i + n2 * cos_t)
    rp = (n2 * cos_i - n1 * cos_t) / (n2 * cos_i + n1 * cos_t)
    ts = 2 * n1 * cos_i / (n1 * cos_i + n2 * cos_t)
    tp = 2 * n1 * cos_i / (n2 * cos_i + n1 * cos_t)
    real = abs(complex(n2).imag) < 1e-15 and abs(cos_t.imag) < 1e-12
    scale = (complex(n2) * cos_t).real / (n1 * cos_i) if real else 0.0
    return rs, rp, ts, tp, scale * abs(ts) ** 2, scale * abs(tp) ** 2


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _s_axis(d_in, normal, fallback):
    s = np.cross(d_in, normal)
    if np.linalg.norm(s) < 1e-9:  # normal incidence: any transverse axis (s and p coefficients are equal)
        s = np.cross(d_in, fallback)
        if np.linalg.norm(s) < 1e-9:
            s = np.cross(d_in, [1.0, 0.0, 0.0] if abs(d_in[0]) < 0.9 else [0.0, 1.0, 0.0])
    return _unit(s)


def p_matrix(d_in, d_out, s, a_s, a_p):
    """Chipman's polarization ray-tracing matrix of one interface: s → a_s·s, p_in → a_p·p_out, k_in → k_out."""
    p_in, p_out = np.cross(d_in, s), np.cross(d_out, s)
    return a_s * np.outer(s, s) + a_p * np.outer(p_out, p_in) + np.outer(d_out, d_in)


def _segment_index(seg, ambient, relay):
    if seg.get('index'):
        return float(seg['index'])
    if seg.get('relative_index'):
        return float(seg['relative_index']) * relay
    return {'ambient': ambient, 'block': None}.get(seg.get('medium'), None) or relay


def _class(seg):
    m = seg.get('medium')
    return 'lens' if m == 'lens' else 'block' if m == 'block' else 'ambient' if m == 'ambient' else 'relay'


def walk(scene, ambient, relay, block_index, wavelength, options, port_indices=(None, None)):
    """Interfaces along the chief ray: [{'kind', 'class', 'n1', 'n2', 'incidence_deg', 'T_s', 'T_p', 'detail'}] and
    the polarization matrix of the whole path."""
    opts = {**DEFAULTS, **(options or {})}
    segments = scene['path']['segments']
    if not segments:
        return [], np.eye(3), None, None
    mirrors = scene.get('mirrors') or []
    events, P = [], np.eye(3)
    first_d = _unit(segments[0]['direction'])
    s_ref = _unit(segments[0].get('s_axis') or [0, 1, 0])
    t_ref = _unit(np.cross(s_ref, first_d))

    def add(kind, cls, n1, n2, d_in, d_out, normal, a_s, a_p, T_s, T_p, detail):
        nonlocal P
        s = _s_axis(d_in, normal, s_ref)
        P = p_matrix(d_in, d_out, s, a_s, a_p) @ P
        cos_i = abs(float(np.dot(d_in, normal)))
        events.append({'kind': kind, 'class': cls, 'n1': n1, 'n2': n2, 'incidence_deg': math.degrees(math.acos(min(1, cos_i))),
                       'T_s': T_s, 'T_p': T_p, 'T_mean': 0.5 * (T_s + T_p), 'detail': detail})

    def refraction(cls, n1, n2, d_in, d_out, normal, coated, detail):
        cos_i = abs(float(np.dot(d_in, normal)))
        rs, rp, ts, tp, T_s, T_p = fresnel(n1, n2, cos_i)
        if coated:
            T_s = T_p = 1 - opts['ar_reflectance']
            detail += f', AR R {opts["ar_reflectance"] * 100:.2g} %'
        add('refraction', cls, n1, n2, d_in, d_out, normal, math.sqrt(max(T_s, 0)), math.sqrt(max(T_p, 0)), T_s, T_p, detail)

    # Port facets (normal incidence): the Source fibre end face into the first segment's medium
    if port_indices[0] is not None:
        seg = segments[0]
        n_port, d = _segment_index(seg, ambient, relay), _unit(seg['direction'])
        if abs(port_indices[0] - n_port) > 1e-9:
            refraction('port_facet', port_indices[0], n_port, d, d, d, False,
                       f'source Port 끝면 n {port_indices[0]:.4f} → {n_port:.4f}')
    for k, (a, b) in enumerate(zip(segments[:-1], segments[1:])):
        d_in, d_out = _unit(a['direction']), _unit(b['direction'])
        n1, n2 = _segment_index(a, ambient, relay), _segment_index(b, ambient, relay)
        point = np.asarray(a['end_mm'], float)
        mirror = next((m for m in mirrors if np.linalg.norm(np.asarray(m['vertex_mm'], float) - point) < 1e-6), None)
        if mirror is not None or (float(np.dot(d_in, d_out)) < 1 - 1e-9 and abs(n1 - n2) < 1e-9):
            normal = _unit(d_in - d_out)
            cos_i = abs(float(np.dot(d_in, normal)))
            kind = opts['mirror']
            in_block = block_index is not None and abs(n1 - block_index) < 1e-9 and abs(block_index - ambient) > 1e-9
            tir = (mirror or {}).get('tir_possible') or (in_block and math.sqrt(max(0, 1 - cos_i ** 2)) > ambient / n1)
            if kind == 'tir' or (tir and in_block and kind != 'ideal'):
                if not tir:
                    raise LossError(f'mirror {(mirror or {}).get("id", k)}: below the critical angle, TIR is not possible')
                rs, rp, *_ = fresnel(n1, ambient, cos_i)
                add('mirror', 'mirror', n1, n1, d_in, d_out, normal, rs, rp, 1.0, 1.0, f'TIR (n {n1:.4f} → {ambient:.4f})')
            elif kind == 'ideal':
                add('mirror', 'mirror', n1, n1, d_in, d_out, normal, -1.0, 1.0, 1.0, 1.0, 'ideal mirror')
            else:
                nm, source = metal_index(kind, wavelength)
                rs, rp, *_ = fresnel(n1, nm, cos_i)
                add('mirror', 'mirror', n1, n1, d_in, d_out, normal, rs, rp, abs(rs) ** 2, abs(rp) ** 2,
                    f'{kind} n {nm.real:.3f}+{nm.imag:.3f}i ({source})')
            continue
        if abs(n1 - n2) < 1e-9:
            continue
        normal = _unit(n1 * d_in - n2 * d_out) if np.linalg.norm(n1 * d_in - n2 * d_out) > 1e-12 else d_in
        if float(np.dot(normal, d_in)) < 0:
            normal = -normal
        classes = {_class(a), _class(b)}
        cls = 'lens' if 'lens' in classes else 'block'   # any other index step is a face of a glass/medium block
        coated = opts['lens_coating' if cls == 'lens' else 'block_coating'] == 'ar'
        refraction(cls, n1, n2, d_in, d_out, normal, coated, f'n {n1:.4f} → {n2:.4f}')
    if port_indices[1] is not None:
        seg = segments[-1]
        n_port, d = _segment_index(seg, ambient, relay), _unit(seg['direction'])
        if abs(n_port - port_indices[1]) > 1e-9:
            refraction('port_facet', n_port, port_indices[1], d, d, d, False,
                       f'target Port 끝면 n {n_port:.4f} → {port_indices[1]:.4f}')
    # absorption: dB/mm per medium class over the chief-ray length
    absorption = opts.get('absorption_db_per_mm') or {}
    for seg in segments:
        a = absorption.get(_class(seg))
        if a:
            T = 10 ** (-a * seg['length_mm'] / 10)
            events.append({'kind': 'absorption', 'class': _class(seg), 'T_s': T, 'T_p': T, 'T_mean': T,
                           'detail': f'{a:g} dB/mm × {seg["length_mm"]:.3f} mm'})
            P = P * math.sqrt(T)
    return events, P, (first_d, s_ref, t_ref), _unit(segments[-1]['direction'])


def _db(t):
    return -10 * math.log10(max(t, 1e-300))


def budget(candidate, document, relay, block_index, eta_mode, port_fields=None):
    """Loss budget of one candidate. `relay`: index of the medium of the relay (ambient or block)."""
    from .design_document import is_fiber_port
    opts = {**DEFAULTS, **(document.get('losses') or {})}
    ambient = document['ambient_index']
    wavelength = document['wavelength_nm'] * 1e-9
    facets = opts.get('port_facets', 'fibre')
    indices = []
    for name in ('source', 'target'):
        port = document['ports'][name]
        if isinstance(facets, dict):
            indices.append(facets.get(name))
        elif facets == 'fibre' and is_fiber_port(port):
            indices.append(SMF_FACET_INDEX)
        else:
            indices.append(None)
    try:
        events, P, (d0, s0, t0), d_end = walk(candidate['scene'], ambient, relay, block_index, wavelength, opts, tuple(indices))
    except LossError as exc:
        return {'status': 'Uncomputed', 'reason': str(exc)}
    except (KeyError, TypeError, ValueError) as exc:
        return {'status': 'Uncomputed', 'reason': f'scene path: {exc}'}
    groups = {}
    for e in events:
        key = {'refraction': f'fresnel_{e["class"]}', 'mirror': 'mirrors', 'absorption': 'absorption'}.get(e['kind'], e['kind'])
        if e['kind'] == 'refraction' and e['class'] == 'port_facet':
            key = 'port_facets'
        groups.setdefault(key, []).append(e)
    items = [{'item': 'mode', 'db': _db(eta_mode), 'count': None, 'detail': 'Mode Overlap η (설계 순위에 쓴 값)'}]
    for key in ('port_facets', 'fresnel_lens', 'fresnel_block', 'mirrors', 'absorption'):
        if key in groups:
            T = math.prod(e['T_mean'] for e in groups[key])
            items.append({'item': key, 'db': _db(T), 'count': len(groups[key]),
                          'detail': '; '.join(e['detail'] for e in groups[key][:6]) + ('; …' if len(groups[key]) > 6 else '')})
    # P10: a sampled-field or grating Port couples through its best-overlap Gaussian; the rest of its field is lost
    content = 1.0
    for name, rec in (port_fields or {}).items():
        content *= rec['content']
        items.append({'item': 'field_content', 'db': rec['content_db'], 'count': 1,
                      'detail': f'{name} Port {"Grating" if rec["kind"] == "grating" else "Sampled Field"}의 Gaussian 성분 '
                                f'{rec["content"] * 100:.2f} %'})
    # P12: loss inside a Port (Edge coupler / taper transition, entered from literature or measurement). The engine
    # treats the Port mode at the facet as given, so this transition is not computed. Per-axis values follow the
    # Source input axis and the corresponding Target axis (no polarization rotation assumed for this item).
    internal = {'s_axis': 1.0, 't_axis': 1.0}
    for name, rec in (opts.get('port_internal') or {}).items():
        db_s = rec.get('db_s', rec.get('db'))
        db_t = rec.get('db_t', rec.get('db'))
        internal['s_axis'] *= 10 ** (-db_s / 10)
        internal['t_axis'] *= 10 ** (-db_t / 10)
        what = rec.get('label') or ('Edge coupler·Taper 전이' if not is_fiber_port(document['ports'][name]) else 'Port 내부')
        value = f'{db_s:.3g} dB' if db_s == db_t else f'E ∥ s {db_s:.3g} dB, E ∥ t {db_t:.3g} dB'
        items.append({'item': 'port_internal', 'db': -10 * math.log10(0.5 * (10 ** (-db_s / 10) + 10 ** (-db_t / 10))),
                      'count': 1, 'port': name,
                      'detail': f'{name} Port {what} {value} (입력값, 출처: {rec.get("source") or "미기재"})'})
    # polarization: input E along the Source sagittal / tangential axis, through the whole path
    M = np.stack([P @ s0, P @ t0], axis=1)                  # 3 × 2 (columns: output for unit s, t input)
    H = M.conj().T @ M
    T_s, T_t = float(H[0, 0].real), float(H[1, 1].real)
    D = np.diag([math.sqrt(internal['s_axis']), math.sqrt(internal['t_axis'])])   # per-axis Port-internal loss
    eig = np.linalg.eigvalsh(D @ H @ D)
    pdl = 10 * math.log10(eig[-1] / eig[0]) if eig[0] > 0 else None
    T_s, T_t = T_s * internal['s_axis'], T_t * internal['t_axis']
    t_avg = 0.5 * (T_s + T_t)
    total = {'s_axis': eta_mode * T_s * content, 't_axis': eta_mode * T_t * content, 'average': eta_mode * t_avg * content}
    # output polarization against the Target Port axes (s input): fraction of power that stays along the Target's
    # corresponding axis — a non-planar fold rotates the polarization
    s_target = np.asarray(document['ports']['target'].get('sagittal_axis') or
                          candidate['scene']['path']['segments'][-1].get('s_axis') or s0, float)
    s_out_axis = _unit(s_target - (s_target @ d_end) * d_end)
    t_out_axis = _unit(np.cross(s_out_axis, d_end))
    e_s = M[:, 0]
    keep = abs(np.vdot(s_out_axis, e_s)) ** 2 / max(np.vdot(e_s, e_s).real, 1e-300)
    e_t = M[:, 1]
    keep_t = abs(np.vdot(t_out_axis, e_t)) ** 2 / max(np.vdot(e_t, e_t).real, 1e-300)
    return {'status': 'Computed', 'eta_mode': eta_mode, 'items': items, 'field_content': content,
            'interfaces': [{k: v for k, v in e.items()} for e in events],
            'transmission': {'s_axis': T_s, 't_axis': T_t, 'average': t_avg},
            'total_coupling': total, 'total_db': {k: _db(v) for k, v in total.items()},
            'pdl_db': pdl, 'polarization_kept': {'s_axis': float(keep), 't_axis': float(keep_t)},
            'options': {**{k: opts[k] for k in ('lens_coating', 'block_coating', 'mirror', 'ar_reflectance', 'port_facets')},
                        **({'port_internal': opts['port_internal']} if opts.get('port_internal') else {})},
            'meaning': ('Total Coupling = mode η × power transmission along the chief ray (plane-wave Fresnel at every '
                        'interface, mirror reflectance, Port facets, absorption) × entered Port-internal losses (P12), per '
                        'input polarization. Items use '
                        's/p-averaged values; totals use the polarization ray trace. Multiple reflections, coatings '
                        'other than a flat residual R, scattering and angular spread over the beam are not modelled.')}
