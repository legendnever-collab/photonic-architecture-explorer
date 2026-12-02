"""P11: literature comparisons (3D-printed lenses), the bonded imaging lens, the bare Port option, the material
override, Family ranking on Total Coupling, the collimator conic fix and the faceted STEP export."""

import importlib.util
import json
import math
import os
import pathlib
import re
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import api, closelens, parallel, wave  # noqa: E402
from photonic_architecture_explorer.design_document import validate_document as validate  # noqa: E402
from photonic_architecture_explorer.outputs import assembly, export, meshes, step  # noqa: E402

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'
_CACHE = {}


def load(name):
    return json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8'))


def designed(name):
    if name not in _CACHE:
        doc = load(name)
        _CACHE[name] = (doc, api.design(doc))
    return _CACHE[name]


def selected(result):
    return next(c for c in result['candidates'] if c['id'] == result['selected_candidate_id'])


def fresnel_db(n1, n2):
    r = ((n1 - n2) / (n1 + n2)) ** 2
    return -10 * math.log10(1 - r)


class ConicTest(unittest.TestCase):
    """Reference: a single refracting surface that turns the spherical wave of a point in n1 into a plane wave in n2
    is the conic with κ = −(n2/n1)² (Hecht, Optics, Ch. 5: ellipsoid for n1 > n2, hyperboloid for n1 < n2)."""

    def _eta(self, n1, n2, kappa, R=28e-6):
        lam, w0, w_out = 1.55e-6, 1.25e-6, 17e-6
        q0 = complex(0, math.pi * w0 ** 2 * n1 / lam)
        f_red = math.pi * w0 * w_out / lam
        z_v = n1 * f_red
        c = (1 / f_red) / (n2 - n1)
        qc = complex(80e-6, math.pi * w_out ** 2 * n2 / lam)
        s = wave.Surface(z_v, c, kappa, (), n1, n2, R, 'absent', 'x')
        return wave.coupling(wave.Stack(z_v + 80e-6, n1, [s]), lam, (q0, q0), (qc, qc), 2 * R)['eta']

    def test_bonded_collimator_conic(self):
        good = self._eta(1.53, 1.0, -(1.0 / 1.53) ** 2)
        wrong = self._eta(1.53, 1.0, -(1.53 / 1.0) ** 2)
        self.assertGreater(good, 0.95)
        self.assertLess(wrong, 0.6)

    def test_side_options_use_the_fixed_conic(self):
        lam = 1.55e-6
        w0 = 1.25e-6
        q = complex(0, math.pi * w0 ** 2 / lam)
        mat = {'key': 'custom', 'label': 'n 1.53', 'index': 1.53}
        opts, _ = closelens.side_options((q, q), 1.0, lam, [], 0.3e-3, math.inf, 1.2, 1e-3, None, ['bonded'],
                                         material_override=mat)
        self.assertTrue(opts)
        for o in opts:
            self.assertAlmostEqual(o.surfaces[0].conic, -(1.0 / 1.53) ** 2, places=12)
            self.assertEqual(o.material['index'], 1.53)
            self.assertEqual(o.n_port, 1.53)


class ImagingLensTest(unittest.TestCase):
    def test_focus_side_is_paraxially_exact_and_field_checked(self):
        doc = load('L2-Facet')
        lay, _ = closelens.layout(doc)
        _, q_rev = closelens._reversed(lay)
        mat = {'key': 'custom', 'label': 'n 1.52', 'index': 1.52}
        side = closelens._focus_side(q_rev, lay.n_target, lay.wavelength, tuple(-v.conjugate() for v in lay.q_source),
                                     lay.n_source, lay.length, mat, math.inf, 1.2)
        self.assertEqual(side.form, 'bonded')
        self.assertTrue(side.notes['imaging'])
        self.assertGreaterEqual(side.notes['refined_field_eta'], 0.95)
        t, n1, n2, c = side.paraxial[0]
        self.assertEqual((n1, n2), (1.52, lay.n_source))
        self.assertLess(t, lay.length)
        # the paraxially exact start: refinement moves the vertex by micrometres, not by the body length
        self.assertGreater(t, 0.5 * lay.length)

    def test_bare_port_option(self):
        doc, result = designed('L2-Facet')
        c = selected(result)
        self.assertEqual(result['family'], 'close_lens')
        self.assertEqual(c['close_lens']['source']['form'], 'none')
        self.assertEqual(c['close_lens']['target']['form'], 'bonded')
        self.assertGreaterEqual(c['metrics']['nonparaxial_overlap'], 0.95)


