"""P4d: cylindrical lenses (anamorphic direct Family), lens-volume body checks, one-sided Lens Family study."""

import json
import math
import pathlib
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import anamorphic, api, lens as lens_module, nonparaxial  # noqa: E402
from photonic_architecture_explorer.design_document import search_constraints, to_engine_problem  # noqa: E402
from photonic_architecture_explorer.external import adapt_ports  # noqa: E402
from photonic_architecture_explorer.outputs import assembly, meshes  # noqa: E402

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'


def load(name):
    return json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8'))


def trace(elements, rays):
    """Trace parallel rays (x, y) travelling +z through the elements; returns exit positions and directions."""
    o = np.column_stack([rays, np.full(len(rays), -1e-3)])
    d = np.tile([0.0, 0.0, 1.0], (len(rays), 1))
    alive = np.ones(len(rays), bool)
    opl = np.zeros(len(rays))
    for e in elements:
        o, d, ok, opl = nonparaxial._refract(e, o, d, alive, opl, 1.0, np.array([0.0, 0.0, 1.0]))
        alive &= ok
    return o, d, alive


class CylinderTraceTest(unittest.TestCase):
    def setUp(self):
        self.c = anamorphic.CylLens((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), curvature=500.0,
                                    thickness=2e-4, index=1.447, half_width=3e-4, half_length=3e-4)

    def test_power_on_the_profile_axis_only(self):
        rays = np.array([[5e-6, 0.0], [0.0, 5e-6], [5e-6, 5e-6]])
        _, d, alive = trace(self.c.surfaces(), rays)
        self.assertTrue(alive.all())
        f = self.c.focal_length
        self.assertAlmostEqual(d[0, 0] / d[0, 2], -5e-6 / f, delta=5e-6 / f * 1e-3)  # bent along x (the profile)
        self.assertAlmostEqual(d[1, 1], 0.0, places=12)                            # not along y (the generator)
        self.assertAlmostEqual(d[2, 1], 0.0, places=12)

    def test_rectangular_aperture(self):
        rays = np.array([[2.9e-4, 0.0], [3.1e-4, 0.0], [0.0, 2.9e-4], [0.0, 3.1e-4]])
        _, _, alive = trace(self.c.surfaces(), rays)
        self.assertEqual(alive.tolist(), [True, False, True, False])

    def test_matrices(self):
        mt, ms = anamorphic.lens_matrices(500.0, 2e-4, 1.447)
        self.assertAlmostEqual(mt[1, 0], -0.447 * 500.0)
        self.assertAlmostEqual(ms[1, 0], 0.0)
        self.assertAlmostEqual(ms[0, 1], 2e-4 / 1.447)
        q = complex(-1e-3, 2e-3)
        self.assertAlmostEqual(anamorphic.abcd(q, np.array([[1.0, 5e-4], [0.0, 1.0]])), q + 5e-4)


class AnamorphicFamilyTest(unittest.TestCase):
    def test_elliptical_collinear_gets_a_cylindrical_telescope(self):
        result = api.design(load('T7'))
        self.assertEqual(result['status'], 'Computed')
        self.assertEqual(result['family'], 'direct_anamorphic')
        best = result['candidates'][0]
        self.assertGreaterEqual(best['metrics']['nonparaxial_overlap'], 0.95)
        lenses = best['scene']['lenses']
        self.assertEqual([l['id'] for l in lenses], ['L1', 'C1', 'C2', 'L2'])
        self.assertEqual([l.get('kind') for l in lenses], [None, 'cylindrical', 'cylindrical', None])
        for c in lenses[1:3]:
            self.assertLessEqual(c['clear_radius_um'] / abs(c['focal_length_um']), anamorphic.CYLINDER_NA + 1e-9)
        rows = {r['key']: r for r in result['families']}
        self.assertLess(rows['direct_lens_pair']['best_eta'] or 0, 0.95)  # rotational lenses keep the aspect ratio
        segments = best['scene']['path']['segments']
        for a, b in zip(segments, segments[1:]):
            np.testing.assert_allclose(a['end_mm'], b['start_mm'], atol=1e-9)
        self.assertEqual(len(best['lens_checks']), 4)
        json.dumps(result)

    def test_round_modes_skip_the_family(self):
        doc = load('T1')
        ports = adapt_ports(to_engine_problem(doc)['engine'])
        self.assertFalse(anamorphic.elliptical(ports)[0])

    def test_outputs_draw_and_mesh_the_cylinders(self):
        doc = load('T7')
        result = api.design(doc)
        asm = assembly.build(doc, result)
        self.assertEqual([p.numeral for p in asm.of_kind('lens')], [30, 32, 34, 36])
        self.assertIn('Cylindrical', asm.part('C1').name_ko)
        for numeral, label, kind, v, f in meshes.part_meshes(asm):
            t = v[f]
            volume = np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6
            self.assertGreater(volume, 0, label)


class LensBodyTest(unittest.TestCase):
    def test_fibre_through_a_lens_is_detected(self):
        doc = load('T3')
        engine = to_engine_problem(doc)['engine']
        ports = adapt_ports(engine)
        constraints = search_constraints(doc)
        material = lens_module.choose_material(ports.source, engine)
        lens = lens_module.design(ports.source, 0.005, material['index'], 'source')  # reaches past x = 1 mm
        self.assertIn('Target body', lens_module.lens_body_clash([lens], constraints))
        small = lens_module.design(ports.source, 0.02, material['index'], 'source')
        self.assertIsNone(lens_module.lens_body_clash([small], constraints))

    def test_body_points_fill_the_volume(self):
        doc = load('T1')
        result = api.design(doc)
        entry = result['candidates'][0]['scene']['lenses'][0]
        pts = lens_module.body_points(entry) * 1e3
        axis = np.asarray(entry['axis'])
        radial = np.linalg.norm(pts - np.outer(pts @ axis, axis) - (np.asarray(entry['flat_vertex_mm']) - axis * (np.asarray(entry['flat_vertex_mm']) @ axis)), axis=1)
        self.assertLess(np.min(radial), 0.03)  # samples on and near the axis, not only on the outline
        self.assertLessEqual(np.max(radial), entry['clear_radius_um'] * 1e-3 * 1.01)


class OneSidedStudyTest(unittest.TestCase):
    def test_forced_one_sided_lens_runs(self):
        doc = load('T5')
        engine = to_engine_problem(doc)['engine']
        family = lens_module.lens_family(engine, search_constraints(doc), guard=0.02, options=(0.01,), sides=['source'])
        self.assertEqual(family['sides'], ['source'])
        self.assertTrue(all(run['sides'] == ['source'] for run in family['runs']))


if __name__ == '__main__':
    unittest.main()
