"""Pure functions behind the JSON API. No HTTP here, so tests call them directly.

`preview` draws Ports before any design. `design` runs the P2 continuous generator
(`search.design_continuous`) on the converted Design Document; every candidate it returns
was accepted by the unchanged external Adapter. The result `pae.result/1` adds drawable
geometry, the explored (a, c) map and plain next-step guidance.
"""

import math
from dataclasses import replace

import numpy as np

from . import alignment
from . import lens as lens_module
from .freeform import surface_violation

from .design import review_snapshot
from .design_document import (DocumentError, document_sha256, search_constraints, to_engine_problem,
                              validate_document)
from .external import InputIssue, adapt_ports
from .gaussian import DomainError
from .media import tir_possible
from .mode_match import arrived_mode
from .scene import candidate_scene, extend_with_crossing, ports_scene
from .search import APERTURE_FACTOR, OBJECTIVES, design_continuous
from .solver import MAX_DIVERGENCE, MAX_FOOTPRINT_SLOPE

RESULT_SCHEMA = 'pae.result/1'
STATUS_KEYS = ('input_contract', 'geometry', 'model_domain', 'gaussian_mode_matching',
               'package_feasibility', 'physical_losses', 'fabrication', 'actual_applicability')
UNCOMPUTED = ['Total Coupling (interfaces, coatings, polarization, diffraction)',
              'Vector / non-paraxial field validation',
              'Assembly tolerance distribution and yield',
              'Full package clearance beyond declared boxes (supports, bodies, finite beam)',
              'Patentability']


def _invalid(document, issues):
    return {'schema': RESULT_SCHEMA, 'status': 'Invalid', 'reason': '입력 문서에 오류가 있습니다',
            'issues': issues, 'document_sha256': document_sha256(document) if isinstance(document, dict) else None,
            'ports': None, 'candidates': [], 'guidance': []}


def port_guidance(scene, ambient_index):
    """Divergence θ = λ/(π n w0): the same waist passes the guard in a medium with n ≥ n_now·θ/θ_max."""
    out = []
    for port in scene['ports']:
        guard = port['divergence_guard']
        if guard['status'] != 'Fail':
            continue
        required_index = ambient_index * guard['max_divergence_rad'] / MAX_DIVERGENCE
        out.append({'kind': 'port_divergence', 'port': port['name'], 'phase': 'P3·P4',
                    'values': {'max_divergence_rad': guard['max_divergence_rad'], 'limit_rad': guard['limit_rad'],
                               'min_waist_mfd_um': guard['min_waist_mfd_um'], 'required_index': required_index},
                    'message': f"{port['name']} Mode 발산각 {guard['max_divergence_rad']:.3f} rad > {guard['limit_rad']} rad. "
                               f"현재 매질에서는 Waist MFD가 {guard['min_waist_mfd_um']:.2f} µm 이상이어야 합니다. 같은 Mode를 "
                               f"굴절률 n ≥ {required_index:.2f}인 매질 안에서 다루거나(P3), Lens로 Mode를 키우는 Family(P4)가 필요합니다."})
    return out


def whatif(document):
    """P4b: for a Glass problem, the smallest single change of an assumed placement that gives candidates (opt-in)."""
    from . import whatif as whatif_module
    issues = validate_document(document)
    if issues:
        return _invalid(document, issues)
    try:
        study = whatif_module.study(document)
    except (InputIssue, DomainError) as exc:
        return _invalid(document, [{'path': getattr(exc, 'path', '$'), 'message': getattr(exc, 'reason', str(exc))}])
    return {'schema': 'pae.whatif/1', 'status': 'Computed' if study else 'Uncomputed',
            'document_sha256': document_sha256(document), 'whatif': study}


def preview(document):
    """Port geometry and per-Port guards only; never generates or ranks candidates."""
    issues = validate_document(document)
    if issues:
        return _invalid(document, issues)
    try:
        problem = to_engine_problem(document)
        scene = native_ports_scene(document, problem)
    except (InputIssue, DomainError) as exc:
        return _invalid(document, [{'path': getattr(exc, 'path', '$'), 'message': getattr(exc, 'reason', str(exc))}])
    return {'schema': RESULT_SCHEMA, 'status': 'Preview', 'document_sha256': document_sha256(document),
            'ports': scene, 'crossing': crossing_record(problem), 'candidates': [],
            'guidance': port_guidance(scene, document['ambient_index'])}


def native_ports_scene(document, problem):
    """Each Port drawn and guarded in its own medium (ambient or block)."""
    ambient = ports_scene(problem['ambient_engine'])
    if problem['medium'] == 'ambient':
        return ambient
    block = ports_scene(problem['engine'])
    ports = []
    for item_a, item_b in zip(ambient['ports'], block['ports']):
        native = document['ports'][item_a['name']].get('medium', 'ambient')
        ports.append({**(item_b if native == 'block' else item_a), 'medium': native})
    return {'frame_id': ambient['frame_id'], 'ports': ports, 'equivalent_in_block': block['ports']}


def crossing_record(problem):
    crossing = problem['crossing']
    if crossing is None:
        return None
    return {'side': crossing.side, 'surface_point_mm': [v * 1e3 for v in crossing.point],
            'ambient_length_mm': crossing.ambient_length * 1e3, 'incidence_deg': crossing.incidence_deg,
            'refraction_deg': crossing.refraction_deg, 'q_scale_ts': list(crossing.q_scale),
            'fresnel_transmission_uncoated': {'s': crossing.transmission[0], 'p': crossing.transmission[1],
                                              'mean': crossing.transmission[2]},
            'meaning': 'Plane-wave Fresnel transmission of an uncoated surface; information only, not Total Coupling'}


def _candidate(rank, candidate, problem=None, ambient_ports=None):
    evaluation, ranking = candidate['evaluation'], candidate['ranking']
    scene = candidate.get('scene') or candidate_scene(candidate['prescription'])  # q-tensor candidates carry their scene
    crossing = problem['crossing'] if problem else None
    if crossing is not None:
        original = getattr(ambient_ports, crossing.side)
        arrival = None
        if crossing.side == 'target':
            relay_target = adapt_ports(problem['engine']).target
            arrival = arrived_mode(evaluation, relay_target.mode).q
        extend_with_crossing(scene, crossing, original, arrival)
    corrected = candidate.get('freeform') or {}
    if corrected.get('reflectors'):  # P4: draw the corrected surface (13 × 13, same grid as the quadric patch)
        from .freeform import surface_points
        for mirror, record in zip(scene['mirrors'], corrected['reflectors']):
            poly = tuple((t['u_power'], t['v_power'], t['coefficient_si']) for t in record['terms'])
            grid = surface_points(np.array(mirror['vertex_mm']) * 1e-3, mirror['normal'], mirror['t_axis'], mirror['s_axis'],
                                  mirror['curvature_ts_per_m'], [a * 1e-3 for a in mirror['half_aperture_ts_mm']], poly,
                                  n=len(mirror['surface_grid_mm']))
            mirror['surface_grid_corrected_mm'] = (grid * 1e3).tolist()
            mirror['max_sag_change_um'] = record['max_sag_change_um']
    if problem and problem['medium'] == 'block':
        for mirror in scene['mirrors']:
            mirror['tir_possible'] = tir_possible(problem['block'].index, problem['ambient_index'], mirror['incidence_deg'])
    matching = evaluation['gaussian_mode_matching']
    roles = candidate.get('roles') or [candidate.get('recommendation_role')]
    return {
        'id': candidate['id'],
        'rank': rank,
        'role': roles[0],
        'roles': roles,
        'role_labels': [OBJECTIVES.get(r, (None, None, r))[2] for r in roles],
        'family': candidate.get('family', 'exact'),
        'model': candidate.get('model', 'separable'),
        'ray_transfer_check': evaluation.get('ray_transfer_check'),
        'nonparaxial_check': candidate.get('nonparaxial_check'),
        'freeform': candidate.get('freeform'),
        'parameters_mm': {k[:-2]: v * 1e3 for k, v in candidate.get('parameters', {}).items() if k.endswith('_m')},
        'metrics': {
            'total_path_mm': scene['path']['total_length_mm'],
            'ambient_path_mm': sum(seg['length_mm'] for seg in scene['path']['segments'] if seg.get('medium') == 'ambient'),
            'normalized_mode_overlap': matching.get('normalized_mode_overlap'),
            'nonparaxial_overlap': (candidate.get('nonparaxial_check') or {}).get('normalized_mode_overlap'),
            'corrected_nonparaxial_overlap': (candidate.get('freeform') or {}).get('normalized_mode_overlap'),
            'mode_mismatch_db': matching.get('mismatch_db'),
            'max_projected_beam_radius_um': ranking['max_projected_radius_m'] * 1e6,
            'max_3w_footprint_curvature': ranking['max_3w_footprint_curvature'],
            'footprint_curvature_limit': MAX_FOOTPRINT_SLOPE,
            'max_abs_curvature_per_m': ranking.get('max_abs_curvature_per_m'),
            'worst_pose_mismatch_db': candidate.get('worst_pose_mismatch_db'),
            'incidence_deg': [m['incidence_deg'] for m in scene['mirrors']],
            'radius_of_curvature_ts_mm': [m['radius_of_curvature_ts_mm'] for m in scene['mirrors']],
        },
        'status': {key: evaluation[key]['status'] for key in STATUS_KEYS if key in evaluation},
        'scene': scene,
    }


