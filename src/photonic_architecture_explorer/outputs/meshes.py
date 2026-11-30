"""P5: triangle meshes of the designed parts, written as glTF 2.0 (one .gltf with an embedded buffer) and binary STL.

Reflectors: the local quadratic patch (front), an offset back face and side walls (drawn substrate thickness).
Lenses: the solid of revolution of the computed meridional outline (aspheric faces). Port bodies: fibre cylinders
or chip boxes with the drawn length. glTF is in metres (the glTF convention); STL is in millimetres. The chief ray is
a LINES primitive in glTF only. Shapes are conceptual geometry for layout review, not fabrication data.
"""

from __future__ import annotations

import base64
import json
import math
import struct

import numpy as np

from .assembly import Assembly

COLOURS = {  # base colour RGBA, metallic, roughness
    'mirror': ([0.78, 0.80, 0.84, 1.0], 0.9, 0.25), 'lens': ([0.62, 0.82, 0.95, 0.55], 0.0, 0.05),
    'body': ([0.85, 0.72, 0.30, 1.0], 0.0, 0.6), 'block': ([0.70, 0.88, 0.80, 0.35], 0.0, 0.1),
    'beam': ([0.85, 0.10, 0.10, 1.0], 0.0, 1.0),
}


def _quads(a, b, c, d):
    return np.vstack([np.column_stack([a, b, c]), np.column_stack([a, c, d])])


