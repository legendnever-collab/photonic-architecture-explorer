"""P11: faceted STEP (ISO 10303-21, AP214 automotive_design) of the designed parts, without a CAD kernel.

Every solid part of the STL set (reflector slabs, lenses, Port bodies, the block) becomes one FACETED_BREP: a
CLOSED_SHELL of planar FACE_SURFACEs bounded by POLY_LOOPs (the triangles of the mesh), all in one
FACETED_BREP_SHAPE_REPRESENTATION in millimetres. CAD tools import it as solid bodies; curved faces stay faceted
(the mesh resolution), so the file is for layout, interference and fixture design, not for fabrication of the
optical surfaces (those are given by their equations in the report). Option A of the P11 decision (2026-12-02).
"""

from __future__ import annotations

import numpy as np

SCHEMA = 'AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'


def _s(text):
    """STEP string: ASCII only (\\X2\\ escapes are not needed for the part names we write)."""
    return "'" + str(text).encode('ascii', 'replace').decode('ascii').replace("'", "''").replace('\\', '\\\\') + "'"


def _f(x):
    text = f'{float(x):.9G}'
    if 'E' in text:
        mant, exp = text.split('E')
        return (mant if '.' in mant else mant + '.') + 'E' + exp
    return text if '.' in text else text + '.'


class _Writer:
    def __init__(self):
        self.lines = []

    def add(self, entity):
        self.lines.append(entity)
        return len(self.lines)

    def point(self, p):
        return self.add(f"CARTESIAN_POINT('',({_f(p[0])},{_f(p[1])},{_f(p[2])}))")

    def direction(self, d):
        return self.add(f"DIRECTION('',({_f(d[0])},{_f(d[1])},{_f(d[2])}))")


def _ref_dir(n):
    a = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    r = a - np.dot(a, n) * n
    return r / np.linalg.norm(r)


def _clean(vertices, faces):
    """Merge coincident vertices (1 nm) and drop degenerate triangles."""
    v = np.asarray(vertices, float)
    key = np.round(v / 1e-6).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    f = inverse.reshape(-1)[np.asarray(faces)]
    keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    v = v[first]
    f = f[keep]
    tri = v[f]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    return v, f[area > 1e-18]


def build(parts, name='design', timestamp='2026-01-01T00:00:00', originator='Photonic Architecture Explorer'):
    """parts: [(label, vertices_mm, faces)] with outward winding → the STEP file text."""
    w = _Writer()
    app = w.add("APPLICATION_CONTEXT('automotive design')")
    w.add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{app})")
    pctx = w.add(f"PRODUCT_CONTEXT('',#{app},'mechanical')")
    dctx = w.add(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{app},'design')")
    length = w.add('(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))')
    angle = w.add('(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))')
    solid = w.add('(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())')
    unc = w.add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),#{length},'distance_accuracy_value','')")
    ctx = w.add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{unc}))"
                f"GLOBAL_UNIT_ASSIGNED_CONTEXT((#{length},#{angle},#{solid}))REPRESENTATION_CONTEXT('',''))")
    product = w.add(f"PRODUCT({_s(name)},{_s(name)},'',(#{pctx}))")
    w.add(f"PRODUCT_RELATED_PRODUCT_CATEGORY('part',$,(#{product}))")
    form = w.add(f"PRODUCT_DEFINITION_FORMATION('','',#{product})")
    pdef = w.add(f"PRODUCT_DEFINITION('design','',#{form},#{dctx})")
    pds = w.add(f"PRODUCT_DEFINITION_SHAPE('','',#{pdef})")
    origin = w.point((0, 0, 0))
    axis = w.add(f"AXIS2_PLACEMENT_3D('',#{origin},#{w.direction((0, 0, 1))},#{w.direction((1, 0, 0))})")
    breps = []
    for label, vertices, faces in parts:
        v, f = _clean(vertices, faces)
        if not len(f):
            continue
        ids = [w.point(p) for p in v]
        face_ids = []
        for a, b, c in f:
            pa, pb, pc = v[a], v[b], v[c]
            n = np.cross(pb - pa, pc - pa)
            n = n / np.linalg.norm(n)
            loop = w.add(f"POLY_LOOP('',(#{ids[a]},#{ids[b]},#{ids[c]}))")
            bound = w.add(f"FACE_OUTER_BOUND('',#{loop},.T.)")
            place = w.add(f"AXIS2_PLACEMENT_3D('',#{ids[a]},#{w.direction(n)},#{w.direction(_ref_dir(n))})")
            plane = w.add(f"PLANE('',#{place})")
            face_ids.append(w.add(f"FACE_SURFACE('',(#{bound}),#{plane},.T.)"))
        shell = w.add(f"CLOSED_SHELL('',({','.join(f'#{i}' for i in face_ids)}))")
        breps.append(w.add(f"FACETED_BREP({_s(label)},#{shell})"))
    rep = w.add(f"FACETED_BREP_SHAPE_REPRESENTATION({_s(name)},({','.join(f'#{i}' for i in breps + [axis])}),#{ctx})")
    w.add(f"SHAPE_DEFINITION_REPRESENTATION(#{pds},#{rep})")
    head = ['ISO-10303-21;', 'HEADER;',
            "FILE_DESCRIPTION(('Photonic Architecture Explorer faceted model (conceptual geometry, mm)'),'2;1');",
            f"FILE_NAME({_s(name + '.step')},{_s(timestamp)},(''),(''),{_s(originator)},{_s(originator)},'');",
            f"FILE_SCHEMA(('{SCHEMA}'));", 'ENDSEC;', 'DATA;']
    body = [f'#{i}={e};' for i, e in enumerate(w.lines, 1)]
    return '\n'.join(head + body + ['ENDSEC;', 'END-ISO-10303-21;', ''])


def parse(text):
    """Minimal reader for tests: {entity id: (type, raw args)} of single (non-complex) entities."""
    import re
    out = {}
    for m in re.finditer(r'^#(\d+)=([A-Z_0-9]+)\((.*)\);$', text, re.M):
        out[int(m.group(1))] = (m.group(2), m.group(3))
    return out