def design_guidance(report, ports, ambient_index, medium='ambient', lens_review=None):
    out = port_guidance(ports, ambient_index) if ports else []
    search = report.get('search', {})
    counts = search.get('screening_counts', {})
    if report.get('model') == 'qtensor':
        out.append({'kind': 'qtensor', 'phase': 'P3',
                    'message': '두 Port가 한 평면에 있지 않거나 축이 돌아가 있어, 반사마다 Beam 축이 회전하는 일반 비점수차 '
                               'q-tensor 모델(2×2 복소 q)로 계산했습니다. 반사면 곡률 축은 Port 축과 다르며, 후보마다 실제 '
                               '곡면을 지나는 광선으로 만든 4×4 Ray-transfer 행렬로 따로 검산합니다.'})
    closest = search.get('closest_exact')
    if closest and report.get('candidates'):
        out.append({'kind': 'exact_outside_guard', 'phase': 'P3',
                    'values': {**closest, 'a_mm': closest['a_m'] * 1e3, 'c_mm': closest['c_m'] * 1e3},
                    'message': f"Exact-q 해는 있지만 가장 여유 있는 배치도 3w·|κ| = {closest['max_footprint_slope']:.4f} > "
                               f"{closest['limit']}입니다. Guard 안에서 Overlap을 최대로 한 Near-match 후보(η < 1)를 표시합니다. "
                               + ("Glass 두께·도파로 깊이·수평 거리를 바꾸면 반사면을 둘 공간이 달라집니다. 렌즈 Family는 P4입니다."
                                  if medium == 'block' else
                                  "Glass 매질 안 배치(P3)는 발산각을 줄여 Exact 해를 Guard 안으로 들일 수 있습니다.")})
    constrained = {k.split(': ', 1)[1]: v for k, v in counts.items() if k.startswith('constraint:')}
    if constrained:
        out.append({'kind': 'constraints', 'values': constrained,
                    'message': f'탐색한 {search.get("grid_points", 0)}개 배치 중 {sum(constrained.values())}개가 '
                               + ('Port 뒤 공간·Glass 영역·Envelope·Keep-out 등' if medium == 'block' else 'Port 뒤 공간·Envelope·Keep-out 등')
                               + ' 공간 제약으로 제외됐습니다.'})
    region = {k: v for k, v in constrained.items() if 'block' in k}
    if medium == 'block' and region and report.get('status') == 'Fail':
        out.append({'kind': 'block_region', 'values': region,
                    'message': f'{sum(region.values())}개 배치에서 반사면 Patch(Beam 반경의 {APERTURE_FACTOR:g}배 투영 Aperture)가 '
                               'Glass 상면이나 하면을 벗어났습니다. 두 반사면은 모두 Glass 안에 있어야 합니다. '
                               '도파로가 얕으면 Target 축 위의 반사면이 상면을 뚫고 나오므로, 매립 깊이나 Glass 두께를 늘리거나 '
                               'Edge(측면) 배치와 비교하세요.'})
    values = [c['nonparaxial_check']['normalized_mode_overlap'] for c in report.get('candidates', [])
              if (c.get('nonparaxial_check') or {}).get('status') == 'Computed']
    if values:
        paraxial = [c['evaluation']['gaussian_mode_matching']['normalized_mode_overlap'] for c in report['candidates']]
        low = min(values) < min(paraxial) - 0.01
        out.append({'kind': 'nonparaxial', 'phase': 'P3', 'level': 'warning' if max(values) < 0.95 else 'info',
                    'values': {'nonparaxial_min': min(values), 'nonparaxial_max': max(values)},
                    'message': f'비근축 Scalar 검산 η는 {min(values):.3f}~{max(values):.3f}입니다(근축 η {min(paraxial):.3f}~{max(paraxial):.3f}). '
                               + ('차이는 반사면을 국소 이차곡면으로 처방해서 생기는 3차 이상 수차(경사 입사의 Coma 등)와 근축 전파 오차입니다. '
                                  '두 반사면이 같은 방향으로 꺾는 배치에서는 Coma가 더해지고, 반대로 꺾는 Z형 배치에서는 상쇄됩니다. '
                                  '근축 η만으로 판단하지 말고 비근축 η와 보정 곡면 결과를 함께 보세요.' if low else
                                  '근축 결과와 차이가 작아 이 후보들에서는 근축 모델이 맞습니다.')})
    corrected = [c['freeform']['normalized_mode_overlap'] for c in report.get('candidates', [])
                 if (c.get('freeform') or {}).get('status') == 'Computed' and not c['freeform'].get('constraint')]
    if corrected:
        out.append({'kind': 'freeform', 'phase': 'P4', 'level': 'info',
                    'values': {'corrected_min': min(corrected), 'corrected_max': max(corrected)},
                    'message': f'3·4차 Sag 보정(Coma 보정 곡면)을 더하면 비근축 η가 {min(corrected):.3f}~{max(corrected):.3f}가 됩니다. '
                               '꼭짓점·법선·곡률(근축 설계)은 그대로이고, 보정량은 후보 상세의 반사면별 최대 Sag 변화로 확인합니다. '
                               '보정 곡면은 3D에 그려지고 결과 JSON에 계수가 있습니다.'})
    study = report.get('nonparaxial_study')
    if study:
        out.append({'kind': 'nonparaxial_study', 'phase': 'P3', 'level': 'info', 'values': study.get('summary'),
                    'message': study.get('message', '')})
    if lens_review:
        values = [c['metrics']['nonparaxial_overlap'] for c in lens_review['candidates'] if c.get('accepted')]
        out.append({'kind': 'lens_review', 'phase': 'P4', 'level': 'info',
                    'values': {'count': len(values), 'eta_min': min(values) if values else None,
                               'eta_max': max(values) if values else None},
                    'message': (f'Micro-lens + 두 반사면 Family 후보 {len(values)}개를 Computed로 채택했습니다: 비근축 η {min(values):.3f}~{max(values):.3f}. '
                                'Lens가 Port Mode를 Guard 안으로 키운 뒤 Relay를 설계하고, Lens·반사면 전체의 비근축 η(수렴, ≥ '
                                f'{lens_module.LENS_ACCEPT_ETA})와 Lens 몸체 제약으로 채택합니다. 표의 η는 등가 Port 사이 근축 값이므로 비근축 η 열을 보세요.'
                                if values else 'Micro-lens + 두 반사면 Family도 비근축 확인을 통과한 후보가 없습니다. '
                                + ' '.join(lens_reason_label(r) for r in sorted(set(lens_review.get('fail_reasons', []))))[:400])})
    if report.get('status') == 'Fail' and search.get('status') == 'Completed':
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:3]
        out.append({'kind': 'no_candidate', 'phase': 'P4',
                    'message': 'Lens 없는 두 반사면 Family 안에서 Guard와 제약을 모두 만족하는 배치가 없습니다(물리적 불가능의 증명은 아님). '
                               '주요 사유: ' + ', '.join(f'{k} ({v})' for k, v in top)})
    return out


COMPARE_GUARD = 0.02         # 'compare' mode: a lens on every Port whose divergence exceeds this
FAMILY_ETA_MARGIN = 0.01     # selection: the simpler Family wins unless the other is better by more than this


def _final_eta(c):
    m = c['metrics']
    for key in ('corrected_nonparaxial_overlap', 'nonparaxial_overlap', 'normalized_mode_overlap'):
        if m.get(key) is not None:
            return m[key]
    return None