class LiteratureTest(unittest.TestCase):
    """Two published 3D-printed-lens couplers. The engine models the optics (mode overlap, Fresnel, facets); the
    measured values also contain fabrication shape errors, alignment, and (L1) the SiP edge-coupler transition."""

    def test_l1_faml_xu_2023(self):
        doc, result = designed('L1-FaML')
        self.assertEqual(result['status'], 'Computed')
        self.assertEqual(result['family'], 'close_lens')        # ranked on Total Coupling (families.rank 'total')
        c = selected(result)
        items = {i['item']: i['db'] for i in c['loss_budget']['items']}
        self.assertAlmostEqual(items['fresnel_lens'], 2 * fresnel_db(1.53, 1.0), places=3)   # ≈ 0.39 dB (paper ≈ 0.4)
        total = c['loss_budget']['total_db']['average']
        self.assertGreater(total, 0.39)
        self.assertLess(total, 1.44)            # measured 1.44 dB includes ≈ 1.0 dB transition loss not modelled
        self.assertIn('VanCoreA', c['close_lens']['source']['material'])

    def test_l2_facet_dietrich_2018(self):
        doc, result = designed('L2-Facet')
        c = selected(result)
        items = {i['item']: i['db'] for i in c['loss_budget']['items']}
        self.assertAlmostEqual(items['fresnel_lens'], fresnel_db(1.0, 1.52), places=3)       # paper's 0.2 dB limit
        total = c['loss_budget']['total_db']['average']
        self.assertGreater(total, 0.19)
        self.assertLess(total, 0.6)             # measured 0.6 dB (η 88 %)

    def test_family_rank_total(self):
        doc, result = designed('L1-FaML')
        rows = {f['key']: f for f in result['families']}
        self.assertTrue(all(f['rank_by'] == 'total' for f in rows.values()))
        chosen = next(f for f in rows.values() if f['selected'])
        self.assertEqual(chosen['key'], 'close_lens')
        self.assertIn('Total Coupling', chosen['why'])
        direct = rows.get('direct_lens_pair')
        if direct and direct['status'] == 'Computed':
            self.assertLess(direct['best_eta'], chosen['best_eta'])

    def test_document_validation(self):
        doc = load('L2-Facet')
        self.assertEqual(validate(doc), [])
        bad = json.loads(json.dumps(doc))
        bad['families'] = {'rank': 'power'}
        self.assertTrue(any(i['path'] == 'families.rank' for i in validate(bad)))
        bad = json.loads(json.dumps(doc))
        bad['lens_design']['material_index'] = 5.0
        self.assertTrue(any('material_index' in i['path'] for i in validate(bad)))
        bad['lens_design']['material_index'] = 1.5
        bad['lens_design']['forms'] = ['flat']
        self.assertTrue(validate(bad))


