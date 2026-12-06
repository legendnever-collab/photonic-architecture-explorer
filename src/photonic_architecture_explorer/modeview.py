"""P12: how the mode changes along a candidate, and why the coupling ends where it does.

From the candidate's paraxial beam samples (1/e² radius and wavefront curvature per principal axis) this builds
the stations a reader follows: the Source Port mode, the beam just before and just after every optical element
(reflector, lens face, medium boundary), the beam arriving at the Target and the Target Port's own mode. At the
Target it splits the paraxial overlap of the arriving beam with the Target mode into a size part and a wavefront
(curvature) part, per axis:

    η_axis = 2 / √((w₁/w₂ + w₂/w₁)² + (k w₁ w₂ ΔC / 2)²),   η_size,axis = 2 / (w₁/w₂ + w₂/w₁),

and η ≈ η_t · η_s (separable estimate; it ignores axis rotation and offsets, which the engine's η includes). The
final η (field, physical-optics or ray check) and the loss budget come from the candidate. The Korean summary is
the explanation shown in the Workspace and in the report.
"""

import math

import numpy as np


def _mfd(radius_um):
    return 2 * radius_um


def _overlap(w1, w2, c1, c2, k):
    size = 2 / (w1 / w2 + w2 / w1)
    if c1 is None or c2 is None:
        return size, None, None
    full = 2 / math.sqrt((w1 / w2 + w2 / w1) ** 2 + (k * w1 * w2 * (c1 - c2) / 2) ** 2)
    return size, full / size, full


def _db(eta):
    return abs(-10 * math.log10(max(eta, 1e-300))) + 0.0 if eta is not None else None


def _element_names(scene):
    """Boundary points between path segments → a name for the element there."""
    names = []
    segments = scene['path']['segments']
    objects = []
    for m in scene.get('mirrors') or []:
        objects.append((np.asarray(m['vertex_mm'], float), f"{m.get('id', 'M')} 반사면", 'mirror'))
    for lens in scene.get('lenses') or []:
        lid = lens.get('id', 'L')
        if lens.get('curved_vertex_mm') is not None:
            objects.append((np.asarray(lens['curved_vertex_mm'], float), f'{lid} Lens 곡면', 'lens'))
        if lens.get('flat_vertex_mm') is not None:
            objects.append((np.asarray(lens['flat_vertex_mm'], float), f'{lid} Lens 평면', 'lens'))
    for j in range(len(segments) - 1):
        point = np.asarray(segments[j]['end_mm'], float)
        near = min(objects, key=lambda o: float(np.linalg.norm(o[0] - point)), default=None)
        if near is not None and np.linalg.norm(near[0] - point) < 2e-3:   # within 2 µm
            names.append((near[1], near[2]))
            continue
        a, b = segments[j].get('medium'), segments[j + 1].get('medium')
        if a != b and 'lens' in (a, b):
            names.append(('Lens 면', 'lens'))
        elif a != b:
            names.append(('매질 경계(Glass 면)', 'interface'))
        else:
            names.append((f'요소 {j + 1}', 'element'))
    return names