def _alignment_summary(candidates):
    """Best (over a Family's candidates) passive 1 dB yield and active-alignment 90th-percentile loss."""
    studies = [c.get('alignment') for c in candidates if (c.get('alignment') or {}).get('passive')]
    active = [s['best_compensator'] for s in studies if s.get('best_compensator')]
    return {'passive_yield_1db': max((s['passive']['yield_1db'] for s in studies), default=None),
            'active_p90_db': min((a['p90_db'] for a in active), default=None)}


REASON_KO = (  # common Family failure reasons, in the order they are matched
    ('pitch limit', '근접 Lens: pitch가 정한 Lens 크기로는 평행광이 Port 사이 거리를 가지 못함(물리 한계)'),
    ('best wave-check', '근접 Lens: 근접장 검산 η가 채택 기준 0.95 미만'),
    ('no close lens fits', '근접 Lens: Port 앞에 들어갈 Lens 형태가 없음(크기·두께·공간)'),
    ('outside the cavity', '근접 Lens가 Cavity 밖으로 나감'),
    ('substrate', '근접 Lens가 기판 두께(1T) 밖으로 나감'),
    ('parallel', '두 Port 축이 평행해 꺾을 점이 없음'),
    ('skew', '두 Port 축이 서로 만나지 않음(어긋남)'),
    ('meet behind', '두 축이 Port 뒤에서 만남'),
    ('footprint/curvature', '반사면 곡률 Guard(3w·|κ| ≤ 0.15)를 넘음'),
    ('divergence', 'Port 발산각이 근축 Guard(0.1 rad)를 넘음'),
    ('no lens pair fits', 'Lens 두 개가 들어갈 거리가 부족함(Port에서 Rayleigh 거리 10배 + 두께)'),
    ('free-space overlap', '자유 전파만으로는 Overlap이 너무 낮음'),
    ('Body', 'Port 몸체(Fiber·칩, Lens 포함)와 반사면 또는 Beam이 겹침 — Port 간격이 Lens·반사면 크기에 비해 좁음'),
    ('body', 'Port 몸체(Fiber·칩, Lens 포함)와 반사면 또는 Beam이 겹침 — Port 간격이 Lens·반사면 크기에 비해 좁음'),
    ('incidence', '입사각 한계(70°)를 넘음'),
    ('clips a reflector', '다른 구간의 Beam이 반사면에 걸림'),
    ('three-reflector', '격자 안에서 반사면 3개 정해를 찾지 못함'),
    ('non-paraxial check', '비근축 검산(η ≥ 0.95)을 통과하지 못함'),
    ('No valid two-reflector', '반사면 2개 정해·Near-match가 Guard와 제약 안에 없음'),
)


def _reason_ko(reason):
    reason = reason or ''
    for part in (reason.split('most rejected:')[-1], reason):  # the dominant rejection first, then the whole text
        for key, text in REASON_KO:
            if key in part:
                return text
    return reason or '사유 없음'


def topology_guidance(families, status):
    """P4c: one line per structure tried, so a weak result says which structures were tried and why each fell short."""
    best = max((f.get('best_eta') or 0 for f in families if f.get('status') == 'Computed'), default=0)
    if len(families) < 2 or (status == 'Computed' and best >= lens_module.LENS_ACCEPT_ETA):
        return []

    def line(f):
        if f.get('status') == 'Computed':
            return f"{f['label']}: 최고 η {f.get('best_eta') or 0:.3f}(Near-match)"
        return f"{f['label']}: {_reason_ko(f.get('reason'))}"
    return [{'kind': 'topology', 'phase': 'P4c', 'level': 'warn', 'values': {'families': [f['key'] for f in families]},
             'message': '시도한 구조와 결과 — ' + ' / '.join(line(f) for f in families)
             + '. Port 간격을 넓히거나 방향을 바꾸거나, Port 몸체·Envelope 제약을 확인하세요.'}]


def _native_block_scenes(records, problem):
    """P12: a Family designed on the in-block equivalent Ports gets the ambient segment to the real Port and the
    TIR flag of each reflector (as the two-reflector records in _candidate)."""
    crossing = problem['crossing']
    original = getattr(adapt_ports(problem['ambient_engine']), crossing.side)
    arrival = adapt_ports(problem['engine']).target.mode.q if crossing.side == 'target' else None
    engine_target = adapt_ports(problem['engine']).target
    lam_n = engine_target.mode.wavelength / engine_target.mode.index
    for record in records:
        last = record['scene']['beam']['samples'][-1]
        if crossing.side == 'target' and last.get('curvature_ts_per_m'):
            # the beam that arrives at the block surface (forward), not the Target mode traced back (mode viewer)
            arrival = tuple(1 / complex(c, -lam_n / (math.pi * (w * 1e-6) ** 2))
                            for c, w in zip(last['curvature_ts_per_m'], (last['radius_t_um'], last['radius_s_um'])))
        extend_with_crossing(record['scene'], crossing, original, arrival)
        for mirror in record['scene']['mirrors']:
            mirror['tir_possible'] = tir_possible(problem['block'].index, problem['ambient_index'], mirror['incidence_deg'])


def extra_families(engine_input, constraints, problem, tolerances=None, need_more=False, document=None):
    """P4c Families with another number of reflectors (0 now; 1 and 3 later), each a dict with the
    accepted candidates (API records), all candidates, the status and the reason. P7a: close lenses for coaxial
    Ports when the document asks for them (a block on the axis, an array pitch, lens limits or a substrate)."""
    from . import closelens, direct, single, three
    out = []
    if document is not None:
        close = closelens.study(document, constraints)
        if close:
            out.append(close)
    study = direct.study(engine_input, constraints, problem, tolerances)
    if study:
        free = study['free']
        out.append({'key': 'direct_free', 'label': '직결(소자 없음)', 'elements': 0, 'status': free['status'],
                    'reason': free.get('reason'), 'accepted': [free['record']] if free.get('record', {}).get('accepted') else [],
                    'candidates': [free['record']] if free.get('record') else []})
        pair = study['pair']
        out.append({'key': 'direct_lens_pair', 'label': '직결 Lens 쌍', 'elements': 2, 'status': pair['status'],
                    'reason': pair.get('reason'), 'accepted': [c for c in pair['candidates'] if c['accepted']],
                    'candidates': pair['candidates']})
        ana = study.get('anamorphic')
        if ana:
            out.append({'key': 'direct_anamorphic', 'label': '직결 Lens 쌍 + Cylindrical 2개', 'elements': 4,
                        'status': ana['status'], 'reason': ana.get('reason'),
                        'accepted': [c for c in ana['candidates'] if c['accepted']], 'candidates': ana['candidates']})
    one = single.study(engine_input, constraints, problem, tolerances)
    if one:
        bare, lensed = one['bare'], one['lensed']
        if problem.get('crossing') is not None:   # P12: draw the ambient segment, mark TIR like the relays
            _native_block_scenes(bare['candidates'], problem)
        out.append({'key': 'single_reflector', 'label': '반사면 1개', 'elements': 1, 'status': bare['status'],
                    'reason': bare.get('reason'), 'accepted': bare['candidates'], 'candidates': bare['candidates']})
        lens_count = max((len(c['scene'].get('lenses', [])) for c in lensed['candidates']), default=2)
        out.append({'key': 'lens_single_reflector', 'label': 'Lens + 반사면 1개', 'elements': 1 + lens_count,
                    'status': lensed['status'], 'reason': lensed.get('reason'),
                    'accepted': [c for c in lensed['candidates'] if c['accepted']], 'candidates': lensed['candidates']})
    if need_more and not any(f['accepted'] for f in out):  # three reflectors only when nothing simpler works
        three_study = three.study(engine_input, constraints, problem, tolerances)
        if three_study:
            bare, lensed = three_study['bare'], three_study['lensed']
            out.append({'key': 'three_reflector', 'label': '반사면 3개(가운데 평면)', 'elements': 3,
                        'status': bare['status'], 'reason': bare.get('reason'),
                        'accepted': bare['candidates'], 'candidates': bare['candidates']})
            if bare['status'] != 'Computed':
                out.append({'key': 'lens_three_reflector', 'label': 'Lens + 반사면 3개', 'elements': 5,
                            'status': lensed['status'], 'reason': lensed.get('reason'),
                            'accepted': [c for c in lensed['candidates'] if c['accepted']],
                            'candidates': lensed['candidates']})
    return out


