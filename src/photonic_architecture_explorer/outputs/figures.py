"""P5: patent-style figure set (black line drawings with reference numerals) for one designed candidate.

FIG. 1 axonometric view, FIG. 2 view onto the fold plane, FIG. 3 view across it, FIG. 4 unfolded beam envelope.
The drawings follow common patent-drawing practice: white background, black lines of uniform weight, no shading or
colour, reference numerals with leader lines, and no explanatory text inside the views (the numeral list and the
brief description of the drawings are produced separately as text).
"""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

import numpy as np

from .assembly import Assembly

W, H = 1000, 720
MARGIN = 90
FONT = 'Arial, "Malgun Gothic", sans-serif'
STROKE = 1.4
THIN = 0.9


def _fmt(x):
    return f'{x:.2f}'.rstrip('0').rstrip('.')


def views(asm: Assembly):
    """(figure number, key, rotation rows right/up/toward, Korean and English descriptions).

    The side view looks along the fold-plane normal; world +Z is kept pointing up whenever it lies near that plane, so
    that a vertical fibre is drawn vertical. The plan view looks down the side view's up axis; the perspective view
    looks obliquely from above and in front.
    """
    e1, e2, e3 = asm.frame
    n = e3
    z = np.array([0.0, 0.0, 1.0])
    up = z - n * (z @ n)
    if np.linalg.norm(up) < 0.3:
        up = e2.copy()
    up /= np.linalg.norm(up)
    right = np.cross(up, n)
    side = np.vstack([right, up, n])
    top = np.vstack([right, -n, up])
    toward = n * 0.78 - right * 0.36 + up * 0.52
    toward /= np.linalg.norm(toward)
    iso_up = up - toward * (up @ toward)
    iso_up /= np.linalg.norm(iso_up)
    iso = np.vstack([np.cross(iso_up, toward), iso_up, toward])
    return [
        (1, 'perspective', iso, '사시도', 'perspective (axonometric) view'),
        (2, 'side', side, '광로 평면에서 본 측면도', 'side view onto the plane of the optical path'),
        (3, 'top', top, '광로 평면에 수직한 방향에서 본 평면도', 'plan view across the plane of the optical path'),
    ]


def _densify(pts, step=6.0):
    out = [pts[:1]]
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(int(np.linalg.norm(b - a) / step), 1)
        out.append(a + np.outer(np.arange(1, n + 1) / n, b - a))
    return np.vstack(out)


class _Canvas:
    def __init__(self, rotation, points, box=None):
        self.R = rotation
        self.box = box or (MARGIN, MARGIN, W - MARGIN, H - MARGIN - 40)
        x0, y0, x1, y1 = self.box
        uv = points @ rotation[:2].T
        lo, hi = uv.min(axis=0), uv.max(axis=0)
        span = np.maximum(hi - lo, 1e-6)
        self.k = min((x1 - x0) / span[0], (y1 - y0) / span[1])
        self.center = (lo + hi) / 2
        self.mid = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        self.items = []
        self.drawn = []  # projected polylines, for label placement

    def xy(self, p):
        uv = (np.asarray(p, float) @ self.R[:2].T - self.center) * self.k
        return np.column_stack([self.mid[0] + uv[..., 0], self.mid[1] - uv[..., 1]]) if uv.ndim == 2 else \
            np.array([self.mid[0] + uv[0], self.mid[1] - uv[1]])

    def depth(self, p):
        return float(np.mean(np.asarray(p, float).reshape(-1, 3) @ self.R[2]))

    def poly(self, p, fill='none', width=STROKE, closed=False, dash=None, depth=0.0):
        pts = self.xy(np.asarray(p, float))
        if width:
            self.drawn.append(_densify(pts))
        d = ' '.join(f'{_fmt(x)},{_fmt(y)}' for x, y in pts)
        tag = 'polygon' if closed else 'polyline'
        extra = f' stroke-dasharray="{dash}"' if dash else ''
        self.items.append((depth, f'<{tag} points="{d}" fill="{fill}" stroke="#000" stroke-width="{width}" '
                                  f'stroke-linejoin="round" stroke-linecap="round"{extra}/>'))


