"""P5: self-contained candidate report (one HTML file, printable to PDF from the browser).

Summary, structures compared, candidates, the selected candidate's parts, alignment and tolerances, figures and the
dimensioned drawing, guidance, assumptions and what is not computed. Fonts: Arial Narrow for Latin text and
Malgun Gothic for Hangul; white background; tables stay tables.
"""

from __future__ import annotations

import math
from html import escape

from .assembly import Assembly, interferences
from .drawing import HEAD, parts_rows

CSS = """
@page { size: A4; margin: 14mm 12mm; }
body { font-family: "Arial Narrow", Arial, "Malgun Gothic", "맑은 고딕", sans-serif; background: #fff; color: #111;
       font-size: 10.5pt; line-height: 1.35; margin: 0 auto; max-width: 1080px; padding: 18px; }
h1 { font-size: 17pt; margin: 0 0 4px; } h2 { font-size: 13pt; margin: 22px 0 6px; border-bottom: 1.5px solid #111; padding-bottom: 2px; }
h3 { font-size: 11pt; margin: 14px 0 4px; }
table { border-collapse: collapse; width: 100%; margin: 4px 0 8px; font-size: 9.5pt; }
th, td { border: 0.6px solid #555; padding: 3px 5px; text-align: left; vertical-align: top; }
th { background: #f0f0f0; font-weight: 700; white-space: nowrap; } td.num { text-align: right; font-variant-numeric: tabular-nums; }
.meta { color: #444; font-size: 9.5pt; } .warn { color: #8a1c00; } .ok { color: #0b5d1e; }
.fig { break-inside: avoid; margin: 8px 0 14px; text-align: center; } .fig svg { width: 100%; height: auto; border: 0.6px solid #999; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; } ul { margin: 4px 0 8px 18px; padding: 0; }
.kpi { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin: 8px 0; }
.kpi div { border: 0.6px solid #555; padding: 5px 7px; } .kpi b { display: block; font-size: 14pt; }
"""

FAMILY_KO = {
    'exact': '두 반사면(정해)', 'near_match': '두 반사면(Near-match)', 'two_reflector': '두 반사면',
    'lens_two_reflector': 'Micro-lens + 두 반사면', 'direct_free': '직결(소자 없음)', 'direct_lens_pair': '직결 Lens 쌍', 'direct_anamorphic': '직결 Lens 쌍 + Cylindrical 2개',
    'single_reflector': '반사면 1개', 'lens_single_reflector': 'Lens + 반사면 1개', 'three_reflector': '반사면 3개',
    'lens_three_reflector': 'Lens + 반사면 3개', 'close_lens': '근접 Lens 직결',
}


TOLERANCE_KO = {
    'mirror_translation_um': ('반사면 위치', 'µm'), 'mirror_rotation_mrad': ('반사면 기울기', 'mrad'),
    'lens_translation_um': ('Lens 편심', 'µm'), 'lens_axial_um': ('Lens 축 방향', 'µm'),
    'lens_rotation_mrad': ('Lens 기울기', 'mrad'), 'bond_translation_um': ('고정 시 이동(위치)', 'µm'),
    'bond_rotation_mrad': ('고정 시 이동(기울기)', 'mrad'),
}


def _n(x, digits=4):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return '—'
    return f'{x:.{digits}f}'


def _db(eta):
    return '—' if not eta else f'{-10 * math.log10(max(eta, 1e-300)):.3f}'


def _final(c):
    m = c.get('metrics', {})
    for key in ('corrected_nonparaxial_overlap', 'nonparaxial_overlap'):
        if m.get(key) is not None:
            return m[key]
    return m.get('normalized_mode_overlap')


def _table(head, rows, numeric=()):
    out = ['<table><tr>' + ''.join(f'<th>{escape(h)}</th>' for h in head) + '</tr>']
    for row in rows:
        out.append('<tr>' + ''.join(f'<td class="num">{escape(str(v))}</td>' if i in numeric else f'<td>{escape(str(v))}</td>'
                                    for i, v in enumerate(row)) + '</tr>')
    return ''.join(out) + '</table>'


def _numeral_map(asm):
    return {p.key: p.numeral for p in asm.parts}