def _total_score(c):
    """P11 families.rank 'total': Total Coupling of the loss budget (None where no budget was computed)."""
    return c['metrics'].get('total_coupling')   # P12: a candidate without a loss budget does not outrank one with it


def compare_families(report, mirror_candidates, lens_review, lens_mode, extra=(), score=None):
    """One row per Family tried, and the automatic choice: the highest final η (corrected non-paraxial when
    available; the Total Coupling with families.rank 'total'); a Family with fewer elements wins when it is within
    FAMILY_ETA_MARGIN of the best."""
    score = score or _final_eta
    rows = [{'key': 'two_reflector', 'label': '두 반사면', 'elements': 2,
             'status': 'Computed' if mirror_candidates else report['status'], 'count': len(mirror_candidates),
             'reason': report.get('reason'),
             'best_eta': max((score(c) or 0 for c in mirror_candidates), default=None),
             'best_reflector_pose_db': min((c['metrics']['worst_pose_mismatch_db'] for c in mirror_candidates
                                            if c['metrics'].get('worst_pose_mismatch_db') is not None), default=None),
             'lens_decenter_1db_um': None, **_alignment_summary(mirror_candidates)}]
    if lens_review is not None:
        good = [c for c in lens_review.get('candidates', []) if c.get('accepted')]
        tolerances = [l['decenter_1db_um'] for c in good for l in (c.get('lens_pose') or {}).get('lenses', [])
                      if l.get('decenter_1db_um') is not None]
        lens_count = max((len(c['scene'].get('lenses', [])) for c in good), default=0)
        rows.append({'key': 'lens_two_reflector', 'label': 'Micro-lens + 두 반사면', 'elements': 2 + lens_count,
                     'status': 'Computed' if good else (lens_review.get('status') if lens_review.get('status') == 'Uncomputed' else 'Fail'),
                     'count': len(good), 'reason': None if good else '; '.join(sorted(set(lens_review.get('fail_reasons', []))))[:300] or None,
                     'best_eta': max((score(c) or 0 for c in good), default=None),
                     'best_reflector_pose_db': min(((c.get('lens_pose') or {}).get('reflectors_worst_loss_db') for c in good
                                                    if (c.get('lens_pose') or {}).get('reflectors_worst_loss_db') is not None), default=None),
                     'lens_decenter_1db_um': min(tolerances) if tolerances else None, 'mode': lens_mode,
                     **_alignment_summary(good)})
    for f in extra:
        good = f['accepted']
        tolerances = [l['decenter_1db_um'] for c in good for l in (c.get('lens_pose') or {}).get('lenses', [])
                      if l.get('decenter_1db_um') is not None]
        rows.append({'key': f['key'], 'label': f['label'], 'elements': f['elements'],
                     'status': 'Computed' if good else f['status'] if f['status'] == 'Uncomputed' else 'Fail',
                     'count': len(good), 'reason': None if good else f.get('reason'),
                     'best_eta': max((score(c) or 0 for c in good), default=None),
                     'best_reflector_pose_db': None, 'lens_decenter_1db_um': min(tolerances) if tolerances else None,
                     **_alignment_summary(good)})
    computed = [r for r in rows if r['status'] == 'Computed' and r['best_eta'] is not None]
    for r in rows:
        r['selected'], r['why'] = False, None
    if computed:
        best = max(r['best_eta'] for r in computed)
        near = [r for r in computed if r['best_eta'] >= best - FAMILY_ETA_MARGIN]
        pick = min(near, key=lambda r: (r['elements'], -r['best_eta']))
        pick['selected'] = True
        top = '최고 Total Coupling' if score is _total_score else '최고 η'
        pick['why'] = (top if pick['best_eta'] == best else
                       f'{top}와 {FAMILY_ETA_MARGIN} 이내이고 소자 수가 적음') if len(computed) > 1 else '유일하게 계산된 Family'
    return rows


def lens_reason_label(reason):
    import re
    found = re.match(r'Port divergence ([0-9.]+) rad is beyond a single aspheric singlet', reason or '')
    if found:
        return (f'Port 발산각 {found.group(1)} rad는 단일 비구면 Lens 하나로 받을 수 있는 범위를 넘습니다 '
                '(1/e² 각의 1.2배 광선까지 sin 0.85 이하로 꺾어야 함). 두 Lens 구성이 필요합니다.')
    found = re.match(r'lens passes Port rays only to sin ([0-9.]+)', reason or '')
    if found:
        return f'맞춘 Lens가 Port 광선을 sin {found.group(1)}까지만 통과시켜 1/e² 각의 1.2배에 못 미칩니다.'
    return reason or ''


def lens_family_review(engine_input, constraints, problem, ports, guard=0.1, tolerances=None):
    """P4 Lens Family (Micro-lens + two reflectors); candidates are accepted by the non-paraxial rule."""
    if problem['block'] is not None:
        return {'status': 'Uncomputed', 'candidates': [], 'runs': [],
                'meaning': 'Lens Family는 아직 공기(주변 매질) Relay만 다룹니다. Glass Block 문제에는 적용하지 않았습니다.'}
    family = lens_module.lens_family(engine_input, constraints, guard=guard)
    if family is None:
        return None
    real = adapt_ports(engine_input)
    candidates, reasons, runs = [], [], []
    for run in family['runs']:
        runs.append({'theta_out_rad': run['theta_out_rad'], 'status': run['status'], 'reason': run.get('reason'),
                     'lenses': run.get('lenses', []), 'sides': run.get('sides')})
        if run['status'] != 'Computed':
            reasons.append(run.get('reason') or run['status'])
        for row in run['candidates']:
            if 'equivalent_candidate' not in row:
                reasons.append(row.get('reason') or row['status'])
                continue
            record = _candidate(len(candidates) + 1, row['equivalent_candidate'])
            constraint = None
            for lens_object in row['lens_objects']:
                lens_module.extend_scene(record['scene'], lens_object, getattr(real, lens_object.side))
                points = lens_module.body_points(record['scene']['lenses'][-1])
                found = surface_violation(real, constraints, points)
                if found and constraint is None:
                    constraint = found.replace('corrected surface', 'lens body')
            for entry in record['scene']['lenses']:
                blocked = lens_module.obstruction(record['scene'], entry)
                if blocked and constraint is None:
                    constraint = blocked
            check = row['nonparaxial_check']
            record.update({
                'id': 'L-' + row['id'], 'review': True, 'role': 'lens_review', 'roles': ['lens_review'],
                'role_labels': ['Lens Family 검토 후보'], 'family': 'lens_two_reflector', 'review_status': row['status'],
                'theta_out_rad': run['theta_out_rad'], 'lenses': row['lenses'], 'lens_checks': row['lens_checks'],
                'lens_constraint': constraint, 'lens_pose': row.get('pose'),
                'alignment': alignment.study(alignment.lens_system(row['args'], row['lens_objects'], row['mirror_elements']),
                                             tolerances),
                'nonparaxial_check': check, 'fit_history': row['fit_history'],
                'reflector_terms': row['reflector_terms'], 'freeform': None,
            })
            record['metrics'].update({'nonparaxial_overlap': check.get('normalized_mode_overlap'),
                                      'corrected_nonparaxial_overlap': None,
                                      'paraxial_equivalent_overlap': record['metrics']['normalized_mode_overlap']})
            candidates.append(record)
    def accepted(c):
        return (c['review_status'] == 'Computed' and not c['lens_constraint']
                and (c['metrics']['nonparaxial_overlap'] or 0) >= lens_module.LENS_ACCEPT_ETA)
    order = sorted(candidates, key=lambda c: (not accepted(c), -(c['metrics']['nonparaxial_overlap'] or 0)))
    for rank, c in enumerate(order, start=1):
        c['rank'] = rank
        c['accepted'] = accepted(c)
        c['review'] = not c['accepted']
        if c['accepted']:
            c['roles'] = ['lens_best'] if rank == 1 else ['lens_alternative']
            c['role_labels'] = ['Lens Family · 비근축 η 최대'] if rank == 1 else ['Lens Family 대안']
    return {'status': 'Computed' if any(c['accepted'] for c in order) else 'Review', 'sides': family['sides'],
            'runs': runs, 'candidates': order, 'fail_reasons': reasons,
            'accept_rule': {'nonparaxial_status': 'Computed', 'min_nonparaxial_overlap': lens_module.LENS_ACCEPT_ETA,
                            'lens_constraint': None},
            'meaning': family['meaning']}