def _hull(pts):
    pts = sorted(map(tuple, np.round(pts, 6)))
    if len(pts) < 3:
        return np.array(pts)

    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    lower, upper = half(pts), half(reversed(pts))
    return np.array(lower[:-1] + upper[:-1])


def _cylinder(cv: _Canvas, meta, depth):
    a = np.asarray(meta['axis'])
    start = np.asarray(meta['start_mm'])
    end = start + a * meta['length_mm']
    r = meta['radius_mm']
    toward = cv.R[2]
    off = np.cross(a, toward)
    if np.linalg.norm(off) < 1e-9:  # looking down the axis: just a circle
        off = np.asarray(meta['t_axis'])
    off = off / np.linalg.norm(off) * r
    t, s = np.asarray(meta['t_axis']), np.asarray(meta['s_axis'])
    ang = np.linspace(0, 2 * math.pi, 73)
    ring = lambda c: c + r * (np.outer(np.cos(ang), t) + np.outer(np.sin(ang), s))  # noqa: E731
    quad = np.vstack([start + off, end + off, end - off, start - off])
    cv.poly(quad, fill='#fff', width=0, closed=True, depth=depth)
    cv.poly(np.vstack([start + off, end + off]), depth=depth + 1e-9)
    cv.poly(np.vstack([start - off, end - off]), depth=depth + 1e-9)
    near_end, far_end = (end, start) if a @ toward > 0 else (start, end)
    cv.poly(ring(near_end), fill='#fff', closed=True, depth=depth + 2e-9)
    far = ring(far_end)
    visible = (far - far_end) @ toward > -1e-12
    if visible.any():
        idx = np.where(visible)[0]
        runs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
        for run in runs:
            if len(run) > 1:
                cv.poly(far[run], depth=depth + 2e-9)


def _box(cv: _Canvas, part, depth):
    center = np.asarray(part.meta['center_mm'])
    toward = cv.R[2]
    for face in part.faces:
        normal = face[:-1].mean(axis=0) - center
        if normal @ toward > 1e-12:
            cv.poly(face, fill='#fff', closed=True, depth=depth)


def _arrow(cv: _Canvas, a, b, depth):
    pa, pb = cv.xy(a), cv.xy(b)
    v = pb - pa
    n = np.linalg.norm(v)
    if n < 30:
        return
    v /= n
    tip = pa + v * (n / 2 + 6)
    left = tip - v * 11 + np.array([-v[1], v[0]]) * 4.5
    right = tip - v * 11 - np.array([-v[1], v[0]]) * 4.5
    pts = ' '.join(f'{_fmt(x)},{_fmt(y)}' for x, y in (tip, left, right))
    cv.items.append((depth, f'<polygon points="{pts}" fill="#000" stroke="none"/>'))


def _labels(cv: _Canvas, asm: Assembly, anchors):
    """Reference numerals with leader lines. Each numeral takes the free spot around its element that is farthest
    from the drawn lines, the other numerals and the other elements (greedy, in order of the most crowded first)."""
    lines = np.vstack(cv.drawn) if cv.drawn else np.zeros((0, 2))
    points = [(numeral, cv.xy(point)) for numeral, point in anchors]
    centre = cv.mid
    x0, y0, x1, y1 = cv.box
    taken, out = [], []

    def crowd(p):
        return sum(np.linalg.norm(q - p) < 60 for _, q in points)
    for numeral, p in sorted(points, key=lambda x: -crowd(x[1])):
        best, best_cost = None, None
        for radius in (55, 75, 100, 130):
            for k in range(24):
                a = 2 * math.pi * k / 24
                q = p + radius * np.array([math.cos(a), math.sin(a)])
                if not (x0 - 60 < q[0] < x1 + 60 and y0 - 60 < q[1] < y1 + 35):
                    continue
                d_line = np.min(np.linalg.norm(lines - q, axis=1)) if len(lines) else 1e3
                d_label = min((np.linalg.norm(q - t) for t in taken), default=1e3)
                d_anchor = min((np.linalg.norm(q - o) for n, o in points if n != numeral), default=1e3)
                outward = np.dot((q - p) / radius, (p - centre) / max(np.linalg.norm(p - centre), 1))
                cost = (radius * 0.15 + 300 * max(0, 22 - d_line) + 400 * max(0, 44 - d_label)
                        + 200 * max(0, 40 - d_anchor) - 12 * outward)
                if best_cost is None or cost < best_cost:
                    best, best_cost = q, cost
        q = best if best is not None else p + np.array([0, -60])
        taken.append(q)
        v = p - q
        n = np.linalg.norm(v)
        start = q + v / n * 14
        ctrl = (start + p) / 2 + np.array([-v[1], v[0]]) / max(n, 1) * 10  # a gently curved leader, as is customary
        out.append(f'<path d="M{_fmt(start[0])},{_fmt(start[1])} Q{_fmt(ctrl[0])},{_fmt(ctrl[1])} {_fmt(p[0])},{_fmt(p[1])}" '
                   f'fill="none" stroke="#000" stroke-width="{THIN}"/>')
        out.append(f'<text x="{_fmt(q[0])}" y="{_fmt(q[1] + 7)}" text-anchor="middle" font-size="19">{numeral}</text>')
    return out


