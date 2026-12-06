"""P5: one geometric model of a designed candidate, shared by patent figures, dimension drawings, reports and meshes.

Everything is in millimetres in the world frame of the Design Document. Parts are described by polylines (edges)
and closed polygons (faces, filled white in line drawings) so that the same model feeds SVG, glTF and STL output.
Port bodies are drawn with a finite, conventional length; the physics model treats them as unlimited unless the
document sets `length_mm`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ..design_document import port_body_spec

RING = 48  # polygon segments for circles


@dataclass
class Part:
    numeral: int
    key: str
    kind: str  # source, target, body, lens, mirror, beam, block
    name_ko: str
    name_en: str
    edges: list = field(default_factory=list)  # (N, 3) polylines
    faces: list = field(default_factory=list)  # closed (N, 3) polygons
    anchor: np.ndarray | None = None
    meta: dict = field(default_factory=dict)


@dataclass
class Assembly:
    title: str
    family: str
    candidate: dict
    parts: list
    path: np.ndarray  # chief-ray points
    segments: list
    beam: list  # beam samples (segment, distance_mm, point_mm, radius_t_um, radius_s_um)
    frame: np.ndarray  # rows e1 (Source direction), e2 (in fold plane), e3 (fold-plane normal)
    scale: float  # largest extent of the optical path [mm]
    wavelength_nm: float
    document: dict

    def part(self, key):
        return next((p for p in self.parts if p.key == key), None)

    def of_kind(self, kind):
        return [p for p in self.parts if p.kind == kind]


def _unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def _ring(center, u, v, radius, n=RING):
    a = np.linspace(0, 2 * math.pi, n + 1)
    return np.asarray(center) + radius * (np.outer(np.cos(a), u) + np.outer(np.sin(a), v))


def _frame(path, source_direction):
    e1 = _unit(source_direction)
    rel = path - path[0]
    # fold-plane normal: the direction in which the path spreads least, orthogonal to e1
    perp = rel - np.outer(rel @ e1, e1)
    if np.max(np.linalg.norm(perp, axis=1)) < 1e-9:  # straight (direct) layout
        helper = np.array([0.0, 0.0, 1.0]) if abs(e1[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
        e2 = _unit(np.cross(helper, e1))
    else:
        e2 = _unit(perp[np.argmax(np.linalg.norm(perp, axis=1))])
    e3 = _unit(np.cross(e1, e2))
    return np.vstack([e1, e2, e3])


def _box(center, axes, halves):
    """Twelve edges and six faces of a box with orthonormal `axes` (3 × 3 rows) and half sizes."""
    c = np.asarray(center, float)
    corners = {}
    for i in (-1, 1):
        for j in (-1, 1):
            for k in (-1, 1):
                corners[(i, j, k)] = c + i * halves[0] * axes[0] + j * halves[1] * axes[1] + k * halves[2] * axes[2]
    faces = []
    for axis in range(3):
        for sign in (-1, 1):
            quad = []
            for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1)):
                key = [0, 0, 0]
                key[axis] = sign
                others = [x for x in range(3) if x != axis]
                key[others[0]], key[others[1]] = a, b
                quad.append(corners[tuple(key)])
            faces.append(np.vstack(quad + [quad[0]]))
    return faces


def _port_parts(document, result, name, numeral, scale):
    port = next(p for p in result['ports']['ports'] if p['name'] == name)
    position = np.asarray(port['position_mm'], float)
    d = _unit(port['direction'])
    s_axis = _unit(port['sagittal_axis'])
    t_axis = _unit(port['t_axis'])
    sign = -1.0 if name == 'source' else 1.0
    back = sign * d
    label_ko = '광원 측 Port(Source)' if name == 'source' else '수광 측 Port(Target)'
    label_en = 'source port' if name == 'source' else 'target port'
    face = _ring(position, t_axis, s_axis, max(0.004 * scale, 0.005))
    parts = [Part(numeral, name, name, label_ko, label_en, edges=[face], anchor=position,
                  meta={'position_mm': position.tolist(), 'direction': d.tolist(), 't_axis': t_axis.tolist(),
                        's_axis': s_axis.tolist()})]
    kind, spec = port_body_spec(document, name)
    if kind == 'none':
        return parts
    if kind == 'fiber':
        radius = spec['diameter_um'] * 0.5e-3
        length = spec['length_mm'] if spec.get('length_mm') else max(0.3 * scale, 8 * radius)
        end = position + back * length
        rings = [_ring(position, t_axis, s_axis, radius), _ring(end, t_axis, s_axis, radius)]
        body = Part(numeral + 2, f'{name}_body', 'body', '광섬유(Fiber)' if radius < 0.2 else 'Ferrule',
                    'optical fiber' if radius < 0.2 else 'ferrule', edges=rings, anchor=position + back * 0.6 * length,
                    meta={'shape': 'cylinder', 'radius_mm': radius, 'length_mm': length, 'axis': back.tolist(),
                          'start_mm': position.tolist(), 'unlimited': not spec.get('length_mm')})
        body.meta['t_axis'], body.meta['s_axis'] = t_axis.tolist(), s_axis.tolist()
        parts.append(body)
        return parts
    if kind == 'box':
        half_t, half_s = spec['height_um'] * 0.5e-3, spec['width_um'] * 0.5e-3
    else:  # half-space: a chip drawn with a conventional size
        half_t = half_s = 0.06 * scale
    length = spec['length_mm'] if spec.get('length_mm') else (0.15 * scale if kind != 'box' else min(max(0.25 * scale, 2 * half_t), 0.5 * scale))
    center = position + back * length / 2
    faces = _box(center, np.vstack([back, t_axis, s_axis]), (length / 2, half_t, half_s))
    parts.append(Part(numeral + 2, f'{name}_body', 'body', '칩(Chip)' if kind == 'box' else '칩 몸체(Chip, 뒤 공간 전체)',
                      'chip' if kind == 'box' else 'chip body', faces=faces, anchor=center + 0.5 * half_t * t_axis,
                      meta={'shape': 'box', 'center_mm': center.tolist(), 'axes': [back.tolist(), t_axis.tolist(), s_axis.tolist()],
                            'half_mm': [length / 2, half_t, half_s], 'kind': kind}))
    return parts


def _mirror_part(mirror, numeral, index):
    grid = np.asarray(mirror['surface_grid_mm'], float)
    boundary = np.vstack([grid[0, :], grid[1:, -1], grid[-1, -2::-1], grid[-2:0:-1, 0], grid[:1, 0]])
    normal = _unit(mirror['normal'])
    thickness = 0.15 * min(mirror['half_aperture_ts_mm'])  # drawn substrate only; not a design value
    back = boundary - normal * thickness
    mid = grid.shape[0] // 2
    edges = [boundary, back, grid[mid, :], grid[:, mid]]
    corners = [0, grid.shape[1] - 1, 2 * (grid.shape[1] - 1), 3 * (grid.shape[1] - 1)]
    edges += [np.vstack([boundary[i], back[i]]) for i in corners]
    sides = [np.vstack([boundary[i], boundary[i + 1], back[i + 1], back[i], boundary[i]]) for i in range(len(boundary) - 1)]
    flat = all(abs(k) < 1e-9 for k in mirror['curvature_ts_per_m'])
    ordinal = ['제1', '제2', '제3', '제4'][index]
    signs = {int(k > 0) - int(k < 0) for k in mirror['curvature_ts_per_m'] if abs(k) > 1e-9}
    shape = ' (평면)' if flat else ' (오목 곡면)' if signs == {1} else ' (볼록 곡면)' if signs == {-1} else ' (곡면)'
    return Part(numeral, mirror['id'], 'mirror', f'{ordinal} 반사면{shape}',
                f'{["first", "second", "third", "fourth"][index]} reflector', edges=edges, faces=sides + [back, boundary],
                anchor=grid[mid, mid] + normal * 0.0,
                meta={**{k: mirror[k] for k in ('vertex_mm', 'normal', 't_axis', 's_axis', 'curvature_ts_per_m',
                                                'radius_of_curvature_ts_mm', 'half_aperture_ts_mm', 'incidence_deg')},
                      'thickness_mm': thickness, 'grid_mm': grid.tolist(), 'flat': flat,
                      'footprint_um': mirror['beam_footprint_radius_ts_um']})


ORDINAL_KO = ['제1', '제2', '제3', '제4', '제5', '제6']
ORDINAL_EN = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth']


def _lens_part(lens, numeral, index):
    sections = [np.asarray(o, float) for o in lens['outline_mm']]
    flat, curved = np.asarray(lens['flat_vertex_mm'], float), np.asarray(lens['curved_vertex_mm'], float)
    cylindrical = lens.get('kind') == 'cylindrical'
    kind_ko = {'cylindrical': 'Cylindrical, 한 축 굴절', 'surface': '기판 면에 형성한 비구면',
               'bonded': 'Port 끝면 접합 비구면', 'aspheric_one_sided': '한 면 비구면(판 위)',
               'grin': 'GRIN Fiber Lens(굴절률 분포)'}.get(lens.get('kind'), '비구면')
    return Part(numeral, lens['id'], 'lens', f'{ORDINAL_KO[index]} 렌즈 ({kind_ko})',
                f'{ORDINAL_EN[index]} {"cylindrical " if cylindrical else ""}lens',
                edges=sections, faces=sections[:2], anchor=(flat + curved) / 2,
                meta={**{k: lens[k] for k in ('side', 'flat_vertex_mm', 'curved_vertex_mm', 'axis', 'focal_length_um',
                                              'thickness_um', 'clear_radius_um', 'material', 'relative_index')},
                      'kind': lens.get('kind', 'aspheric'), 'profile_axis': lens.get('profile_axis'),
                      'half_length_um': lens.get('half_length_um')})


def _block_part(document, path, scale, numeral):
    block = document.get('medium_block')
    if not block:
        return None
    n = _unit(block['surface_normal'])
    p0 = np.asarray(block['surface_point_mm'], float)
    thickness = block.get('thickness_mm') or 0.5 * scale
    u = _unit(np.cross(n, [1.0, 0, 0] if abs(n[0]) < 0.9 else [0, 1.0, 0]))
    v = np.cross(n, u)
    flat = path - np.outer((path - p0) @ n, n)
    cu, cv = (flat - p0) @ u, (flat - p0) @ v
    margin = 0.15 * scale
    halves = ((cu.max() - cu.min()) / 2 + margin, (cv.max() - cv.min()) / 2 + margin)
    center = p0 + u * (cu.max() + cu.min()) / 2 + v * (cv.max() + cv.min()) / 2 - n * thickness / 2
    faces = _box(center, np.vstack([n, u, v]), (thickness / 2, *halves))
    return Part(numeral, 'block', 'block', f"투명 기판({block.get('label', 'Glass')})", 'transparent substrate', faces=faces,
                anchor=np.asarray(faces[0][0]) * 0.85 + center * 0.15, meta={'index': block['index'], 'thickness_mm': thickness,
                                                           'surface_point_mm': p0.tolist(), 'normal': n.tolist()})


def candidate_of(result, candidate_id=None):
    candidates = result.get('candidates') or []
    if not candidates:
        raise ValueError('no candidate to export')
    wanted = candidate_id or result.get('selected_candidate_id')
    return next((c for c in candidates if c['id'] == wanted), candidates[0])


def build(document, result, candidate_id=None):
    candidate = candidate_of(result, candidate_id)
    scene = candidate['scene']
    path = np.asarray(scene['path']['points_mm'], float)
    segments = scene['path']['segments']
    source = next(p for p in result['ports']['ports'] if p['name'] == 'source')
    frame = _frame(path, source['direction'])
    scale = float(max(np.ptp(path, axis=0).max(), 1e-3))
    parts = _port_parts(document, result, 'source', 10, scale) + _port_parts(document, result, 'target', 20, scale)
    order = {'source': 0, 'middle': 1, 'target': 2}
    for i, lens in enumerate(sorted(scene.get('lenses') or [], key=lambda l: order.get(l['side'], 1))):
        parts.append(_lens_part(lens, 30 + 2 * i, i))
    for i, mirror in enumerate(scene.get('mirrors') or []):
        parts.append(_mirror_part(mirror, 40 + 2 * i, i))
    parts.append(Part(50, 'beam', 'beam', '광 빔(주광선)', 'light beam (chief ray)', edges=[path],
                      anchor=path[len(path) // 2] if len(path) > 2 else path.mean(axis=0)))
    block = _block_part(document, path, scale, 60)
    if block:
        parts.append(block)
    return Assembly(document.get('title') or document.get('scenario') or 'design', candidate.get('family', result.get('family')),
                    candidate, parts, path, segments, scene.get('beam', {}).get('samples', []), frame, scale,
                    float(document['wavelength_nm']), document)


TAIL = math.sqrt(math.log(1e6) / 2)  # radius (in w) outside which a Gaussian carries < 1e-6 of its power per axis


def _local(meta, points):
    v = np.asarray(meta['vertex_mm'])
    t, s, n = (np.asarray(meta[k]) for k in ('t_axis', 's_axis', 'normal'))
    d = np.asarray(points).reshape(-1, 3) - v
    kt, ks = (k * 1e-3 for k in meta['curvature_ts_per_m'])  # per mm
    lt, ls = d @ t, d @ s
    return lt, ls, d @ n - 0.5 * (kt * lt ** 2 + ks * ls ** 2)


def _lit(meta, points):
    """True where points lie inside the lit area (TAIL × 1/e² footprint) of the reflector."""
    lt, ls, _ = _local(meta, points)
    wt, ws = (w * 1e-3 * TAIL for w in meta['footprint_um'])
    return (lt / wt) ** 2 + (ls / ws) ** 2 <= 1.0


def interferences(asm: Assembly):
    """Pairs of drawn reflector patches that cut through each other: [(numeral, numeral, 'trim' | 'lit')].

    The patch is the prescribed aperture (4 × beam radius). 'trim': the intersection lies outside both lit areas
    (TAIL × 1/e² footprint), so the parts can be trimmed along it or made as one piece; 'lit': it crosses a lit
    area and the layout needs another reflector size or position. A fabrication note, not a physics result.
    """
    mirrors = asm.of_kind('mirror')
    out = []
    for i, a in enumerate(mirrors):
        for b in mirrors[i + 1:]:
            crossing = []
            for first, second in ((a, b), (b, a)):
                grid = np.asarray(second.meta['grid_mm'])
                lt, ls, gap = (x.reshape(grid.shape[:2]) for x in _local(first.meta, grid))
                inside = (np.abs(lt) <= first.meta['half_aperture_ts_mm'][0]) & (np.abs(ls) <= first.meta['half_aperture_ts_mm'][1])
                for axis in (0, 1):
                    g0 = gap[:-1, :] if axis == 0 else gap[:, :-1]
                    g1 = gap[1:, :] if axis == 0 else gap[:, 1:]
                    p0 = grid[:-1, :] if axis == 0 else grid[:, :-1]
                    p1 = grid[1:, :] if axis == 0 else grid[:, 1:]
                    ok = (inside[:-1, :] & inside[1:, :]) if axis == 0 else (inside[:, :-1] & inside[:, 1:])
                    hit = ok & ((g0 <= 0) != (g1 <= 0))  # a sign change, including a node exactly on the surface
                    if hit.any():
                        f = (g0 / (g0 - g1))[hit][:, None]
                        crossing.append(p0[hit] + f * (p1[hit] - p0[hit]))
            if crossing:
                pts = np.vstack(crossing)
                lit = bool(_lit(a.meta, pts).any() or _lit(b.meta, pts).any())
                out.append((a.numeral, b.numeral, 'lit' if lit else 'trim'))
    return out