class ParallelTest(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.get('PAE_WORKERS')

    def tearDown(self):
        if self.saved is None:
            os.environ.pop('PAE_WORKERS', None)
        else:
            os.environ['PAE_WORKERS'] = self.saved
        parallel.shutdown()

    def test_workers_setting(self):
        os.environ.pop('PAE_WORKERS', None)
        if not parallel._ENABLED:
            self.assertEqual(parallel.workers(), 1)   # library use stays serial unless an entry point enables it
        os.environ['PAE_WORKERS'] = '3'
        self.assertEqual(parallel.workers(), 3)
        os.environ['PAE_WORKERS'] = 'x'
        self.assertEqual(parallel.workers(), 1)
        os.environ['PAE_WORKERS'] = '1'
        self.assertEqual(parallel.pmap(math.hypot, [(3, 4), (5, 12)]), [5.0, 13.0])

    def test_pool_gives_the_serial_result(self):
        doc = load('L2-Facet')
        out = []
        for n in ('1', '2'):
            os.environ['PAE_WORKERS'] = n
            parallel.shutdown()
            r = closelens.study(doc, None)
            out.append([(c['id'], c['metrics']['nonparaxial_overlap'], json.dumps(c['close_lens'], sort_keys=True, default=str))
                        for c in r['candidates']])
        self.assertEqual(out[0], out[1])


class StepTest(unittest.TestCase):
    def _parts(self, name):
        doc, result = designed(name)
        asm = assembly.build(doc, result)
        return [(label, v, f) for _, label, _, v, f in meshes.part_meshes(asm)]

    def test_faceted_step_structure(self):
        parts = self._parts('T1')
        text = step.build(parts, 'T1', '2026-12-02T00:00:00')
        self.assertTrue(text.startswith('ISO-10303-21;'))
        self.assertTrue(text.rstrip().endswith('END-ISO-10303-21;'))
        self.assertIn("FILE_SCHEMA(('AUTOMOTIVE_DESIGN", text)
        ent = step.parse(text)
        ids = [int(i) for i in re.findall(r'^#(\d+)=', text, re.M)]
        self.assertEqual(ids, list(range(1, len(ids) + 1)))
        for ref in set(int(r) for r in re.findall(r'#(\d+)', text.split('DATA;', 1)[1])):
            self.assertLessEqual(ref, len(ids))
        kinds = [t for t, _ in ent.values()]
        self.assertEqual(kinds.count('FACETED_BREP'), len(parts))
        self.assertEqual(kinds.count('FACETED_BREP_SHAPE_REPRESENTATION'), 1)
        self.assertEqual(kinds.count('CLOSED_SHELL'), len(parts))
        self.assertEqual(kinds.count('FACE_SURFACE'), kinds.count('POLY_LOOP'))
        self.assertEqual(kinds.count('FACE_SURFACE'), kinds.count('PLANE'))

    def test_shells_are_closed_and_keep_the_volume(self):
        parts = self._parts('T1')
        text = step.build(parts, 'T1')
        ent = step.parse(text)
        points = {i: np.array([float(x) for x in re.findall(r'[-0-9.E+]+', a.split(',(', 1)[1])])
                  for i, (t, a) in ent.items() if t == 'CARTESIAN_POINT'}
        ref = lambda s: [int(x) for x in re.findall(r'#(\d+)', s)]  # noqa: E731
        shells = [ref(a) for t, a in ent.values() if t == 'CLOSED_SHELL']
        for (label, v, f), shell in zip(parts, shells):
            edges = {}
            vol = 0.0
            for face in shell:
                bound = ref(ent[face][1])[0]
                loop = ref(ent[bound][1])[0]
                a, b, c = ref(ent[loop][1])
                for e in ((a, b), (b, c), (c, a)):
                    edges[e] = edges.get(e, 0) + 1
                vol += np.dot(points[a], np.cross(points[b], points[c])) / 6
            self.assertTrue(all(n == 1 and edges.get((b, a)) == 1 for (a, b), n in edges.items()), label)
            t = v[f]
            mesh_vol = np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6
            self.assertAlmostEqual(vol, mesh_vol, delta=1e-6 * abs(mesh_vol) + 1e-12)
            self.assertGreater(vol, 0, label)

    def test_bundle_has_step(self):
        doc, result = designed('S1')
        stem, files = export.files(doc, result, kinds=('model',), version='1.0.0', date='2026-12-02')
        self.assertIn('model/assembly.step', files)
        self.assertIn('FACETED_BREP', files['model/assembly.step'])
        self.assertIn('assembly.step', files['README.md'])


if __name__ == '__main__':
    unittest.main()
