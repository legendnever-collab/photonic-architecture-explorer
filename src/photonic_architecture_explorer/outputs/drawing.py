"""P5: dimensioned drawing sheet (SVG) of one designed candidate.

Main view onto the plane of the optical path with chained beam-path dimensions, Port-to-Port offsets and incidence
angles; a plan view; a parts table keyed by the same reference numerals as the patent figures; notes and a title
block. Lengths are true 3-D lengths in mm. The sheet is a conceptual layout, not a manufacturing drawing.
"""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

import numpy as np

from .assembly import Assembly, interferences
from .figures import THIN, _fmt, _labels, draw_parts, views

SW, SH = 1600, 1131  # A3 landscape proportion
FONT = '"Arial Narrow", Arial, "Malgun Gothic", sans-serif'


def _t(x, y, text, size=14, anchor='start', weight=None, rotate=None):
    extra = f' font-weight="{weight}"' if weight else ''
    if rotate is not None:
        extra += f' transform="rotate({_fmt(rotate)} {_fmt(x)} {_fmt(y)})"'
    return f'<text x="{_fmt(x)}" y="{_fmt(y)}" font-size="{size}" text-anchor="{anchor}"{extra}>{escape(str(text))}</text>'


def _arrowhead(p, v):
    v = v / np.linalg.norm(v)
    n = np.array([-v[1], v[0]])
    a, b = p - v * 10 + n * 3.2, p - v * 10 - n * 3.2
    return f'<polygon points="{_fmt(p[0])},{_fmt(p[1])} {_fmt(a[0])},{_fmt(a[1])} {_fmt(b[0])},{_fmt(b[1])}" fill="#000"/>'