def trace(candidate, source_port, target_port, final_eta=None, final_method=None, arrival_index=None):
    """Mode stations, the arriving-vs-Target decomposition and a Korean summary for one candidate (scene needed)."""
    scene = candidate.get('scene')
    if not scene or not (scene.get('beam') or {}).get('samples'):
        return None
    samples = scene['beam']['samples']
    by_segment = {}
    for s in samples:
        by_segment.setdefault(s['segment'], []).append(s)

    def station(label, kind, s):
        curv = s.get('curvature_ts_per_m')
        return {'label': label, 'kind': kind, 'distance_mm': s['distance_mm'],
                'radius_ts_um': [s['radius_t_um'], s['radius_s_um']],
                'mfd_ts_um': [_mfd(s['radius_t_um']), _mfd(s['radius_s_um'])],
                'curvature_ts_per_m': curv, 'medium': s.get('medium')}

    stations = [station('Source Port 모드', 'source', samples[0])]
    names = _element_names(scene)
    for j, (name, kind) in enumerate(names):
        before, after = by_segment.get(j), by_segment.get(j + 1)
        if before:
            stations.append(station(f'{name} 직전', kind, before[-1]))
        if after:
            stations.append(station(f'{name} 직후', kind, after[0]))
    arrival = station('Target 직전(도착 Beam)', 'arrival', samples[-1])
    stations.append(arrival)

    # k in the medium where the beam arrives (a Target inside a block: the native Port record carries the ambient index)
    lam = target_port.mode.wavelength
    n = arrival_index if arrival_index is not None else target_port.mode.index
    k = 2 * math.pi * n / lam
    params = target_port.mode.parameters()
    target = {'label': 'Target Port 모드', 'kind': 'target',
              'radius_ts_um': [p['radius_m'] * 1e6 for p in params],
              'mfd_ts_um': [2 * p['radius_m'] * 1e6 for p in params],
              'curvature_ts_per_m': [p['curvature_per_m'] for p in params]}
    axes = []
    for i, axis in enumerate(('t', 's')):
        w1, w2 = arrival['radius_ts_um'][i] * 1e-6, target['radius_ts_um'][i] * 1e-6
        c1 = arrival['curvature_ts_per_m'][i] if arrival['curvature_ts_per_m'] else None
        c2 = target['curvature_ts_per_m'][i]
        size, curvature, full = _overlap(w1, w2, c1, c2, k)
        axes.append({'axis': axis, 'size_factor': size, 'curvature_factor': curvature, 'eta': full,
                     'arrival_mfd_um': 2 * w1 * 1e6, 'target_mfd_um': 2 * w2 * 1e6,
                     'arrival_curvature_per_m': c1, 'target_curvature_per_m': c2})
    size_eta = axes[0]['size_factor'] * axes[1]['size_factor']
    curv_eta = (axes[0]['curvature_factor'] * axes[1]['curvature_factor']
                if None not in (axes[0]['curvature_factor'], axes[1]['curvature_factor']) else None)
    estimate = size_eta * curv_eta if curv_eta is not None else None
    paraxial = candidate['metrics'].get('normalized_mode_overlap')
    lb = candidate.get('loss_budget') or {}
    total_db = (lb.get('total_db') or {}).get('average') if lb.get('status') == 'Computed' else None
    decomposition = {'size_eta': size_eta, 'curvature_eta': curv_eta, 'separable_estimate': estimate,
                     'paraxial_eta': paraxial, 'final_eta': final_eta, 'final_method': final_method,
                     'total_db': total_db, 'axes': axes}
    return {'stations': stations, 'target': target, 'decomposition': decomposition,
            'summary_ko': summary(stations, target, decomposition, lb),
            'definition': ('paraxial 1/e² radius and wavefront curvature per principal axis (t in the folding plane, '
                           's normal to it) along the chief ray; the decomposition is a separable Gaussian estimate')}


def _curv_text(c):
    if c is None:
        return '곡률 정보 없음'
    if abs(c) < 1e-3:
        return '평면 파면(허리 위치)'
    r = 1 / c
    return f"{'발산' if c > 0 else '수렴'} 파면, 곡률 반경 {abs(r) * 1e3:.3g} mm"


ITEM_KO = {'fresnel_lens': 'Lens Fresnel', 'fresnel_block': 'Glass·Block 면 Fresnel', 'port_facets': 'Port 끝면',
           'mirrors': '반사면', 'absorption': '흡수', 'field_content': 'Field의 Gaussian 성분', 'polarization': '편광'}