def _sheet(body, number):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'font-family=\'{FONT}\' data-figure="{number}">'
            f'<rect x="0" y="0" width="{W}" height="{H}" fill="#fff"/>' + ''.join(body)
            + f'<text x="{W / 2}" y="{H - 24}" text-anchor="middle" font-size="22" font-weight="700">FIG. {number}</text></svg>')


def _anchor(part, asm):
    if part.kind == 'beam':
        lengths = [s['length_mm'] for s in asm.segments]
        seg = asm.segments[int(np.argmax(lengths))]
        return (np.asarray(seg['start_mm']) * 0.6 + np.asarray(seg['end_mm']) * 0.4)
    if part.kind == 'mirror':
        return np.asarray(part.meta['grid_mm'])[0][len(part.meta['grid_mm'][0]) // 2]  # the patch edge
    if part.kind == 'lens':
        return np.asarray(part.edges[0])[len(part.edges[0]) // 4]
    return np.asarray(part.anchor)


def draw_parts(asm: Assembly, rotation, box=None, beam_dash='10 4 2 4'):
    """A canvas with every part drawn (painter's order) and the chief ray; `box` = (x0, y0, x1, y1) drawing area."""
    pts = [asm.path] + [e for p in asm.parts for e in p.edges] + [f for p in asm.parts for f in p.faces]
    pts += [np.vstack([np.asarray(p.meta['start_mm']), np.asarray(p.meta['start_mm']) + np.asarray(p.meta['axis']) * p.meta['length_mm']])
            for p in asm.parts if p.meta.get('shape') == 'cylinder']
    cv = _Canvas(rotation, np.vstack(pts), box)
    for part in asm.parts:
        if part.kind == 'beam':
            continue
        depth = cv.depth(np.vstack(part.edges + part.faces) if part.edges or part.faces else part.anchor)
        if part.meta.get('shape') == 'cylinder':
            _cylinder(cv, part.meta, depth)
        elif part.kind == 'block':  # transparent substrate: outline only, drawn first so the parts inside stay visible
            for face in part.faces:
                cv.poly(face, width=THIN, depth=-1e9)
        elif part.meta.get('shape') == 'box':
            _box(cv, part, depth)
        elif part.kind == 'mirror':
            front, back = part.faces[-1], part.faces[-2]
            hull = _hull(cv.xy(np.vstack([front, back])))
            cv.items.append((depth, '<polygon points="' + ' '.join(f'{_fmt(x)},{_fmt(y)}' for x, y in hull)
                             + f'" fill="#fff" stroke="#000" stroke-width="{STROKE}" stroke-linejoin="round"/>'))
            cv.drawn.append(_densify(np.vstack([hull, hull[:1]])))
            normal = np.asarray(part.meta['normal'])
            face = front if normal @ cv.R[2] > 0 else back
            cv.poly(face, width=STROKE, depth=depth + 1e-9)
            if normal @ cv.R[2] > 0:
                for e in part.edges[2:4]:  # mid-lines that show the curvature of the reflecting face
                    cv.poly(e, width=THIN, depth=depth + 2e-9)
        elif part.kind == 'lens':
            areas = []
            for sec in part.edges[:2]:
                q = cv.xy(sec)
                areas.append(abs(np.sum(q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1])) / 2)
            main = part.edges[int(np.argmax(areas))]
            cv.poly(main, fill='#fff', closed=True, depth=depth)
            for ring in part.edges[2:]:
                cv.poly(ring, width=THIN, depth=depth + 1e-9)
        else:  # the Port end faces
            for e in part.edges:
                cv.poly(e, width=THIN, depth=depth)
    top = max((d for d, _ in cv.items), default=0) + 1
    cv.poly(asm.path, width=THIN, depth=top, dash=beam_dash)  # chief ray: chain line
    for seg in asm.segments:
        _arrow(cv, np.asarray(seg['start_mm']), np.asarray(seg['end_mm']), top + 1)
    return cv


def projected(asm: Assembly, number, rotation):
    cv = draw_parts(asm, rotation)
    body = [svg for _, svg in sorted(cv.items, key=lambda x: x[0])]
    seen = set()
    anchors = []
    for part in asm.parts:
        if part.numeral not in seen:
            anchors.append((part.numeral, _anchor(part, asm)))
            seen.add(part.numeral)
    body += _labels(cv, asm, anchors)
    return _sheet(body, number)


def envelope(asm: Assembly, number=4):
    """Unfolded 1/e² beam radius along the optical path, both principal axes, with element positions."""
    samples = asm.beam
    if not samples:
        return None
    z = np.array([s['distance_mm'] for s in samples])
    wt = np.array([s['radius_t_um'] for s in samples])
    ws = np.array([s['radius_s_um'] for s in samples])
    x0, x1, y0, y1 = 120, W - 60, 90, H - 150
    zmax = max(z.max(), 1e-6)
    wmax = max(wt.max(), ws.max()) * 1.15
    X = lambda v: x0 + (x1 - x0) * v / zmax  # noqa: E731
    Y = lambda v: (y0 + y1) / 2 - (y1 - y0) / 2 * v / wmax  # noqa: E731
    body = [f'<line x1="{x0}" y1="{(y0 + y1) / 2}" x2="{x1}" y2="{(y0 + y1) / 2}" stroke="#000" stroke-width="{THIN}" stroke-dasharray="10 4 2 4"/>',
            f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" stroke="#000" stroke-width="{THIN}"/>']
    for w, dash in ((wt, None), (ws, '6 4')):
        for sign in (1, -1):
            pts = ' '.join(f'{_fmt(X(a))},{_fmt(Y(sign * b))}' for a, b in zip(z, w))
            extra = f' stroke-dasharray="{dash}"' if dash else ''
            body.append(f'<polyline points="{pts}" fill="none" stroke="#000" stroke-width="{STROKE}"{extra}/>')
    # element positions along the unfolded path: cumulative length at every path vertex
    cumulative = np.concatenate([[0.0], np.cumsum([s['length_mm'] for s in asm.segments])])
    marks = []
    by_vertex = {}
    for part in asm.parts:
        if part.kind == 'mirror':
            by_vertex[tuple(np.round(part.meta['vertex_mm'], 9))] = part.numeral
        if part.kind == 'lens':
            by_vertex[tuple(np.round(part.meta['flat_vertex_mm'], 9))] = part.numeral
    for i, point in enumerate(asm.path):
        key = tuple(np.round(point, 9))
        if i == 0:
            marks.append((cumulative[i], 10))
        elif i == len(asm.path) - 1:
            marks.append((cumulative[i], 20))
        elif key in by_vertex:
            marks.append((cumulative[i], by_vertex[key]))
    last = -1e9
    for zc, numeral in marks:
        x = X(zc)
        body.append(f'<line x1="{_fmt(x)}" y1="{y0}" x2="{_fmt(x)}" y2="{y1}" stroke="#000" stroke-width="{THIN}" stroke-dasharray="3 3"/>')
        dy = 22 if x - last < 34 else 0
        body.append(f'<text x="{_fmt(x)}" y="{y0 - 14 - dy}" text-anchor="middle" font-size="19">{numeral}</text>')
        last = x
    for frac in (0, 0.5, 1):
        v = frac * zmax
        body.append(f'<text x="{_fmt(X(v))}" y="{y1 + 26}" text-anchor="middle" font-size="15">{_fmt(round(v, 2))}</text>')
    for frac in (-1, 0, 1):
        v = frac * wmax / 1.15
        body.append(f'<text x="{x0 - 10}" y="{_fmt(Y(v) + 5)}" text-anchor="end" font-size="15">{_fmt(round(abs(v), 1))}</text>')
    body.append(f'<text x="{(x0 + x1) / 2}" y="{y1 + 56}" text-anchor="middle" font-size="16">z (mm)</text>')
    body.append(f'<text x="{x0 - 62}" y="{(y0 + y1) / 2}" text-anchor="middle" font-size="16" '
                f'transform="rotate(-90 {x0 - 62} {(y0 + y1) / 2})">w (µm)</text>')
    body.append(f'<line x1="{x1 - 220}" y1="{y1 + 80}" x2="{x1 - 180}" y2="{y1 + 80}" stroke="#000" stroke-width="{STROKE}"/>'
                f'<text x="{x1 - 172}" y="{y1 + 85}" font-size="15">w_t</text>'
                f'<line x1="{x1 - 120}" y1="{y1 + 80}" x2="{x1 - 80}" y2="{y1 + 80}" stroke="#000" stroke-width="{STROKE}" stroke-dasharray="6 4"/>'
                f'<text x="{x1 - 72}" y="{y1 + 85}" font-size="15">w_s</text>')
    return _sheet(body, number)


def figure_set(asm: Assembly):
    """[(file name, svg)] plus the numeral list and the brief description of the drawings (Korean and English)."""
    out = []
    described = []
    for number, key, rotation, ko, en in views(asm):
        out.append((f'FIG{number}_{key}.svg', projected(asm, number, rotation)))
        described.append((number, ko, en, True))
    env = envelope(asm, len(out) + 1)
    if env:
        out.append((f'FIG{len(out) + 1}_beam_envelope.svg', env))
        described.append((len(out), '광로를 펼친 상태에서 광 빔의 1/e² 반경(w_t 실선, w_s 점선)을 나타낸 그래프',
                          'graph of the 1/e² beam radius along the unfolded optical path (w_t solid, w_s dashed)', False))
    return out, numerals_text(asm, described)


def _topic(number):
    """Korean topic particle after a number read in Sino-Korean (일은, 이는, 삼은, 사는 …)."""
    return '는' if number % 10 in (2, 4, 5, 9) else '은'


def numerals_text(asm: Assembly, described):
    name = asm.title
    lines = [f'# {escape(name)} — 도면 설명 / Description of the drawings', '',
             f'후보 `{asm.candidate["id"]}`, Family `{asm.family}`, 파장 {_fmt(asm.wavelength_nm)} nm.', '',
             '## 도면의 간단한 설명', '']
    for number, ko, en, view in described:
        lines.append(f'- 도 {number}{_topic(number)} 일 실시예에 따른 광 결합 구조의 {ko}이다.' if view
                     else f'- 도 {number}{_topic(number)} 일 실시예에 따른 {ko}이다.')
    lines += ['', '## Brief description of the drawings', '']
    for number, ko, en, view in described:
        lines.append(f'- FIG. {number} is a {en} of an optical coupling structure according to an embodiment.' if view
                     else f'- FIG. {number} is a {en} according to an embodiment.')
    lines += ['', '## 부호의 설명 / Reference numerals', '', '| 부호 | 구성 | Element |', '|---|---|---|']
    seen = set()
    for part in sorted(asm.parts, key=lambda p: p.numeral):
        if part.numeral in seen:
            continue
        seen.add(part.numeral)
        lines.append(f'| {part.numeral} | {part.name_ko} | {part.name_en} |')
    lines += ['', '도면의 형상은 개념 설계(Conceptual Geometry)이며, 광섬유·칩 몸체는 일부만 그렸다. 특허성·FTO는 판단하지 않는다.',
              'The geometry is conceptual; fibre and chip bodies are drawn in part. Patentability and FTO are not assessed.', '']
    return '\n'.join(lines)