def build(asm: Assembly, result, figures, drawing_svg, version='', date=''):
    c = asm.candidate
    m = c.get('metrics', {})
    final = _final(c)
    numerals = _numeral_map(asm)
    h = [f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{escape(asm.title)} — 후보 보고서</title>'
         f'<style>{CSS}</style></head><body>']
    h.append(f'<h1>{escape(asm.title)}</h1>')
    h.append(f'<div class="meta">후보 보고서 · Photonic Architecture Explorer {escape(version)} · {escape(date)} · '
             f'결과 {escape(result.get("schema", ""))} · 문서 SHA-256 {escape(str(result.get("document_sha256", ""))[:16])}…</div>')
    h.append('<div class="kpi">'
             f'<div>상태<b class="{"ok" if result.get("status") == "Computed" else "warn"}">{escape(result.get("status", ""))}</b></div>'
             f'<div>선택 구조<b>{escape(FAMILY_KO.get(c.get("family"), c.get("family", "")))}</b></div>'
             f'<div>최종 η (Scalar overlap)<b>{_n(final)}</b></div>'
             f'<div>Mode mismatch 손실<b>{_db(final)} dB</b></div></div>')
    h.append(f'<p>{escape(result.get("reason") or "")}</p>')

    h.append('<h2>1. 비교한 구조</h2>')
    rows = []
    for f in result.get('families') or []:
        rows.append(['● ' if f.get('selected') else '', f.get('label', f['key']), f.get('elements', ''), f.get('status', ''),
                     f.get('count', ''), _n(f.get('best_eta')), _n(f.get('lens_decenter_1db_um'), 2),
                     '—' if f.get('passive_yield_1db') is None else f'{100 * f["passive_yield_1db"]:.1f} %',
                     _n(f.get('active_p90_db'), 3), f.get('why') or f.get('reason') or ''])
    h.append(_table(['선택', '구조', '소자 수', '상태', '후보 수', '최고 η', 'Lens 1 dB 편심 [µm]', 'Passive 1 dB 수율',
                     'Active p90 [dB]', '사유'], rows, numeric=(2, 4, 5, 6, 7, 8)))

    h.append('<h2>2. 후보</h2>')
    rows = []
    for k in result.get('candidates') or []:
        km = k.get('metrics', {})
        rows.append(['● ' if k['id'] == c['id'] else '', k.get('rank', ''), k['id'], FAMILY_KO.get(k.get('family'), k.get('family')),
                     _n(km.get('normalized_mode_overlap')), _n(km.get('nonparaxial_overlap')), _n(_final(k)),
                     _n(km.get('total_path_mm'), 3), _n(km.get('max_3w_footprint_curvature'), 3),
                     ', '.join(f'{a:.1f}' for a in km.get('incidence_deg') or []) or '—'])
    h.append(_table(['선택', '순위', 'ID', '구조', 'η 근축', 'η 비근축', '최종 η', '광로 [mm]', '3w·|κ|', '입사각 [°]'],
                    rows, numeric=(1, 4, 5, 6, 7, 8)))

    h.append(f'<h2>3. 선택 후보 구성 — {escape(c["id"])}</h2>')
    h.append(_table(HEAD, parts_rows(asm)))
    clash = interferences(asm)
    if clash:
        h.append('<ul>' + ''.join(
            f'<li class="{"warn" if kind == "lit" else ""}">반사면 {a}–{b} Patch 교차: '
            + ('빛 닿는 영역 밖 — 교선을 따라 절단하거나 일체형으로 제작' if kind == 'trim' else '빛 닿는 영역을 지남 — 재검토 필요')
            + '</li>' for a, b, kind in clash) + '</ul>')
    detail = [['광로 전체 길이', f'{_n(m.get("total_path_mm"), 3)} mm'],
              ['최대 Beam 반경(투영)', f'{_n(m.get("max_projected_beam_radius_um"), 1)} µm'],
              ['3w·|κ| (Guard 0.15)', _n(m.get('max_3w_footprint_curvature'), 3)],
              ['비근축 검산', (c.get('nonparaxial_check') or c.get('wave_check') or {}).get('method', '—')]]
    close = c.get('close_lens')
    if close:
        for side, ko in (('source', '광원 측'), ('target', '수광 측')):
            d = close[side]
            detail.append([f'{ko} Lens', f"{close['labels'][0 if side == 'source' else 1]} · Ø {2 * d['clear_radius_um']:.1f} µm · "
                                         f"f {d['focal_length_um']:.1f} µm · {d.get('material') or '기판 재료'}"])
        wc = c.get('wave_check') or {}
        detail.append(['근접장 검산', f"{wc.get('status')} · 수렴 변화 {_n(wc.get('convergence_change'), 5)} "
                                  f"(기준 {wc.get('convergence_limit')}) · 잘림 {_n(wc.get('clipped_power_fraction'), 6)}"])
        if close.get('substrate_margins_um'):
            mg = close['substrate_margins_um']
            detail.append(['기판 여유', ' · '.join(f'{k} {v:.1f} µm' for k, v in mg.items())])
    for chk in [x for x in c.get('lens_checks') or [] if x]:
        detail.append(['Lens 검산', f'방향 오차 ≤ {chk.get("max_direction_rad", 0) * 1e3:.3f} mrad, '
                                     f'유효 반경 {chk.get("clear_radius_m", 0) * 1e6:.1f} µm'])
    h.append(_table(['항목', '값'], detail))

    lb = c.get('loss_budget') or {}
    if lb.get('status') == 'Computed':  # P9
        labels = {'mode': 'Mode Overlap', 'port_facets': 'Port 끝면 Fresnel', 'fresnel_lens': 'Lens 면 Fresnel',
                  'fresnel_block': '기판·Glass 면 Fresnel', 'mirrors': '반사면', 'absorption': '흡수',
                  'field_content': 'Field 성분(P10)', 'port_internal': 'Port 내부(Edge coupler·Taper, 입력값)'}
        rows = [[labels.get(i['item'], i['item']), '' if i['count'] is None else str(i['count']), _n(i['db'], 3), i['detail']]
                for i in lb['items']]
        t = lb['total_db']
        rows.append(['Total (편광 평균)', '', _n(t['average'], 3),
                     f'E ∥ Sagittal {_n(t["s_axis"], 3)} dB, E ∥ Tangential {_n(t["t_axis"], 3)} dB, PDL {_n(lb.get("pdl_db"), 3)} dB'])
        h.append('<h3>손실 분해·Total Coupling (P9)</h3>')
        h.append(_table(['항목', '면 수', '손실 [dB]', '근거'], rows, numeric=(1, 2)))
        h.append(f'<p class="meta">{escape(lb.get("meaning", ""))}</p>')

    ls = c.get('lens_shape') or {}
    if ls.get('status') == 'Computed':  # P12: lens shape tolerances on the near-field check
        lens_ko = {'source': 'Source 쪽', 'target': 'Target 쪽'}
        rows = [[lens_ko[t['lens']], t['surface'] or '—', t['term_ko'], f"{_n(t['tolerance'], 3)} {t['unit']}",
                 _n(t['loss_db_at_tolerance'], 4),
                 ('> 50 × 가정 공차' if t['one_db_beyond_limit'] else '—') if t['one_db_tolerance'] is None
                 else (f"≥ {_n(t['one_db_tolerance'], 3)} {t['unit']} (그 이상 Lens 형상 깨짐)" if t.get('one_db_limit') == 'geometry'
                       else f"≥ {_n(t['one_db_tolerance'], 3)} {t['unit']}" if t.get('one_db_converged') is False
                       else f"{_n(t['one_db_tolerance'], 3)} {t['unit']}")] for t in ls['terms']]
        mc = ls['monte_carlo']
        h.append('<h3>Lens 형상 공차 (P12, 근접장 Field 검산)</h3>')
        h.append(_table(['Lens', '면', '항목', '가정 공차 ±', '공차 끝 손실 [dB]', '±1 dB 허용치'], rows, numeric=(4,)))
        h.append(f'<p>모든 항목 동시(Monte Carlo {mc["samples"]}회): 중앙값 {_n(mc["median_db"], 3)} dB, p90 {_n(mc["p90_db"], 3)} dB, '
                 f'p99 {_n(mc["p99_db"], 3)} dB, 1 dB 이내 {100 * mc["yield_1db"]:.1f} %.</p>')
        h.append(f'<p class="meta">{escape(ls.get("method", ""))}. 제외: {escape(ls.get("omits", ""))}</p>')

    mt = c.get('mode_trace') or {}
    if mt.get('stations'):  # P12: the mode at every station and the Korean explanation
        rows = [[st['label'], f'{_n(st["mfd_ts_um"][0], 3)} × {_n(st["mfd_ts_um"][1], 3)}',
                 '—' if st.get('distance_mm') is None else _n(st['distance_mm'], 3),
                 '—' if not st.get('curvature_ts_per_m') else
                 ('평면' if abs(st['curvature_ts_per_m'][0]) < 1e-3 else _n(1e3 / st['curvature_ts_per_m'][0], 3))]
                for st in [*mt['stations'], mt['target']]]
        h.append('<h3>Mode Profile 변화 (P12)</h3>')
        h.append(_table(['위치', 'MFD t × s [µm]', '광경로 [mm]', '파면 곡률 반경 t [mm]'], rows, numeric=(2, 3)))
        d = mt['decomposition']
        h.append(_table(['축', '도착 MFD [µm]', 'Target MFD [µm]', '크기 η', '곡률 η', '축 η'],
                        [[x['axis'], _n(x['arrival_mfd_um'], 3), _n(x['target_mfd_um'], 3), _n(x['size_factor']),
                          _n(x['curvature_factor']), _n(x['eta'])] for x in d['axes']], numeric=(1, 2, 3, 4, 5)))
        h.append('<ol>' + ''.join(f'<li>{escape(t)}</li>' for t in mt.get('summary_ko') or []) + '</ol>')
        h.append(f'<p class="meta">{escape(mt.get("definition", ""))}</p>')

    a = c.get('alignment')
    pose = c.get('lens_pose')
    if a or pose:
        h.append('<h2>4. 정렬과 공차 (가정 공차)</h2>')
    if pose:
        rows = [[f'{numerals.get(l["id"], "")} ({l["id"]})', _n(l.get('decenter_1db_um'), 2), _n(l.get('axial_1db_um'), 2),
                 _n(l.get('tilt_1db_mrad'), 1), _n(l.get('decenter_loss_db'), 3)] for l in pose.get('lenses', [])]
        h.append('<h3>Lens 1 dB 허용치</h3>' + _table(['Lens', '편심 [µm]', '축 방향 [µm]', '기울기 [mrad]', '±1 µm 편심 손실 [dB]'],
                                                    rows, numeric=(1, 2, 3, 4)))
    if a:
        tol = a.get('tolerances', {})
        h.append('<h3>가정 공차 (± 균일 분포)</h3>' + _table(
            ['항목', '값', '단위'], [[*TOLERANCE_KO.get(k, (k, ''))[:1], v, TOLERANCE_KO.get(k, (k, ''))[1]] for k, v in tol.items()],
            numeric=(1,)))
        p = a.get('passive', {})
        rows = [['Passive (조립만)', _n(p.get('median_db'), 3), _n(p.get('p90_db'), 3), _n(p.get('p99_db'), 3),
                 f'{100 * p.get("yield_1db", 0):.1f} %', '—']]
        for act in a.get('active') or []:
            rows.append([f'Active: {numerals.get(act["body"], "")} ({act["body"]}) {act["dofs"]}', _n(act.get('median_db'), 3),
                         _n(act.get('p90_db'), 3), _n(act.get('p99_db'), 3), f'{100 * act.get("yield_1db", 0):.1f} %',
                         ', '.join(f'{t:.1f}' for t in act.get('max_travel') or []) + f' {act.get("travel_unit", "").replace("um", "µm")}'
                         + ('' if act.get('practical', True) else ' (범위 초과)')])
        h.append(f'<h3>Monte Carlo ({a.get("samples")} 회, {escape(a.get("distribution", ""))})</h3>'
                 + _table(['조건', '중앙값 [dB]', 'p90 [dB]', 'p99 [dB]', '1 dB 이내', '최대 보정 이동'], rows, numeric=(1, 2, 3, 4)))
        worst = sorted(a.get('single') or [], key=lambda x: -x.get('loss_db', 0))[:8]
        h.append('<h3>단일 오차 민감도 (손실 큰 순)</h3>' + _table(
            ['부품', '자유도', '오차', '손실 [dB]'],
            [[f'{numerals.get(s["body"], "")} ({s["body"]})', s['dof'], f'{s["tolerance"]} {s["unit"].replace("um", "µm")}',
              _n(s['loss_db'], 3)] for s in worst],
            numeric=(3,)))
        h.append(f'<p class="meta">모델: {escape(a.get("model", ""))}</p>')

    arr = result.get('array')
    if arr and arr.get('status') == 'Computed':  # P6a
        better = {'shared': '공유 광학(지정 Target 배열)', 'shared_matched': '공유 광학(Target을 결상 위치에)',
                  'per_channel': '채널별 광학(소자 배열)'}
        shape = (f'{arr["rows"]} × {arr["columns"]} = {arr["channels"]}채널, pitch {arr["pitch_um"]:g} × '
                 f'{arr.get("row_pitch_um") or arr["pitch_um"]:g} µm' if (arr.get('rows') or 1) > 1
                 else f'{arr["channels"]}채널, pitch {arr["pitch_um"]:g} µm')
        h.append(f'<h2>4b. 다채널 배열 — {shape}</h2>')
        h.append(f'<p>추천 후보 {escape(str(arr.get("recommended_candidate_id")))}: 최악 채널 η {_n(arr.get("score"))}, '
                 f'{escape(better.get(arr.get("better"), str(arr.get("better"))))}.</p>')
        h.append(_table(['후보', '가운데 η', '공유 최악 η', '공유(결상 위치) 최악 η', '배율', '주광선 최대 각 [mrad]',
                         '채널별 η(pitch로 자름)', '소자 최대 폭 [µm]'],
                        [[r['candidate_id'], _n(r.get('centre_eta')), _n(r.get('shared_worst_eta')),
                          _n(r.get('shared_matched_worst_eta')), _n(r.get('magnification'), 3), _n(r.get('max_chief_angle_mrad'), 1),
                          _n(r.get('per_channel_eta')), _n(r.get('widest_element_um'), 0)] for r in arr.get('candidates', [])],
                        numeric=(1, 2, 3, 4, 5, 6, 7)))
        sh = arr.get('shared') or {}
        h.append(_table(['채널', '위치 [µm]', 'Target 채널', 'η(공유)', '결상 위치 [µm]', '주광선 각 [mrad]', 'η(결상 위치)'],
                        [[c['channel'], _n(c['offset_um'], 1), c['target_channel'], _n(c['eta_total']), _n(c.get('landing_um'), 1),
                          _n(c.get('chief_angle_mrad'), 2), _n(c['eta_matched'])] for c in sh.get('channels', [])],
                        numeric=(1, 3, 4, 5, 6)))
        per = arr.get('per_channel') or {}
        if per.get('valid'):
            h.append(f'<p>채널별 광학: 가장 넓은 소자 {_n(per.get("widest_element_um"), 0)} µm, pitch로 자른 η {_n(per.get("eta"))}, '
                     f'잘림 손실 {_n(per.get("clip_loss_db"), 2)} dB.</p>')
        if arr.get('crosstalk_bound_db') is not None:
            h.append(f'<p>이웃 Lens로 들어가는 빛 상한 {_n(arr["crosstalk_bound_db"], 1)} dB '
                     '(Target 쪽은 Source Lens 테두리 회절을 포함한 Field).</p>')
        tol = arr.get('tolerance') or {}
        if tol.get('status') == 'Computed':  # P8
            w = tol['worst_channel_loss_db']
            h.append(f'<h3>배열 위치 오차 Monte Carlo ({tol["trials"]}회)</h3>')
            h.append(f'<p>공칭 손실 {_n(tol["nominal_loss_db"], 3)} dB → 최악 채널 손실 p50 {_n(w["p50"], 2)} · p90 {_n(w["p90"], 2)} · '
                     f'p99 {_n(w["p99"], 2)} dB, 전체 채널 p90 {_n(tol["all_channels_loss_db"]["p90"], 2)} dB.</p>')
            h.append(_table(['오차(혼자일 때)', 'σ', '최악 채널 추가 손실 p90 [dB]', '전체 채널 p90 [dB]'],
                            [[c['error'], _n(c['sigma'], 2), _n(c['worst_p90_extra_db'], 3), _n(c['all_p90_extra_db'], 3)]
                             for c in tol.get('contributions', [])], numeric=(1, 2, 3)))
            h.append(f'<p class="meta">{escape(tol.get("meaning", ""))}</p>')
        cb = arr.get('loss_budget') or {}
        if cb.get('status') == 'Computed' and cb.get('channels'):  # P9
            h.append(f'<h3>채널별 dB Budget — 최악 {_n(cb.get("worst_total_db"), 2)} dB (고정 손실 {_n(cb["fixed_db"], 3)} dB)</h3>')
            h.append(_table(['채널', 'Mode [dB]', '위치 오차 p90 [dB]', '고정 [dB]', '합계 [dB]'],
                            [[str(r['channel']), _n(r['mode_db'], 3), _n(r['position_p90_db'], 3), _n(r['fixed_db'], 3),
                              _n(r['total_db'], 3)] for r in cb['channels']], numeric=(0, 1, 2, 3, 4)))
            h.append(f'<p class="meta">{escape(cb.get("meaning", ""))}</p>')
        h.append(f'<p class="meta">{escape(arr.get("meaning", ""))}</p>')

    fab = result.get('fabrication')
    if fab:
        h.append('<h2>4c. 제조 방식 비교 (P7b)</h2>')
        h.append('<p>각 제조 방식을 Source 쪽 또는 Target 쪽 Lens에 썼을 때 가장 좋은 근접장 η(상대 Lens는 다른 방식도 허용)와, '
                 '그 방식으로 Lens를 만들 수 없을 때의 사유입니다. 제약 수치의 출처와 가정 여부는 아래 표에 있습니다.</p>')

        def cell(x):
            if x.get('eta') is not None:
                return (f"{_n(x['eta'])} · {escape(str(x.get('form')))} Ø {_n(x.get('diameter_um'), 0)} µm"
                        f" ↔ {escape(str(x.get('partner')))}")
            return '— ' + escape(str(x.get('reason') or ''))
        h.append(_table(['제조 방식', '분류', '재료', 'Source 쪽', 'Target 쪽'],
                        [[escape(r['label']), escape(r['category']), escape(r['material']), cell(r['source']), cell(r['target'])]
                         for r in fab['comparison']]))
        rows = []
        for p in fab['profiles']:
            limits = '; '.join(f"{k} {v['value']:g} ({v['provenance']})" for k, v in p['limits'].items())
            rows.append([escape(p['label']), escape(', '.join(p['forms'])),
                         escape(f"{p['material']} ({p['material_provenance']})"), escape(limits),
                         escape(' / '.join(sorted({v['source'] for v in p['limits'].values()} | {p['material_source'] or ''}))),
                         escape(p['notes'])])
        h.append('<h3>제조 방식 프로파일과 출처</h3>' + _table(['방식', 'Lens 형태', '재료', '제약', '출처', '비고'], rows))
    h.append('<h2>5. 도면</h2>')
    for name, svg in figures:
        h.append(f'<div class="fig">{svg}</div>')
    h.append(f'<div class="fig">{drawing_svg}</div>')

    guidance = result.get('guidance') or []
    if guidance:
        h.append('<h2>6. 해석과 안내</h2><ul>' + ''.join(f'<li>[{escape(g.get("phase", ""))}] {escape(g.get("message", ""))}</li>'
                                                     for g in guidance) + '</ul>')
    h.append('<h2>7. 가정과 계산하지 않은 것</h2>')
    rows = []
    for name, port in asm.document['ports'].items():
        for what, ev in (port.get('evidence') or {}).items():
            rows.append([name, what, ev.get('provenance', ''), ev.get('source', '')])
    if rows:
        h.append('<h3>입력 근거</h3>' + _table(['Port', '항목', '구분', '출처'], rows))
    h.append('<h3>한계</h3><ul>' + ''.join(f'<li>{escape(x)}</li>' for x in result.get('limitations') or []) + '</ul>')
    h.append('<h3>계산하지 않은 것</h3><ul>' + ''.join(f'<li>{escape(x)}</li>' for x in result.get('uncomputed') or []) + '</ul>')
    h.append('<p class="meta">η는 Scalar Mode Overlap이며 Total Coupling이 아니다. 형상은 개념 설계이며 특허성·FTO는 판단하지 않는다.</p>')
    h.append('</body></html>')
    return ''.join(h)