def _map(search):
    grid = search.get('map')
    if not grid:
        return None
    return {'a_mm': [v * 1e3 for v in grid['a_m']], 'c_mm': [v * 1e3 for v in grid['c_m']],
            'cells': grid['cells'], 'slope_limit': MAX_FOOTPRINT_SLOPE,
            'near_match': [{'a_mm': p['a_m'] * 1e3, 'c_mm': p['c_m'] * 1e3, 'eta': p['eta']} for p in grid['near_match']]}


def design(document):
    from . import fields, progress
    progress.stage('입력 확인')
    issues = fields.validate(document) if isinstance(document, dict) else []
    port_fields = {}
    if not issues:   # P10: sampled-field and grating Ports become their best-overlap Gaussian Ports
        try:
            document, port_fields = fields.resolve(document)
        except (fields.FieldError, KeyError, TypeError, ValueError) as exc:
            issues = [{'path': 'ports', 'message': f'field/grating: {exc}'}]
    issues = issues or validate_document(document)
    if issues:
        return _invalid(document, issues)
    try:
        problem = to_engine_problem(document)
        problem['ambient_index'] = document['ambient_index']
        engine_input = problem['engine']
        ports = native_ports_scene(document, problem)
        constraints = search_constraints(document)
        if problem['block'] is not None:
            constraints = replace(constraints, block=problem['block'],
                                  block_side='inside' if problem['medium'] == 'block' else 'outside')
        ambient_ports = adapt_ports(problem['ambient_engine'])
    except (DocumentError, InputIssue, DomainError) as exc:
        return _invalid(document, [{'path': getattr(exc, 'path', '$'), 'message': getattr(exc, 'reason', str(exc))}])
    progress.stage('반사면 Family 탐색')
    report = design_continuous(engine_input, constraints, extra_roles=array_roles(document, problem['engine']))
    progress.stage('Lens Family 검토')
    if report['status'] == 'Fail' and 'divergence' in (report.get('reason') or ''):
        from .nonparaxial import guard_study
        report['nonparaxial_study'] = guard_study(engine_input, constraints)
    lens_mode = (document.get('families') or {}).get('lens_two_reflector', 'auto')
    lens_review = None
    if lens_mode != 'off' and report['status'] == 'Fail' and 'divergence' in (report.get('reason') or ''):
        lens_review = lens_family_review(engine_input, constraints, problem, ports, tolerances=document.get('tolerances'))
    elif lens_mode == 'compare':  # lenses on every Port that a lens can still expand (θ > COMPARE_GUARD)
        lens_review = lens_family_review(engine_input, constraints, problem, ports, guard=COMPARE_GUARD,
                                         tolerances=document.get('tolerances'))
    if report['candidates'] and report.get('model') != 'qtensor':  # sensitivity/placement studies are separable-engine tools
        report = review_snapshot(report)
    status, reason = report['status'], report.get('reason')
    selected_id = report.get('selected_candidate_id')
    family = report['candidates'][0].get('family') if report['candidates'] else None
    candidates = [_candidate(i + 1, c, problem, ambient_ports) for i, c in enumerate(report['candidates'])]
    tolerances = document.get('tolerances')
    for record, raw in zip(candidates, report['candidates']):
        try:
            record['alignment'] = alignment.study(alignment.mirror_system(raw, problem['engine'], raw.get('freeform')), tolerances)
        except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
            record['alignment'] = {'status': 'Uncomputed', 'reason': str(exc)}
    weak = status != 'Computed' or max((_final_eta(c) or 0 for c in candidates), default=0) < lens_module.LENS_ACCEPT_ETA
    if lens_review is None and lens_mode == 'auto' and weak and problem['block'] is None:
        # P4c: two reflectors failed on curvature (3w·|κ|) or only reach a Near-match; a Port lens expands the mode
        # so that gentle reflectors refocus it. Same non-paraxial acceptance rule as the P4 Lens Family.
        lens_review = lens_family_review(engine_input, constraints, problem, ports, guard=COMPARE_GUARD, tolerances=tolerances)
        if lens_review is not None:
            lens_review['trigger'] = 'curvature'
    accepted = [c for c in (lens_review or {}).get('candidates', []) if c.get('accepted')]
    progress.stage("근접 Lens·기타 Family")
    extra = extra_families(engine_input, constraints, problem, tolerances,
                           need_more=not accepted and (status != 'Computed' or max(
                               (_final_eta(c) or 0 for c in candidates), default=0) < lens_module.LENS_ACCEPT_ETA),
                           document=document)
    rank = (document.get('families') or {}).get('rank', 'mode')
    if rank == 'total':   # P11: loss budgets first, so that the Families are ranked on Total Coupling
        loss_review(document, problem, candidates + accepted + [c for f in extra for c in f['accepted']], port_fields)
    families = compare_families(report, candidates, lens_review, lens_mode, extra,
                                score=_total_score if rank == 'total' else None)
    for f in families:
        f['rank_by'] = rank
    chosen = next((f for f in families if f['selected']), None)
    extra_pool = {f['key']: f['accepted'] for f in extra if f['accepted']}
    if chosen and chosen['key'] in extra_pool:  # P4c: a Family with another number of reflectors is chosen
        first = extra_pool[chosen['key']]
        others = [c for k, v in extra_pool.items() if k != chosen['key'] for c in v] + (candidates if status == 'Computed' else []) + accepted
        status, family, selected_id = 'Computed', chosen['key'], first[0]['id']
        candidates = [{**c, 'rank': i + 1} for i, c in enumerate(first + others)]
        reason = f"{chosen['key']}: {len(first)} candidates ({chosen['why']}); two-reflector search: {reason}"
    elif accepted and (lens_review or {}).get('trigger') == 'curvature' and (chosen or {}).get('key') == 'lens_two_reflector':
        family, selected_id = 'lens_two_reflector', accepted[0]['id']
        candidates = [{**c, 'rank': i + 1} for i, c in enumerate(accepted + candidates)]
        reason = (f"Lens Family: two reflectors alone {'fail' if status != 'Computed' else 'reach only a Near-match'} "
                  f"({reason}); a micro-lens expands the Port mode so that gentler reflectors refocus it, and "
                  f"{len(accepted)} candidates pass the non-paraxial check (η ≥ {lens_module.LENS_ACCEPT_ETA})")
        status = 'Computed'
    elif accepted and status != 'Computed':  # P4 Lens Family: accepted by the non-paraxial check only (user decision 2026-11-24)
        status, family, candidates, selected_id = 'Computed', 'lens_two_reflector', accepted, accepted[0]['id']
        if report.get('nonparaxial_study'):
            study = report['nonparaxial_study']
            study['message'] = study.get('message', '').replace('후보는 내지 않았습니다', 'Lens 없는 두 반사면 후보는 내지 않았습니다')
        reason = (f'Lens Family: {reason}; a micro-lens expands the Port mode inside the guard and '
                  f'{len(accepted)} candidates pass the non-paraxial check (η ≥ {lens_module.LENS_ACCEPT_ETA})')
    elif accepted:  # both Families computed: the selection rule orders the table and picks the default candidate
        if chosen and chosen['key'] == 'lens_two_reflector':
            family, selected_id = 'lens_two_reflector', accepted[0]['id']
            candidates = accepted + candidates
            reason = f"Family selection: {chosen['label']} ({chosen['why']}); {reason}"
        else:
            candidates = candidates + accepted
        candidates = [{**c, 'rank': i + 1} for i, c in enumerate(candidates)]
    close = next((f for f in extra if f['key'] == 'close_lens'), None)
    if status != 'Computed' and close and close.get('reason'):  # P7a: coaxial Ports — say why the close lenses fell short
        reason = f"{reason}; close_lens: {close['reason']}"
    if extra_pool and not (chosen and chosen['key'] in extra_pool):  # computed but not chosen: listed after
        candidates = [{**c, 'rank': i + 1} for i, c in enumerate(candidates + [c for v in extra_pool.values() for c in v])]
    search = report.get('search', {})
    summary = {k: search.get(k) for k in ('status', 'reason', 'grid_points', 'exact_feasible', 'near_match_feasible',
                                          'screening_counts', 'closest_exact', 'elapsed_seconds', 'verification',
                                          'nonparaxial_screen')}
    selected_id = substrate_review(document, candidates, selected_id)   # P13: finite Substrate bounds
    progress.stage('손실 예산')
    loss_review(document, problem, candidates, port_fields)   # P9: Total Coupling per candidate
    progress.stage('Lens 형상 공차')
    shape_review(document, candidates, selected_id)            # P12: lens shape tolerances of the chosen close-lens pair
    progress.stage('배열 검토')
    array_review = array_study(document, candidates, selected_id, ports)
    remember_systems(document, candidates)                     # P13: chief-ray models for the edit/evaluate tool
    if array_review and array_review.get('status') == 'Computed':
        array_review['loss_budget'] = channel_budget(array_review, candidates)
    result = {
        'schema': RESULT_SCHEMA,
        'status': status,
        'reason': reason,
        'document_sha256': document_sha256(document),
        'engine_input_sha256': report.get('input_sha256'),
        'selected_candidate_id': selected_id,
        'family': family,
        'ports': ports,
        'constraints': report.get('constraints'),
        'relay_medium': problem['medium'],
        'crossing': crossing_record(problem),
        'candidates': candidates,
        'search': {**summary, 'policy': report.get('search_policy', {}).get('id'), 'map': _map(search)},
        'guidance': design_guidance(report, ports, document['ambient_index'], problem['medium'], lens_review)
        + topology_guidance(families, status),
        'nonparaxial_study': report.get('nonparaxial_study'),
        'lens_review': lens_review,
        'families': families,
        'extra_families': [{k: v for k, v in f.items() if k != 'accepted'} for f in extra],
        'limitations': report.get('limitations', []),
        'uncomputed': UNCOMPUTED,
        'engine_report': {**report, 'search': {k: v for k, v in search.items() if k != 'map'}},
        'array': array_review,
        'fabrication': fabrication_review(extra),
        'port_fields': port_fields or None,
    }
    return _strip_private(result)


