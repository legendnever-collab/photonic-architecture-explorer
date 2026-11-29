"""P5: patent figures, dimensioned drawing, report, glTF/STL and the export bundle."""

import copy
import io
import json
import math
import pathlib
import struct
import sys
import threading
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import api, app, three  # noqa: E402
from photonic_architecture_explorer.design_document import port_bodies  # noqa: E402
from photonic_architecture_explorer.geometry import Reflector  # noqa: E402
from photonic_architecture_explorer.outputs import assembly, drawing, export, figures, meshes, report  # noqa: E402

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'
SVG = '{http://www.w3.org/2000/svg}'


def load(name):
    return json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8'))


_CACHE = {}


def designed(name):
    if name not in _CACHE:
        doc = load(name)
        _CACHE[name] = (doc, api.design(doc))
    return _CACHE[name]


def texts(svg):
    return [t.text for t in ET.fromstring(svg).iter(f'{SVG}text')]


def closed(faces):
    """Every edge shared by exactly two faces, traversed once in each direction (closed, consistently wound)."""
    directed = Counter()
    for a, b, c in faces:
        for e in ((a, b), (b, c), (c, a)):
            directed[e] += 1
    return all(n == 1 and directed.get((b, a)) == 1 for (a, b), n in directed.items())


def volume(v, f):
    t = v[f]
    return np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6


class AssemblyTest(unittest.TestCase):
    def test_parts_and_numerals(self):
        doc, result = designed('S1')
        asm = assembly.build(doc, result)
        numerals = {p.numeral: p.kind for p in asm.parts}
        self.assertEqual(numerals, {10: 'source', 12: 'body', 20: 'target', 22: 'body', 40: 'mirror', 42: 'mirror', 50: 'beam'})
        np.testing.assert_allclose(asm.frame @ asm.frame.T, np.eye(3), atol=1e-12)
        self.assertEqual(asm.candidate['id'], result['selected_candidate_id'])

    def test_direct_lens_pair_has_no_reflectors(self):
        doc, result = designed('T1')
        asm = assembly.build(doc, result)
        self.assertEqual([p.numeral for p in asm.of_kind('lens')], [30, 32])
        self.assertEqual(asm.of_kind('mirror'), [])

    def test_chip_box_axes(self):
        doc = load('S3')
        doc['constraints'] = {'port_bodies': {'source': {'kind': 'box', 'width_um': 600, 'height_um': 200}}}
        body = port_bodies(doc)[0]
        self.assertAlmostEqual(body.half_s, 300e-6)  # width is sagittal
        self.assertAlmostEqual(body.half_t, 100e-6)  # height is tangential


class FigureTest(unittest.TestCase):
    def test_figure_set_is_patent_style(self):
        doc, result = designed('S1')
        asm = assembly.build(doc, result)
        files, text = figures.figure_set(asm)
        self.assertEqual([f for f, _ in files], ['FIG1_perspective.svg', 'FIG2_side.svg', 'FIG3_top.svg', 'FIG4_beam_envelope.svg'])
        for number, (_, svg) in enumerate(files, 1):
            root = ET.fromstring(svg)
            self.assertIn(f'FIG. {number}', texts(svg))
            colours = {e.get('stroke') for e in root.iter() if e.get('stroke')} | {e.get('fill') for e in root.iter() if e.get('fill')}
            self.assertLessEqual(colours, {'#000', '#fff', 'none'})  # black and white only
        labels = set(texts(files[0][1]))
        for numeral in (10, 20, 40, 42, 50):
            self.assertIn(str(numeral), labels)
            self.assertIn(f'| {numeral} |', text)
        self.assertIn('도 1은', text)
        self.assertIn('도 2는', text)
        self.assertIn('FIG. 4 is a graph', text)

    def test_korean_topic_particle(self):
        self.assertEqual([figures._topic(n) for n in range(1, 11)], ['은', '는', '은', '는', '는', '은', '은', '은', '는', '은'])


class DrawingTest(unittest.TestCase):
    def test_sheet_dimensions_and_table(self):
        doc, result = designed('S1')
        asm = assembly.build(doc, result)
        svg = drawing.sheet(asm, '0.5.0', '2026-01-01')
        values = set(texts(svg))
        for seg in asm.segments:
            self.assertIn(f'{seg["length_mm"]:.3f}', values)  # every beam segment carries a true-length dimension
        rows = drawing.parts_rows(asm)
        self.assertEqual([r[0] for r in rows], ['10', '12', '20', '22', '40', '42'])
        m1 = rows[4]
        self.assertIn('R_t', m1[4])
        self.assertTrue(any('Patch 교차' in (t or '') for t in values))  # S1's patches cross outside the lit areas

    def test_interference_classification(self):
        doc, result = designed('S1')
        asm = assembly.build(doc, result)
        self.assertEqual(assembly.interferences(asm), [(40, 42, 'trim')])

    def test_patches_cross_lit(self):
        s = (0.0, 1.0, 0.0)
        a = Reflector((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0), (4e-4, 4e-4))
        crossing = Reflector((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0), (4e-4, 4e-4))
        edge = Reflector((3.5e-4, 0.0, 3.5e-4), (1.0, 0.0, 0.0), (0.0, 0.0), (4e-4, 4e-4))
        far = Reflector((0.0, 0.0, 5e-3), (1.0, 0.0, 0.0), (0.0, 0.0), (4e-4, 4e-4))
        self.assertTrue(three.patches_cross_lit([a, crossing], s))   # through both centres
        self.assertFalse(three.patches_cross_lit([a, edge], s))      # the cut runs through the unlit rims of both
        self.assertFalse(three.patches_cross_lit([a, far], s))