def _dimension(a, b, offset, text):
    """Aligned dimension between screen points a and b, drawn `offset` px to the left of a → b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    v = b - a
    length = np.linalg.norm(v)
    if length < 1e-6:
        return []
    u = v / length
    n = np.array([u[1], -u[0]]) * np.sign(offset)
    off = abs(offset)
    pa, pb = a + n * off, b + n * off
    out = [f'<line x1="{_fmt(a[0] + n[0] * 4)}" y1="{_fmt(a[1] + n[1] * 4)}" x2="{_fmt(pa[0] + n[0] * 5)}" y2="{_fmt(pa[1] + n[1] * 5)}" stroke="#000" stroke-width="0.6"/>',
           f'<line x1="{_fmt(b[0] + n[0] * 4)}" y1="{_fmt(b[1] + n[1] * 4)}" x2="{_fmt(pb[0] + n[0] * 5)}" y2="{_fmt(pb[1] + n[1] * 5)}" stroke="#000" stroke-width="0.6"/>',
           f'<line x1="{_fmt(pa[0])}" y1="{_fmt(pa[1])}" x2="{_fmt(pb[0])}" y2="{_fmt(pb[1])}" stroke="#000" stroke-width="0.7"/>']
    if length > 26:
        out += [_arrowhead(pa, pa - pb), _arrowhead(pb, pb - pa)]
    mid = (pa + pb) / 2 + n * 9
    angle = math.degrees(math.atan2(u[1], u[0]))
    if angle > 90:
        angle -= 180
    if angle < -90:
        angle += 180
    out.append(_t(mid[0], mid[1] + 4, text, 13, 'middle', rotate=angle))
    return out


def _main_view(asm: Assembly, box):
    rotation = views(asm)[1][2]  # onto the fold plane
    cv = draw_parts(asm, rotation, box, beam_dash='12 3 2 3')
    body = [svg for _, svg in sorted(cv.items, key=lambda x: x[0])]
    pts = cv.xy(asm.path)
    centre = pts.mean(axis=0)
    dims = []
    for seg, a, b in zip(asm.segments, pts[:-1], pts[1:]):
        if np.linalg.norm(b - a) < 45:
            continue
        mid = (a + b) / 2
        u = (b - a) / np.linalg.norm(b - a)
        left = np.array([u[1], -u[0]])
        sign = 1 if np.dot(left, mid - centre) >= 0 else -1  # dimension on the outer side of the path
        dims += _dimension(a, b, sign * 34, f'{seg["length_mm"]:.3f}')
    # Port-to-Port offsets in the view frame
    src, tgt = asm.part('source').meta['position_mm'], asm.part('target').meta['position_mm']
    ps, pt = cv.xy(src), cv.xy(tgt)
    d = (np.asarray(tgt) - np.asarray(src))
    dx, dy = d @ rotation[0], d @ rotation[1]
    x0, y0, x1, y1 = box
    ext = lambda a, b: f'<line x1="{_fmt(a[0])}" y1="{_fmt(a[1])}" x2="{_fmt(b[0])}" y2="{_fmt(b[1])}" stroke="#000" stroke-width="0.5" stroke-dasharray="2 3"/>'  # noqa: E731
    if abs(pt[0] - ps[0]) > 20:
        y = y1 + 10
        dims += [ext(ps, (ps[0], y + 6)), ext(pt, (pt[0], y + 6))]
        dims += _dimension(np.array([ps[0], y]), np.array([pt[0], y]), 1 if pt[0] > ps[0] else -1, f'ΔX′ {abs(dx):.3f}')
    if abs(pt[1] - ps[1]) > 20:
        x = x0 - 10
        dims += [ext(ps, (x - 6, ps[1])), ext(pt, (x - 6, pt[1]))]
        dims += _dimension(np.array([x, ps[1]]), np.array([x, pt[1]]), -1 if pt[1] < ps[1] else 1, f'ΔY′ {abs(dy):.3f}')
    for part in asm.of_kind('mirror'):
        p = cv.xy(part.meta['vertex_mm'])
        dims.append(f'<circle cx="{_fmt(p[0])}" cy="{_fmt(p[1])}" r="2.5" fill="#000"/>')
        q = p + (p - centre) / max(np.linalg.norm(p - centre), 1) * 22
        dims.append(_t(q[0], q[1] + 4, f'θi {part.meta["incidence_deg"]:.1f}°', 13, 'middle'))
    anchors = [(p.numeral, p.anchor if p.kind != 'mirror' else np.asarray(p.meta['grid_mm'])[0][len(p.meta['grid_mm'][0]) // 2])
               for p in asm.parts if p.kind != 'beam']
    labels = _labels(cv, asm, anchors)
    balloons = []
    for svg in labels:  # numerals in circles (balloons), as on assembly drawings
        if svg.startswith('<text'):
            x = float(svg.split('x="')[1].split('"')[0])
            y = float(svg.split('y="')[1].split('"')[0]) - 7
            balloons.append(f'<circle cx="{_fmt(x)}" cy="{_fmt(y)}" r="15" fill="#fff" stroke="#000" stroke-width="{THIN}"/>')
            balloons.append(svg.replace('font-size="19"', 'font-size="15"').replace(f'y="{_fmt(y + 7)}"', f'y="{_fmt(y + 5)}"'))
        else:
            balloons.append(svg)
    axes = rotation[:2]
    names = ['X', 'Y', 'Z']
    axis_text = []
    for vec, label in ((axes[0], '→ X′'), (axes[1], '↑ Y′')):
        comp = ' '.join(f'{c:+.2f}{n}' for c, n in zip(vec, names) if abs(c) > 1e-6)
        axis_text.append(f'{label} = {comp}')
    return body + dims + balloons, axis_text


def _plan_view(asm: Assembly, box):
    rotation = views(asm)[2][2]
    cv = draw_parts(asm, rotation, box, beam_dash='12 3 2 3')
    body = [svg for _, svg in sorted(cv.items, key=lambda x: x[0])]
    for part in asm.of_kind('mirror'):  # sagittal aperture
        m = part.meta
        v, s = np.asarray(m['vertex_mm']), np.asarray(m['s_axis'])
        a, b = cv.xy(v - s * m['half_aperture_ts_mm'][1]), cv.xy(v + s * m['half_aperture_ts_mm'][1])
        if np.linalg.norm(b - a) > 30:
            body += _dimension(a, b, 26, f'{2 * m["half_aperture_ts_mm"][1]:.3f}')
    return body


def _row(numeral, name, position, axis, optics, aperture, angle, note):
    return [str(numeral), name, position, axis, optics, aperture, angle, note]


def _vec(v, digits=3):
    return '(' + ', '.join(f'{x:.{digits}f}' for x in v) + ')'


def _surface_kind(m):
    if m['flat']:
        return '평면'
    signs = {(k > 0) - (k < 0) for k in m['curvature_ts_per_m'] if abs(k) > 1e-9}
    if signs == {1}:
        return '오목(+R, 빛 쪽으로 오목)'
    if signs == {-1}:
        return '볼록(−R)'
    if signs == {1, -1}:
        return '안장형(t·s 부호 반대)'
    return '원통형(한 축만 곡률)'


def parts_rows(asm: Assembly):
    rows = []
    for part in sorted(asm.parts, key=lambda p: p.numeral):
        m = part.meta
        if part.kind in ('source', 'target'):
            port = asm.document['ports'][part.kind]
            mfd = port.get('mfd_um') or []
            mfd = f", MFD {' × '.join(_fmt(v) for v in mfd)} µm" if mfd else ''
            rows.append(_row(part.numeral, part.name_ko, _vec(m['position_mm']), _vec(m['direction']), '—', '—', '—',
                             f"{port.get('label', '')}{mfd}"))
        elif part.kind == 'body':
            if m.get('shape') == 'cylinder':
                rows.append(_row(part.numeral, part.name_ko, _vec(m['start_mm']), _vec(m['axis']), '—',
                                 f'Ø {2 * m["radius_mm"]:.3f}', '—', '길이 생략(무한)' if m.get('unlimited') else f'길이 {m["length_mm"]:.3f}'))
            else:
                rows.append(_row(part.numeral, part.name_ko, _vec(m['center_mm']), _vec(m['axes'][0]), '—',
                                 f'{2 * m["half_mm"][2]:.3f} × {2 * m["half_mm"][1]:.3f}', '—',
                                 '뒤 공간 전체(일부만 그림)' if m.get('kind') == 'halfspace' else 'Chip'))
        elif part.kind == 'lens':
            if m.get('kind') == 'cylindrical':
                rows.append(_row(part.numeral, part.name_ko, _vec(m['curved_vertex_mm']), _vec(m['axis']),
                                 f'f {m["focal_length_um"] / 1000:.3f} (굴절 축 {_vec(m["profile_axis"], 2)})',
                                 f'{2 * m["clear_radius_um"] / 1000:.3f} × {2 * m["half_length_um"] / 1000:.3f}', '—',
                                 f'{m["material"]}, 두께 {m["thickness_um"] / 1000:.3f}, 곡면 꼭짓점 기준, 구면 원통'))
            else:
                rows.append(_row(part.numeral, part.name_ko, _vec(m['flat_vertex_mm']), _vec(m['axis']),
                                 f'f {m["focal_length_um"] / 1000:.3f}', f'Ø {2 * m["clear_radius_um"] / 1000:.3f}', '—',
                                 f'{m["material"]}, 두께 {m["thickness_um"] / 1000:.3f}, 평면 꼭짓점 기준'))
        elif part.kind == 'mirror':
            r = ['∞' if not k or not math.isfinite(k) else f'{k:.3f}' for k in m['radius_of_curvature_ts_mm']] \
                if not m['flat'] else ['∞', '∞']
            rows.append(_row(part.numeral, part.name_ko, _vec(m['vertex_mm']), _vec(m['normal']),
                             f'R_t {r[0]} / R_s {r[1]}', f'{2 * m["half_aperture_ts_mm"][0]:.3f} × {2 * m["half_aperture_ts_mm"][1]:.3f}',
                             f'{m["incidence_deg"]:.2f}°', _surface_kind(m)))
        elif part.kind == 'block':
            rows.append(_row(part.numeral, part.name_ko, _vec(m['surface_point_mm']), _vec(m['normal']), f'n {m["index"]:.4f}',
                             '—', '—', f'두께 {m["thickness_mm"]:.3f}'))
    return rows


HEAD = ['부호', '구성', '위치 X, Y, Z [mm]', '축 / 법선', '광학 [mm]', '크기 [mm] (t × s)', '입사각', '비고']
WIDTHS = [48, 190, 230, 200, 210, 170, 70, 400]


def _table(rows, x, y):
    out = []
    h = 24
    xs = np.concatenate([[x], x + np.cumsum(WIDTHS)])
    out.append(f'<rect x="{x}" y="{y}" width="{sum(WIDTHS)}" height="{h}" fill="#f2f2f2" stroke="#000" stroke-width="0.8"/>')
    for i, head in enumerate(HEAD):
        out.append(_t(xs[i] + 5, y + 17, head, 13, weight=700))
    for r, row in enumerate(rows):
        yy = y + h * (r + 1)
        out.append(f'<rect x="{x}" y="{yy}" width="{sum(WIDTHS)}" height="{h}" fill="#fff" stroke="#000" stroke-width="0.5"/>')
        for i, cell in enumerate(row):
            out.append(_t(xs[i] + 5, yy + 17, cell, 13))
    for xv in xs:
        out.append(f'<line x1="{_fmt(xv)}" y1="{y}" x2="{_fmt(xv)}" y2="{y + h * (len(rows) + 1)}" stroke="#000" stroke-width="0.5"/>')
    return out, y + h * (len(rows) + 1)


def _metrics(asm: Assembly):
    m = asm.candidate.get('metrics', {})
    final = m.get('corrected_nonparaxial_overlap')
    if final is None:
        final = m.get('nonparaxial_overlap')
    parts = [f"η(근축) {m.get('normalized_mode_overlap', 0):.4f}"]
    if m.get('nonparaxial_overlap') is not None:
        label = '근접장' if asm.candidate.get('wave_check') else '비근축'
        parts.append(f"η({label}) {m['nonparaxial_overlap']:.4f}")
    if final is not None and final != m.get('nonparaxial_overlap'):
        parts.append(f'η(보정 후) {final:.4f}')
    return ' · '.join(parts)


def sheet(asm: Assembly, version='', date=''):
    body = [f'<rect x="0" y="0" width="{SW}" height="{SH}" fill="#fff"/>',
            f'<rect x="20" y="20" width="{SW - 40}" height="{SH - 40}" fill="none" stroke="#000" stroke-width="1.6"/>']
    main, axis_text = _main_view(asm, (110, 80, 1000, 600))
    body += main
    body.append(_t(110, 58, '정면도 — 광로 평면 (View onto the optical-path plane)', 15, weight=700))
    body.append(_t(110, 668, ' · '.join(axis_text), 12))
    body += _plan_view(asm, (1080, 90, 1560, 420))
    body.append(_t(1080, 58, '평면도 — 광로 평면에 수직 (Plan view)', 15, weight=700))
    body.append('<line x1="1050" y1="40" x2="1050" y2="680" stroke="#000" stroke-width="0.6" stroke-dasharray="4 4"/>')
    table, bottom = _table(parts_rows(asm), 40, 700)
    body += table
    notes = ['1. 치수 단위 mm, 각도 °. 길이는 주광선 꼭짓점 사이의 3D 실제 길이. 척도 NTS.',
             '2. 반사면 곡률은 꼭짓점 2차 근사. Freeform 보정 Sag와 Lens 비구면 Sag는 결과 JSON(pae.result/1)에 있음.',
             '3. 크기(Aperture)는 Beam 1/e² 반경 × 계수로 정한 개념 크기. 기판 두께·지지 구조는 설계값이 아님.',
             '4. Port 몸체(광섬유·칩)는 일부만 그림. 위치는 Port 기준면 중심.']
    clash = interferences(asm)
    trim = [f'{a}–{b}' for a, b, kind in clash if kind == 'trim']
    lit = [f'{a}–{b}' for a, b, kind in clash if kind == 'lit']
    if trim:
        notes.append(f'{len(notes) + 1}. 반사면 Patch 교차: ' + ', '.join(trim)
                     + ' — 교선이 빛 닿는 영역(1/e² × 2.63) 밖이므로 교선을 따라 절단하거나 일체형으로 제작.')
    if lit:
        notes.append(f'{len(notes) + 1}. 반사면 Patch 교차: ' + ', '.join(lit)
                     + ' — 교선이 빛 닿는 영역을 지남. 크기·위치 재검토 필요.')
    y = max(bottom + 26, 900)
    body.append(_t(40, y, '주기 (Notes)', 14, weight=700))
    for i, line in enumerate(notes):
        body.append(_t(40, y + 22 * (i + 1), line, 13))
    # title block
    tx, ty, tw, th = 1040, 945, 520, 150
    body.append(f'<rect x="{tx}" y="{ty}" width="{tw}" height="{th}" fill="#fff" stroke="#000" stroke-width="1.2"/>')
    rows = [('제목', asm.title), ('후보', f'{asm.candidate["id"]} ({asm.family})'), ('결합', _metrics(asm)),
            ('파장', f'{_fmt(asm.wavelength_nm)} nm · 좌표 World XYZ [mm]'),
            ('작성', f'Photonic Architecture Explorer {version} · {date} · 개념 설계(Conceptual Geometry)')]
    for i, (k, v) in enumerate(rows):
        yy = ty + 30 * i
        if i:
            body.append(f'<line x1="{tx}" y1="{yy}" x2="{tx + tw}" y2="{yy}" stroke="#000" stroke-width="0.5"/>')
        body.append(_t(tx + 8, yy + 20, k, 13, weight=700))
        body.append(_t(tx + 60, yy + 20, v if len(str(v)) < 80 else str(v)[:77] + '…', 13))
    body.append(f'<line x1="{tx + 52}" y1="{ty}" x2="{tx + 52}" y2="{ty + th}" stroke="#000" stroke-width="0.5"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SW} {SH}" width="{SW}" height="{SH}" '
            f'font-family=\'{FONT}\' data-drawing="dimensions">' + ''.join(body) + '</svg>')