def _eta_method(c):
    """Short Korean name of the check that gave the candidate's final mode η."""
    if c.get('close_lens'):
        return '근접장 Field 검산'
    check = c.get('nonparaxial_check') or {}
    if 'physical optics' in (check.get('method') or ''):
        return 'Physical Optics(Kirchhoff) 검산'
    if c['metrics'].get('corrected_nonparaxial_overlap') is not None:
        return '보정 곡면의 비근축 검산'
    if c['metrics'].get('nonparaxial_overlap') is not None:
        return '비근축 광선 검산'
    return '근축 Gaussian(검산 범위 밖)'


def loss_review(document, problem, candidates, port_fields=None):
    """P9: loss budget (Fresnel, mirrors, Port facets, absorption, polarization) for every candidate with a scene."""
    from . import losses, modeview
    block = problem.get('block')
    relay = block.index if problem['medium'] == 'block' and block else document['ambient_index']
    native = adapt_ports(problem['ambient_engine'])
    for c in candidates:
        eta = _final_eta(c)
        if c.get('scene') is None or eta is None:
            c['loss_budget'] = {'status': 'Uncomputed', 'reason': 'no scene or mode η'}
            continue
        c['loss_budget'] = losses.budget(c, document, relay, block.index if block else None, eta, port_fields)
        if c['loss_budget'].get('status') == 'Computed':
            c['metrics']['total_coupling'] = c['loss_budget']['total_coupling']['average']
            c['metrics']['total_coupling_db'] = c['loss_budget']['total_db']['average']
        try:   # P12: mode stations and the Korean explanation
            last = ((c['scene'].get('beam') or {}).get('samples') or [{}])[-1].get('medium')
            arrival_index = block.index if last == 'block' and block else document['ambient_index'] if last == 'ambient' else relay
            c['mode_trace'] = modeview.trace(c, native.source, native.target, eta, _eta_method(c), arrival_index)
        except (KeyError, ValueError, ZeroDivisionError, TypeError, IndexError) as exc:
            c['mode_trace'] = {'status': 'Uncomputed', 'reason': f'mode trace: {exc}'}


def channel_budget(review, candidates):
    """P9: per-channel dB budget of the recommended array candidate: each channel's η (array study; the position-error
    Monte Carlo p90 for a close-lens array) times the transmission of the centre channel's chief ray (Fresnel,
    mirrors, facets and absorption change little across a pitch-sized offset; not traced per channel)."""
    cid = review.get('recommended_candidate_id') or review.get('candidate_id')
    c = next((x for x in candidates if x['id'] == cid), None)
    lb = (c or {}).get('loss_budget') or {}
    if lb.get('status') != 'Computed':
        return {'status': 'Uncomputed', 'reason': lb.get('reason', 'no loss budget for the array candidate')}
    T = lb['transmission']['average']
    fixed = -10 * math.log10(T)
    rows = []
    if review.get('kind') == 'close_lens':
        tol = review.get('tolerance') or {}
        per = {r['channel']: r for r in tol.get('per_channel', [])}
        for j in range(1, review['channels'] + 1):
            mode = -10 * math.log10(review['centre_eta']) if review.get('centre_eta') else None
            p90 = per.get(j, {}).get('p90_db')
            rows.append({'channel': j, 'mode_db': mode, 'position_p90_db': p90, 'fixed_db': fixed,
                         'total_db': (p90 if p90 is not None else mode) + fixed if mode is not None else None})
    else:
        best = review.get(review.get('better') or 'per_channel') or {}
        chans = (review.get('shared') or {}).get('channels', []) if review.get('better', '').startswith('shared') else []
        if chans:
            for r in chans:
                mode = -10 * math.log10(max(r['eta_total'], 1e-300))
                rows.append({'channel': r['channel'], 'mode_db': mode, 'position_p90_db': None, 'fixed_db': fixed,
                             'total_db': mode + fixed})
        elif best.get('eta'):
            mode = -10 * math.log10(best['eta'])
            rows = [{'channel': j, 'mode_db': mode, 'position_p90_db': None, 'fixed_db': fixed, 'total_db': mode + fixed}
                    for j in range(1, review['channels'] + 1)]
    worst = max((r['total_db'] for r in rows if r['total_db'] is not None), default=None)
    return {'status': 'Computed', 'candidate_id': cid, 'fixed_db': fixed, 'fixed_items': lb['items'][1:],
            'channels': rows, 'worst_total_db': worst,
            'meaning': 'channel η (array study; close lens: position-error Monte Carlo p90) + the centre chief-ray '
                       'transmission (unpolarized average), the same for every channel'}


def fabrication_review(extra):
    """P7b: manufacturing-profile comparison of the close-lens Family (None when it was not asked for)."""
    from . import fabrication
    close = next((f for f in extra if f['key'] == 'close_lens'), None)
    if not close or not close.get('fabrication'):
        return None
    return {'profiles': fabrication.table(), 'comparison': close['fabrication']}


def shape_review(document, candidates, selected_id):
    """P12: lens shape tolerances (field check on perturbed shapes) for the selected close-lens candidate."""
    from . import lens_shape
    chosen = next((c for c in candidates if c['id'] == selected_id), None)
    if chosen is None or chosen.get('family') != 'close_lens' or not chosen.get('_pair') or not chosen.get('accepted'):
        return
    lay, a, b, trim = chosen['_pair']
    try:
        chosen['lens_shape'] = lens_shape.study(lay, a, b, trim, (document.get('lens_design') or {}).get('shape_tolerances'))
    except (DomainError, ValueError, FloatingPointError) as exc:
        chosen['lens_shape'] = {'status': 'Uncomputed', 'reason': str(exc)}