def summary(stations, target, d, lb):
    lines = []
    src = stations[0]
    lines.append(f"Source Port 모드: MFD {src['mfd_ts_um'][0]:.2f} × {src['mfd_ts_um'][1]:.2f} µm(t × s), "
                 f"{_curv_text((src['curvature_ts_per_m'] or [None])[0])}.")
    for a, b in zip(stations[1:-1:2], stations[2:-1:2]):
        if not a['label'].endswith('직전') or not b['label'].endswith('직후'):
            continue
        name = a['label'][:-3]
        ca = (a['curvature_ts_per_m'] or [None, None])
        cb = (b['curvature_ts_per_m'] or [None, None])
        change = ''
        if ca[0] is not None and cb[0] is not None:
            change = f" 파면은 {_curv_text(ca[0])} → {_curv_text(cb[0])}(t축)로 바뀝니다."
        lines.append(f"{name}: 만나기 직전 Beam MFD {a['mfd_ts_um'][0]:.1f} × {a['mfd_ts_um'][1]:.1f} µm, "
                     f"지난 직후 {b['mfd_ts_um'][0]:.1f} × {b['mfd_ts_um'][1]:.1f} µm.{change}")
    arr = stations[-1]
    lines.append(f"Target 직전 도착 Beam: MFD {arr['mfd_ts_um'][0]:.2f} × {arr['mfd_ts_um'][1]:.2f} µm, "
                 f"{_curv_text((arr['curvature_ts_per_m'] or [None])[0])}. Target Port 모드: MFD "
                 f"{target['mfd_ts_um'][0]:.2f} × {target['mfd_ts_um'][1]:.2f} µm, {_curv_text(target['curvature_ts_per_m'][0])}.")
    size = d['size_eta']
    text = f"크기 일치로 정해지는 η {size:.4f}({_db(size):.3f} dB)"
    if d['curvature_eta'] is not None:
        text += (f", 파면 곡률 일치 η {d['curvature_eta']:.4f}({_db(d['curvature_eta']):.3f} dB) → 두 축 Gaussian 추정 "
                 f"η {d['separable_estimate']:.4f}")
    if d['paraxial_eta'] is not None:
        text += f" (엔진 근축 η {d['paraxial_eta']:.4f}, 축 회전·위치 어긋남 포함)"
    lines.append(text + '.')
    worse = sorted(d['axes'], key=lambda a: a['eta'] if a['eta'] is not None else a['size_factor'])[0]
    if size < 0.999 or (d['curvature_eta'] is not None and d['curvature_eta'] < 0.999):
        main = '크기' if (d['curvature_eta'] is None or size <= d['curvature_eta']) else '파면 곡률'
        etas = [a['eta'] if a['eta'] is not None else a['size_factor'] for a in d['axes']]
        where = ('두 축이 비슷합니다' if abs(etas[0] - etas[1]) < 1e-3 else f"{worse['axis']}축이 더 나쁩니다")
        lines.append(f"손실의 주원인은 {main} 불일치이며, {where}"
                     f"(도착 MFD {worse['arrival_mfd_um']:.2f} µm 대 Target {worse['target_mfd_um']:.2f} µm).")
    else:
        lines.append('도착 Beam이 Target 모드와 크기·곡률 모두 거의 같습니다(근축 관점의 손실 없음).')
    if d['final_eta'] is not None and d['paraxial_eta'] is not None:
        gap = _db(d['final_eta']) - _db(d['paraxial_eta'])
        lines.append(f"최종 Mode η {d['final_eta']:.4f}({_db(d['final_eta']):.3f} dB, {d['final_method'] or '검산'}): "
                     + ('근축과 거의 같습니다.' if abs(gap) < 0.01 else
                        f"근축보다 {gap:+.3f} dB. 차이는 근축 모델이 보지 못하는 수차·근접장 효과입니다."))
    if lb.get('status') == 'Computed':
        items = [i for i in lb.get('items', []) if i['item'] != 'mode' and i['db'] > 0.005]
        parts = ', '.join(f"{ITEM_KO.get(i['item'], i['item'])} {i['db']:.3f} dB" for i in items)
        lines.append(f"Total Coupling {lb['total_db']['average']:.3f} dB = Mode " +
                     (f"+ {parts}" if parts else '(다른 손실 무시할 수준)') + '.')
    return lines