def _outward(vertices, faces):
    """Flip every face if the closed mesh has negative signed volume (consistent winding assumed)."""
    tri = vertices[faces]
    volume = np.einsum('ij,ij->i', tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    return (vertices, faces[:, ::-1]) if volume < 0 else (vertices, faces)


def mirror_mesh(meta):
    """Closed slab: the reflecting patch, an offset back face and side walls, with consistent outward winding."""
    grid = np.asarray(meta['grid_mm'], float)
    back = grid - np.asarray(meta['normal'], float) * meta['thickness_mm']
    n, m = grid.shape[:2]
    idx = np.arange(n * m).reshape(n, m)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
    front = _quads(a, b, c, d)
    rear = _quads(a, d, c, b) + n * m
    ring = [idx[i, 0] for i in range(n)] + [idx[n - 1, j] for j in range(1, m)] + \
           [idx[i, m - 1] for i in range(n - 2, -1, -1)] + [idx[0, j] for j in range(m - 2, 0, -1)]
    ring = np.asarray(ring)
    nxt = np.roll(ring, -1)
    wall = _quads(nxt, ring, ring + n * m, nxt + n * m)
    return _outward(np.vstack([grid.reshape(-1, 3), back.reshape(-1, 3)]), np.vstack([front, rear, wall]))


def revolve(profile, origin, axis, segments=48):
    """Closed solid of revolution of a (z, r) profile that starts and ends on the axis."""
    axis = np.asarray(axis, float)
    u = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < 0.9 else [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    ang = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    radial = np.cos(ang)[:, None] * u + np.sin(ang)[:, None] * v
    inner = profile[1:-1]
    rings = [np.asarray(origin) + z * axis + r * radial for z, r in inner]
    poles = [np.asarray(origin) + profile[0][0] * axis, np.asarray(origin) + profile[-1][0] * axis]
    vertices = np.vstack([poles[0][None], *rings, poles[1][None]])
    k = np.arange(segments)
    k1 = (k + 1) % segments
    faces = [np.column_stack([np.zeros(segments, int), 1 + k1, 1 + k])]
    for i in range(len(rings) - 1):
        base, nb = 1 + i * segments, 1 + (i + 1) * segments
        faces.append(_quads(base + k, base + k1, nb + k1, nb + k))
    last, pole = 1 + (len(rings) - 1) * segments, len(vertices) - 1
    faces.append(np.column_stack([np.full(segments, pole), last + k, last + k1]))
    return _outward(vertices, np.vstack(faces))


def _half_profile(meta, loop):
    """(z, r) half-outline from the axis on one face to the axis on the other, from a closed meridional loop."""
    flat, axis = np.asarray(meta['flat_vertex_mm']), np.asarray(meta['axis'])
    d = np.asarray(loop)[:-1] - flat  # the loop repeats its first point
    z = d @ axis
    radial = d - np.outer(z, axis)
    ref = radial[np.argmax(np.linalg.norm(radial, axis=1))]
    ref = ref / np.linalg.norm(ref)
    r = radial @ ref
    keep = r > 1e-9
    start = int(np.argmax(~keep)) if (~keep).any() else 0
    order = np.roll(np.arange(len(r)), -start)
    run = [i for i in order if keep[i]]
    prof = np.column_stack([z[run], r[run]])
    before, after = order[order.tolist().index(run[0]) - 1], order[(order.tolist().index(run[-1]) + 1) % len(order)]
    return np.vstack([[z[before], 0.0], prof, [z[after], 0.0]]), flat, axis


def extrude(loop, direction, half_length):
    """Closed prism: a planar closed loop swept ± half_length along `direction` (caps as fans from the centroid)."""
    ring = np.asarray(loop, float)[:-1]  # drop the repeated first point
    g = np.asarray(direction, float)
    n = len(ring)
    vertices = np.vstack([ring - g * half_length, ring + g * half_length,
                          (ring.mean(axis=0) - g * half_length)[None], (ring.mean(axis=0) + g * half_length)[None]])
    k = np.arange(n)
    k1 = (k + 1) % n
    sides = _quads(k, k1, k1 + n, k + n)
    c0, c1 = 2 * n, 2 * n + 1
    caps = np.vstack([np.column_stack([np.full(n, c0), k1, k]), np.column_stack([np.full(n, c1), k + n, k1 + n])])
    return _outward(vertices, np.vstack([sides, caps]))


def lens_mesh(meta, loop, segments=48):
    if meta.get('kind') == 'cylindrical':  # P4d: the profile section swept along the generator
        axis, profile = np.asarray(meta['axis'], float), np.asarray(meta['profile_axis'], float)
        return extrude(loop, np.cross(axis, profile), meta['half_length_um'] * 1e-3)
    prof, flat, axis = _half_profile(meta, loop)
    return revolve(prof, flat, axis, segments)


def cylinder_mesh(meta, segments=36):
    r, length = meta['radius_mm'], meta['length_mm']
    return revolve(np.array([[0.0, 0.0], [0.0, r], [length, r], [length, 0.0]]), meta['start_mm'], meta['axis'], segments)


def box_mesh(faces):
    centre = np.mean([np.asarray(f[:4]).mean(axis=0) for f in faces], axis=0)
    corners, index, tris = [], {}, []
    for face in faces:
        q = [tuple(np.round(p, 12)) for p in face[:4]]
        ids = []
        for p in q:
            if p not in index:
                index[p] = len(corners)
                corners.append(p)
            ids.append(index[p])
        pts = np.asarray(face[:4])
        normal = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        if normal @ (pts.mean(axis=0) - centre) < 0:
            ids = ids[::-1]
        tris += [[ids[0], ids[1], ids[2]], [ids[0], ids[2], ids[3]]]
    return np.asarray(corners, float), np.asarray(tris)


def part_meshes(asm: Assembly):
    """[(numeral, name, kind, vertices_mm, faces)] for every solid part."""
    out = []
    for p in asm.parts:
        if p.kind == 'mirror':
            v, f = mirror_mesh(p.meta)
        elif p.kind == 'lens':
            v, f = lens_mesh(p.meta, p.edges[0])
        elif p.kind == 'body' and p.meta.get('shape') == 'cylinder':
            v, f = cylinder_mesh(p.meta)
        elif p.kind in ('body', 'block') and p.faces:
            v, f = box_mesh(p.faces)
        else:
            continue
        out.append((p.numeral, f'{p.numeral} {p.key} {p.name_en}', p.kind, v, f))
    return out


def stl(name, vertices, faces):
    """Binary STL (mm)."""
    tri = vertices[faces]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    normals = np.where(lengths[:, None] > 0, normals / np.maximum(lengths, 1e-300)[:, None], 0.0)
    header = name.encode('ascii', 'replace')[:80].ljust(80, b' ')
    body = bytearray(header + struct.pack('<I', len(faces)))
    for n, t in zip(normals, tri):
        body += struct.pack('<12fH', *n, *t[0], *t[1], *t[2], 0)
    return bytes(body)


def gltf(asm: Assembly):
    """glTF 2.0 JSON (metres) with every solid part as a node, plus the chief ray as lines."""
    buffer = bytearray()
    accessors, views, meshes, nodes, materials = [], [], [], [], []
    mat_index = {}

    def material(kind):
        if kind not in mat_index:
            colour, metal, rough = COLOURS.get(kind, COLOURS['body'])
            mat = {'name': kind, 'pbrMetallicRoughness': {'baseColorFactor': colour, 'metallicFactor': metal,
                                                           'roughnessFactor': rough}, 'doubleSided': True}
            if colour[3] < 1:
                mat['alphaMode'] = 'BLEND'
            mat_index[kind] = len(materials)
            materials.append(mat)
        return mat_index[kind]

    def add(data, target, component, kind, count, minmax=None):
        while len(buffer) % 4:
            buffer.append(0)
        views.append({'buffer': 0, 'byteOffset': len(buffer), 'byteLength': len(data), 'target': target})
        buffer.extend(data)
        acc = {'bufferView': len(views) - 1, 'componentType': component, 'count': count, 'type': kind}
        if minmax:
            acc['min'], acc['max'] = minmax
        accessors.append(acc)
        return len(accessors) - 1

    for numeral, name, kind, v, f in part_meshes(asm):
        pos = (v * 1e-3).astype('<f4')
        ia = add(pos.tobytes(), 34962, 5126, 'VEC3', len(pos), (pos.min(axis=0).tolist(), pos.max(axis=0).tolist()))
        ib = add(f.astype('<u4').ravel().tobytes(), 34963, 5125, 'SCALAR', f.size)
        meshes.append({'name': name, 'primitives': [{'attributes': {'POSITION': ia}, 'indices': ib, 'material': material(kind)}]})
        nodes.append({'name': name, 'mesh': len(meshes) - 1, 'extras': {'numeral': numeral, 'kind': kind}})
    path = (asm.path * 1e-3).astype('<f4')
    ia = add(path.tobytes(), 34962, 5126, 'VEC3', len(path), (path.min(axis=0).tolist(), path.max(axis=0).tolist()))
    meshes.append({'name': '50 chief ray', 'primitives': [{'attributes': {'POSITION': ia}, 'mode': 3, 'material': material('beam')}]})
    nodes.append({'name': '50 chief ray', 'mesh': len(meshes) - 1, 'extras': {'numeral': 50, 'kind': 'beam'}})
    doc = {'asset': {'version': '2.0', 'generator': 'Photonic Architecture Explorer P5',
                     'extras': {'units': 'metre', 'title': asm.title, 'candidate': asm.candidate['id'],
                                'note': 'Conceptual geometry; reflector substrate thickness and body lengths are drawn values'}},
           'scene': 0, 'scenes': [{'name': asm.title, 'nodes': list(range(len(nodes)))}], 'nodes': nodes, 'meshes': meshes,
           'materials': materials, 'accessors': accessors, 'bufferViews': views,
           'buffers': [{'byteLength': len(buffer), 'uri': 'data:application/octet-stream;base64,' + base64.b64encode(bytes(buffer)).decode()}]}
    return json.dumps(doc, ensure_ascii=False)