def close_lens_array(spec, candidate):
    """P7a/P8: a coaxial close-lens array is per-channel optics with identical channels (no shared element); P8 adds the
    rows × columns geometry, the neighbour-lens crosstalk bound and the position-error Monte Carlo."""
    from . import array_tolerance, closelens
    check = candidate['array_check']
    eta = check.get('worst_eta')
    tolerance = None
    if eta is not None and candidate.get('_pair'):
        lay, a, b, trim = candidate['_pair']
        try:
            tolerance = array_tolerance.study(lay, a, b, trim, closelens.channel_offsets(spec, lay), eta,
                                              spec.get('position_errors'))
        except (DomainError, ValueError) as exc:
            tolerance = {'status': 'Uncomputed', 'reason': str(exc)}
    rows = int(spec.get('rows') or 1)
    return {'status': 'Computed' if eta is not None else 'Uncomputed', 'channels': spec['channels'] * rows,
            'columns': spec['channels'], 'rows': rows, 'row_pitch_um': check.get('row_pitch_um'),
            'pitch_um': spec['pitch_um'], 'candidate_id': candidate['id'], 'selected_candidate_id': candidate['id'],
            'recommended_candidate_id': candidate['id'], 'centre_eta': eta, 'score': eta or 0.0,
            'better': 'per_channel', 'kind': 'close_lens',
            'shared': None,
            'per_channel': {'valid': eta is not None, 'pitch_um': spec['pitch_um'],
                            'widest_element_um': check['widest_element_um'], 'fits': check['fits'], 'eta': eta,
                            'clip_loss_db': 0.0, 'spill_to_neighbour': check['neighbour_spill_bound'],
                            'spill_db': check.get('crosstalk_bound_db'), 'note': check['note']},
            'crosstalk_bound_db': check.get('crosstalk_bound_db'),
            'tolerance': tolerance,
            'reason': None if eta is not None else 'Target pitch differs from the Source pitch',
            'candidates': [{'candidate_id': candidate['id'], 'family': 'close_lens', 'status': 'Computed',
                            'per_channel_eta': eta, 'widest_element_um': check['widest_element_um'],
                            'better': 'per_channel', 'score': eta or 0.0}]}


def _strip_private(value):
    """Drop in-memory helpers (keys starting with '_', e.g. the alignment System) before JSON output."""
    if isinstance(value, dict):
        return {k: _strip_private(v) for k, v in value.items() if not (isinstance(k, str) and k.startswith('_'))}
    if isinstance(value, list):
        return [_strip_private(v) for v in value]
    return value


def array_roles(document, engine_input):
    """P6a: an array asks the two-reflector search for the most telecentric relay along the array axis."""
    spec = document.get('array')
    if not spec:
        return ()
    if int(spec.get('rows') or 1) > 1 and spec.get('channels', 1) > 1:
        return ('telecentric_both', 'telecentric_s', 'telecentric_t')   # P8: rows × columns
    if spec.get('source_axis'):
        sagittal = np.asarray(adapt_ports(engine_input).source.sagittal, float)
        axis = np.asarray(spec['source_axis'], float)
        return ('telecentric_s',) if abs(axis @ sagittal) / np.linalg.norm(axis) > 0.7 else ('telecentric_t',)
    return ('telecentric_s',)


ARRAY_CANDIDATES = 10  # candidates (with a ray model) evaluated as arrays


def _array_score(study):
    options = [study['shared']['worst_eta']]
    if study['per_channel'].get('valid'):
        options.append(study['per_channel'].get('eta') or 0.0)
    return max(options)


def array_study(document, candidates, selected_id, ports):
    """P6a: every accepted candidate (with a ray model) evaluated as an array; the best worst-channel η is recommended."""
    spec = document.get('array')
    if not spec:
        return None
    from . import array as array_module
    chosen = next((c for c in candidates if c['id'] == selected_id), None)
    if chosen is not None and chosen.get('array_check'):
        return close_lens_array(spec, chosen)
    real = adapt_ports(to_engine_problem(document)['engine'])
    pool = [c for c in candidates if ((c.get('alignment') or {}).get('_system') is not None)
            and c.get('accepted', True) is not False][:ARRAY_CANDIDATES]
    if not pool:
        return {'status': 'Uncomputed', 'channels': spec.get('channels'), 'pitch_um': spec.get('pitch_um'),
                'reason': 'no designed candidate with a ray model to replicate'}
    rows, studies = [], {}
    for c in pool:
        try:
            study = array_module.study(c['alignment']['_system'], spec, real)
        except (DomainError, ValueError, np.linalg.LinAlgError) as exc:
            rows.append({'candidate_id': c['id'], 'family': c.get('family'), 'status': 'Uncomputed', 'reason': str(exc)})
            continue
        if study.get('status') != 'Computed':
            rows.append({'candidate_id': c['id'], 'family': c.get('family'), **study})
            continue
        studies[c['id']] = study
        sh, per = study['shared'], study['per_channel']
        rows.append({'candidate_id': c['id'], 'family': c.get('family'), 'status': 'Computed',
                     'centre_eta': study['centre_eta'], 'shared_worst_eta': sh['worst_eta'],
                     'shared_matched_worst_eta': sh['worst_eta_matched'], 'magnification': sh['magnification'],
                     'max_chief_angle_mrad': sh['max_chief_angle_mrad'], 'channel_order': sh['channel_order'],
                     'per_channel_eta': per.get('eta') if per.get('valid') else None,
                     'widest_element_um': per['widest_element_um'], 'better': study['better'],
                     'score': _array_score(study)})
    if not studies:
        return {'status': 'Uncomputed', 'channels': spec.get('channels'), 'pitch_um': spec.get('pitch_um'),
                'candidates': rows, 'reason': 'no candidate could be traced as an array'}
    best_id = max(studies, key=lambda k: _array_score(studies[k]))
    out = dict(studies[best_id])
    out.update({'candidate_id': best_id, 'selected_candidate_id': selected_id, 'candidates': rows,
                'recommended_candidate_id': best_id, 'score': _array_score(studies[best_id])})
    return out


# ---------------------------------------------------------------------------------------------------------------
# P13: finite Substrate check, and the edit/evaluate tool on a designed candidate.

def _substrate_problems(block, scene):
    """Where a candidate leaves a Substrate of finite size (beam crossing the top face outside it, elements inside the
    block beyond its sides or bottom)."""
    from .design_document import lateral_inside
    n = block['surface_normal']
    p0 = block['surface_point_mm']
    thickness = block.get('thickness_mm')

    def depth(p):
        return -sum((a - b) * c for a, b, c in zip(p, p0, n))
    out = []
    samples = (scene.get('beam') or {}).get('samples') or []
    for a, b in zip(samples, samples[1:]):
        if a.get('medium') and b.get('medium') and a['medium'] != b['medium'] and 'block' in (a['medium'], b['medium']):
            if not lateral_inside(block, b['point_mm']):
                out.append('Beam이 Substrate 가로·세로 범위 밖에서 상면을 지납니다')
                break
    for m in scene.get('mirrors') or []:
        points = [p for row in (m.get('surface_grid_corrected_mm') or m.get('surface_grid_mm') or []) for p in row]
        if depth(m['vertex_mm']) > 1e-9:
            if not all(lateral_inside(block, p) for p in points):
                out.append(f"{m['id']}가 Substrate 옆면 밖으로 나갑니다")
            elif thickness and any(depth(p) > thickness + 1e-9 for p in points):
                out.append(f"{m['id']}가 Substrate 바닥 밖으로 나갑니다")
    for lens in scene.get('lenses') or []:
        for key in ('curved_vertex_mm', 'flat_vertex_mm'):
            p = lens.get(key)
            if p and depth(p) > 1e-9 and not lateral_inside(block, p):
                out.append(f"{lens['id']}가 Substrate 옆면 밖에 있습니다")
                break
    return out


def substrate_review(document, candidates, selected_id):
    """Mark candidates that leave a finite Substrate; the selection moves to the first passing candidate of the same
    family, and failing candidates are listed after the passing ones. Returns the (new) selected id."""
    block = document.get('medium_block')
    if not block or not block.get('size_mm'):
        return selected_id
    for c in candidates:
        if c.get('scene'):
            problems = _substrate_problems(block, c['scene'])
            c['substrate_check'] = {'status': 'Fail' if problems else 'Pass', 'problems': problems,
                                    'size_mm': list(block['size_mm'])}
    failed = lambda c: (c.get('substrate_check') or {}).get('status') == 'Fail'   # noqa: E731
    chosen = next((c for c in candidates if c['id'] == selected_id), None)
    if chosen is not None and failed(chosen):
        alt = next((c for c in candidates if c.get('family') == chosen.get('family') and not failed(c)
                    and not c.get('review') and c.get('accepted', True) is not False and c.get('scene')), None)
        if alt is not None:
            chosen['substrate_check']['note'] = f"Substrate 밖이라 {alt['id']}를 대신 선택했습니다"
            selected_id = alt['id']
    order = sorted(range(len(candidates)), key=lambda i: (failed(candidates[i]), i))
    candidates[:] = [{**candidates[i], 'rank': r + 1} for r, i in enumerate(order)]
    return selected_id


_EDIT_CACHE = {}          # document sha → {candidate id: {'system' | 'pair'}}; the last few designs only
_EDIT_CACHE_SIZE = 4