class MeshTest(unittest.TestCase):
    def test_every_part_is_a_closed_solid(self):
        for name in ('S1', 'T1'):
            doc, result = designed(name)
            asm = assembly.build(doc, result)
            for numeral, label, kind, v, f in meshes.part_meshes(asm):
                self.assertTrue(closed(f.tolist()), label)
                self.assertGreater(volume(v, f), 0, label)

    def test_lens_volume_between_cone_and_cylinder(self):
        doc, result = designed('T1')
        asm = assembly.build(doc, result)
        lens = asm.part('L1').meta
        v, f = meshes.lens_mesh(lens, asm.part('L1').edges[0], segments=96)
        r, t = lens['clear_radius_um'] / 1000, lens['thickness_um'] / 1000
        self.assertLess(volume(v, f), math.pi * r ** 2 * t * 1.01)
        self.assertGreater(volume(v, f), math.pi * r ** 2 * t / 3)

    def test_stl_and_gltf(self):
        doc, result = designed('T1')
        asm = assembly.build(doc, result)
        numeral, name, kind, v, f = meshes.part_meshes(asm)[0]
        data = meshes.stl(name, v, f)
        self.assertEqual(len(data), 84 + 50 * len(f))
        self.assertEqual(struct.unpack('<I', data[80:84])[0], len(f))
        g = json.loads(meshes.gltf(asm))
        self.assertEqual(g['asset']['version'], '2.0')
        raw = __import__('base64').b64decode(g['buffers'][0]['uri'].split(',', 1)[1])
        self.assertEqual(len(raw), g['buffers'][0]['byteLength'])
        for acc in g['accessors']:
            view = g['bufferViews'][acc['bufferView']]
            size = {'VEC3': 12, 'SCALAR': 4}[acc['type']] * acc['count']
            self.assertEqual(view['byteLength'], size)
            self.assertLessEqual(view['byteOffset'] + view['byteLength'], len(raw))
        names = [n['name'] for n in g['nodes']]
        self.assertIn('50 chief ray', names)
        pos = g['accessors'][g['meshes'][-1]['primitives'][0]['attributes']['POSITION']]
        np.testing.assert_allclose(pos['max'], np.max(asm.path, axis=0) * 1e-3, rtol=1e-6, atol=1e-9)  # metres


class BundleTest(unittest.TestCase):
    def test_bundle_contents_and_reproducibility(self):
        doc, result = designed('S1')
        name, data = export.bundle(doc, result, version='0.5.0', date='2026-01-01')
        again = export.bundle(doc, result, version='0.5.0', date='2026-01-01')[1]
        self.assertEqual(data, again)
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        stem = name[:-len('_P5.zip')]
        for path in ('README.md', 'report.html', 'drawing/dimensions.svg', 'drawing/parts.csv', 'figures/description.md',
                     'figures/FIG1_perspective.svg', 'model/assembly.gltf', 'design.pae-design.json'):
            self.assertIn(f'{stem}/{path}', names)
        self.assertEqual(sum(n.endswith('.stl') for n in names), 4)  # two fibres and two reflectors
        html = zipfile.ZipFile(io.BytesIO(data)).read(f'{stem}/report.html').decode('utf-8')
        self.assertIn('Arial Narrow', html)
        self.assertIn('비교한 구조', html)
        self.assertEqual(html.count('<svg'), 5)  # four figures and the drawing

    def test_other_candidate_and_missing(self):
        doc, result = designed('S1')
        other = result['candidates'][1]['id']
        stem, files = export.files(doc, result, other, kinds=('drawing',))
        self.assertIn(other, stem)
        self.assertNotIn('report.html', files)
        empty = copy.deepcopy(result)
        empty['candidates'] = []
        with self.assertRaises(ValueError):
            export.files(doc, empty)

    def test_report_without_alignment(self):
        doc, result = designed('T2')
        asm = assembly.build(doc, result)
        figs, _ = figures.figure_set(asm)
        html = report.build(asm, result, figs, drawing.sheet(asm), '0.5.0', '2026-01-01')
        self.assertIn('직결(소자 없음)', html)


class EndpointTest(unittest.TestCase):
    def test_export_endpoint(self):
        doc, result = designed('S1')
        server = app.make_server(0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f'http://127.0.0.1:{server.server_address[1]}/api/export'
            body = json.dumps({'document': doc, 'result': result, 'kinds': ['figures']}).encode()
            with urllib.request.urlopen(urllib.request.Request(url, body, {'Content-Type': 'application/json'})) as r:
                self.assertEqual(r.headers['Content-Type'], 'application/zip')
                self.assertIn('_P5.zip', r.headers['Content-Disposition'])
                names = zipfile.ZipFile(io.BytesIO(r.read())).namelist()
            self.assertFalse(any('report.html' in n for n in names))
            bad = json.dumps({'document': doc, 'result': {**result, 'candidates': []}}).encode()
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(urllib.request.Request(url, bad, {'Content-Type': 'application/json'}))
            self.assertEqual(err.exception.code, 422)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