def remember_systems(document, candidates):
    entry = {}
    for c in candidates:
        system = (c.get('alignment') or {}).get('_system')
        if system is not None:
            entry[c['id']] = {'system': system, 'family': c.get('family')}
        elif c.get('_pair') is not None:
            entry[c['id']] = {'pair': c['_pair'], 'family': c.get('family')}
    if not entry:
        return
    _EDIT_CACHE[document_sha256(document)] = entry
    while len(_EDIT_CACHE) > _EDIT_CACHE_SIZE:
        _EDIT_CACHE.pop(next(iter(_EDIT_CACHE)))


def _moved_body(body, values):
    """Body with the 5 DOF values applied in order (translations in m along its translation axes, rotations in rad)."""
    from .alignment import Body
    current = body
    for dof, amount in enumerate(values):
        if not amount:
            continue
        elements = current.moved(dof, amount)
        pivot = current.pivot + (current.translations[dof] * amount if dof < 3 else 0.0)
        current = Body(current.label, current.kind, elements, pivot, current.translations, current.rotations)
    return current


def _dof_si(move):
    t = list(move.get('translation_um') or [0, 0, 0])
    r = list(move.get('rotation_mrad') or [0, 0])
    return [v * 1e-6 for v in t] + [v * 1e-3 for v in r]


def evaluate(request):
    """P13 edit tool: move elements of a designed candidate and re-evaluate.

    request = {document, candidate_id, moves: [{body, translation_um: [3], rotation_mrad: [2]}], compensator?: body}
    Mirror and lens-family candidates: exact chief-ray trace of the moved elements → offset/tilt at the Target →
    exact Gaussian overlap loss (focus/size change not included), the linear model of the tolerance study, and the
    ray check η when it applies. With `compensator`, that body is re-positioned (5 DOF, least squares on the linear
    model, then traced exactly) with the other moves kept fixed. Close-lens pairs: axial lens moves on the field
    check."""
    import numpy as np
    from . import alignment, nonparaxial
    if not isinstance(request, dict) or not isinstance(request.get('document'), dict):
        return {'status': 'Invalid', 'reason': 'document와 candidate_id가 필요합니다'}
    entry = _EDIT_CACHE.get(document_sha256(request['document']), {}).get(request.get('candidate_id'))
    if entry is None:
        return {'status': 'Uncomputed', 'reason': '이 문서·후보의 설계 결과가 서버에 없습니다. 같은 입력으로 다시 설계한 뒤 사용하세요.'}
    moves = {m.get('body'): m for m in request.get('moves') or [] if isinstance(m, dict)}
    if 'pair' in entry:
        return _evaluate_pair(entry['pair'], moves)
    system = entry['system']
    labels = [b.label for b in system.bodies]
    unknown = [k for k in moves if k not in labels]
    if unknown:
        return {'status': 'Invalid', 'reason': f'알 수 없는 요소: {", ".join(unknown)}'}
    values = [_dof_si(moves.get(label, {})) for label in labels]

    def elements_for(vals):
        out = []
        for body, v in zip(system.bodies, vals):
            out += _moved_body(body, v).elements if any(v) else body.elements
        return out

    def chief_loss(vals):
        try:
            e = system.chief(elements_for(vals)) - system.chief(system.elements())
        except DomainError as exc:
            return None, str(exc)
        return 10 / math.log(10) * float(e @ system.G @ e), [float(x) for x in e]

    def ray_eta(vals):
        try:
            r = nonparaxial.check(*system.args[:8], elements_for(vals), *system.args[8:])
        except (DomainError, ValueError, FloatingPointError) as exc:
            return {'status': 'Uncomputed', 'reason': str(exc)}
        return {k: r.get(k) for k in ('status', 'normalized_mode_overlap', 'rayleigh_distance', 'reason') if k in r}

    loss, e = chief_loss(values)
    flat = np.concatenate(values)
    out = {'status': 'Computed', 'bodies': [], 'model': 'exact chief-ray trace of the moved elements + exact Gaussian '
           'offset/tilt overlap (focus and size changes not included); linear model = tolerance study Jacobian'}
    for body, v in zip(system.bodies, values):
        out['bodies'].append({'body': body.label, 'kind': body.kind,
                              'translation_axes': [list(map(float, t)) for t in body.translations],
                              'rotation_axes': [list(map(float, r)) for r in body.rotations],
                              'translation_um': [x * 1e6 for x in v[:3]], 'rotation_mrad': [x * 1e3 for x in v[3:]]})
    out['chief_loss_db'] = loss
    out['chief_error'] = None if loss is None else {'offset_um': [x * 1e6 for x in e[:2]], 'tilt_mrad': [x * 1e3 for x in e[2:]]}
    if loss is None:
        out['reason'] = e
    out['linear_loss_db'] = alignment.loss_db(system, flat)
    nominal, moved = ray_eta([[0.0] * 5] * len(labels)), ray_eta(values)
    if nominal.get('normalized_mode_overlap') and moved.get('normalized_mode_overlap'):
        out['ray_check'] = {'status': 'Computed', 'nominal_eta': nominal['normalized_mode_overlap'],
                            'moved_eta': moved['normalized_mode_overlap'],
                            'loss_db': -10 * math.log10(moved['normalized_mode_overlap'] / nominal['normalized_mode_overlap'])}
    else:
        out['ray_check'] = moved if moved.get('status') != 'Computed' else nominal
    comp = request.get('compensator')
    if comp:
        if comp not in labels:
            return {'status': 'Invalid', 'reason': f'알 수 없는 보정 요소: {comp}'}
        _, J, _ = system.jacobian()
        H = J.T @ system.G @ J
        b = labels.index(comp)
        idx = list(range(5 * b, 5 * b + 5))
        others = flat.copy()
        others[idx] = 0.0
        P = H[np.ix_(idx, idx)]
        c = -(np.linalg.pinv(P, rcond=1e-9) @ (H[idx, :] @ others))
        fixed = [list(v) for v in values]
        fixed[b] = list(c)
        after, e2 = chief_loss(fixed)
        out['compensation'] = {'body': comp, 'translation_um': [float(x * 1e6) for x in c[:3]],
                               'rotation_mrad': [float(x * 1e3) for x in c[3:]], 'chief_loss_db': after,
                               'linear_loss_db': alignment.loss_db(system, np.concatenate(fixed)),
                               'note': '다른 요소의 이동은 그대로 두고 이 요소의 위치·기울기만 다시 맞춘 값(곡률은 유지)'}
    return out


def _evaluate_pair(pair, moves):
    """Close-lens pair: axial moves of the source (L1) / target (L2) lens on the near-field check."""
    from . import lens_shape
    from .closelens import _port_q, _widest
    lay, a, b, trim = pair
    base = (lay, a, b, tuple(trim), _port_q(lay.q_source, lay.n_source, a.n_port), _port_q(lay.q_target, lay.n_target, b.n_port),
            _widest(lay, a, b, trim))
    eta0 = lens_shape._eta_job(*base)
    sides = {'L1': 'source', 'L2': 'target'}
    rows, a2, b2 = [], a, b
    for label, move in moves.items():
        if label not in sides:
            return {'status': 'Invalid', 'reason': f'근접 Lens 후보의 요소는 L1(Source 쪽)·L2(Target 쪽)입니다: {label}'}
        t = move.get('translation_um') or [0, 0, 0]
        if any(abs(v) > 0 for v in (t[0], t[1], *(move.get('rotation_mrad') or [0, 0]))):
            return {'status': 'Invalid', 'reason': '근접 Lens는 축 방향 이동(z)만 평가합니다. 옆 이동·기울기는 배열 Monte Carlo(P8)에서 봅니다.'}
        dz = t[2] * 1e-6
        if sides[label] == 'source':
            a2, _ = lens_shape.perturb(a2, [('axial', None, dz)])
        else:
            b2, _ = lens_shape.perturb(b2, [('axial', None, dz)])
        rows.append({'body': label, 'kind': 'lens', 'translation_um': [0.0, 0.0, t[2]], 'rotation_mrad': [0.0, 0.0]})
    eta = lens_shape._eta_job(lay, a2, b2, *base[3:])
    return {'status': 'Computed' if eta else 'Uncomputed', 'bodies': rows, 'model': 'near-field check (P7a) of the moved lenses',
            'field_check': {'nominal_eta': eta0, 'moved_eta': eta,
                            'loss_db': -10 * math.log10(eta / eta0) if eta and eta0 else None}}
