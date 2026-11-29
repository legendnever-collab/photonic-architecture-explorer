"""P4c: finite Port bodies and Families with 0, 1 and 3 reflectors."""

import copy
import json
import math
import pathlib
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import api, direct, single, three  # noqa: E402
from photonic_architecture_explorer.design_document import (port_bodies,  # noqa: E402
                                                             to_engine_problem, validate_document)
from photonic_architecture_explorer.external import adapt_ports  # noqa: E402
from photonic_architecture_explorer.search import PortBody  # noqa: E402

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'


def load(name):
    return json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8'))


def moved(name, position, direction):
    doc = copy.deepcopy(load(name))
    doc['ports']['source'].update(position_mm=[0, 0, 0], direction=[1, 0, 0], sagittal_axis=[0, 1, 0])
    doc['ports']['target'].update(position_mm=position, direction=direction, sagittal_axis=[0, 1, 0])
    return doc


class BodyTest(unittest.TestCase):
    def test_fibre_cylinder_and_half_space(self):
        fibre = PortBody('Source', 'fiber', (0, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 1, 0), radius=62.5e-6)
        self.assertTrue(fibre.contains([[-1e-3, 0, 50e-6]])[0])        # inside the cladding, behind the end
        self.assertFalse(fibre.contains([[-1e-3, 0, 80e-6]])[0])       # beside it
        self.assertFalse(fibre.contains([[1e-3, 0, 0]])[0])            # in front of the end face
        half = PortBody('Source', 'halfspace', (0, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 1, 0))
        self.assertTrue(half.contains([[-1e-3, 0, 5e-3]])[0])          # the old rule: everything behind the plane

    def test_auto_rule_and_validation(self):
        doc = load('S1')
        kinds = {b.name: b.kind for b in port_bodies(doc)}
        self.assertEqual(kinds, {'Source': 'fiber', 'Target': 'fiber'})  # SMF presets
        self.assertEqual({b.name: b.kind for b in port_bodies(load('S3'))}['Source'], 'halfspace')  # SiPh chip
        doc['constraints'] = {'port_bodies': {'source': {'kind': 'box', 'width_um': 500, 'height_um': 300}}}
        self.assertEqual(validate_document(doc), [])
        self.assertEqual(port_bodies(doc)[0].kind, 'box')
        doc['constraints'] = {'port_bodies': {'source': {'kind': 'sphere'}}}
        self.assertEqual([i['path'] for i in validate_document(doc)], ['constraints.port_bodies.source.kind'])

    def test_fibre_body_opens_the_downward_target(self):
        doc = moved('S1', [1.0, 0, 1.0], [0, 0, -1])
        self.assertEqual(api.design(doc)['status'], 'Computed')
        doc['constraints'] = {'port_bodies': {'source': {'kind': 'halfspace'}, 'target': {'kind': 'halfspace'}}}
        self.assertEqual(api.design(doc)['status'], 'Fail')  # the pre-P4c half-space covers the Source axis


class DirectTest(unittest.TestCase):
    def test_free_space_matches_the_gaussian_formula(self):
        doc = moved('S1', [0.5, 0, 0], [1, 0, 0])
        ports = adapt_ports(to_engine_problem(doc)['engine'])
        info = direct.collinear(ports)
        self.assertTrue(info['collinear'])
        free = direct.free_space(ports, info)
        w0 = ports.source.mode.parameters()[0]['radius_m']
        zr = math.pi * w0 ** 2 / ports.source.mode.wavelength
        self.assertAlmostEqual(free['eta'], 1 / (1 + (0.5e-3 / (2 * zr)) ** 2), delta=1e-9)  # identical waists, gap D

    def test_overlap_of_rotated_elliptical_modes(self):
        k = 2 * math.pi / 1.31e-6
        Q = np.diag([1 / complex(0, 1e-4), 1 / complex(0, 4e-4)])
        rot = np.array([[0, 1], [1, 0]])
        self.assertAlmostEqual(direct.overlap(Q, Q, k), 1.0, places=12)
        self.assertAlmostEqual(direct.overlap(Q, rot @ Q @ rot.T, k), 2 * math.sqrt(1 * 4) / 5 * 2 * math.sqrt(4) / 5,
                               places=9)  # axes swapped: product of two 1-D overlaps with z_R ratio 4

    def test_collinear_smf_gets_a_lens_pair(self):
        result = api.design(moved('S1', [2.0, 0, 0], [1, 0, 0]))
        self.assertEqual(result['status'], 'Computed')
        self.assertEqual(result['family'], 'direct_lens_pair')
        best = result['candidates'][0]
        self.assertGreaterEqual(best['metrics']['nonparaxial_overlap'], 0.95)
        self.assertEqual(len(best['scene']['lenses']), 2)
        self.assertEqual(best['scene']['mirrors'], [])
        segments = best['scene']['path']['segments']
        for a, b in zip(segments, segments[1:]):
            np.testing.assert_allclose(a['end_mm'], b['start_mm'], atol=1e-12)
        json.dumps(result)

    def test_butt_coupling_is_free_space(self):
        result = api.design(moved('S1', [0.02, 0, 0], [1, 0, 0]))
        self.assertEqual(result['family'], 'direct_free')
        self.assertGreater(result['candidates'][0]['metrics']['normalized_mode_overlap'], 0.95)


class SingleTest(unittest.TestCase):
    def test_intersection_and_symmetric_exact_match(self):
        doc = moved('S1', [2.0, 0, 2.0], [0, 0, 1])
        ports = adapt_ports(to_engine_problem(doc)['engine'])
        hit = single.intersection(ports)
        self.assertAlmostEqual(hit['a_m'], 2e-3, delta=1e-12)
        self.assertAlmostEqual(hit['c_m'], 2e-3, delta=1e-12)
        found = single.design(ports)
        # one refocusing reflector for an SMF exceeds the 3w·|κ| guard (≈ 3–4 × the 0.09 rad divergence)
        self.assertEqual(found['status'], 'Fail')
        self.assertIn('footprint/curvature', found['reason'])

    def test_lens_single_reflector_is_exact_and_compared(self):
        result = api.design(moved('S1', [2.0, 0, 2.0], [0, 0, 1]))
        rows = {r['key']: r for r in result['families']}
        self.assertEqual(rows['lens_single_reflector']['status'], 'Computed')
        self.assertGreaterEqual(rows['lens_single_reflector']['best_eta'], 0.95)
        self.assertTrue(rows['two_reflector']['selected'])  # same η, fewer elements (2 < 3)


class ThreeTest(unittest.TestCase):
    def test_plane_rules(self):
        ports = adapt_ports(to_engine_problem(moved('S1', [0, 0, 1.0], [-1, 0, 0]))['engine'])
        self.assertIsNotNone(three.plane(ports))
        skew = adapt_ports(to_engine_problem(moved('S1', [1.0, 0.5, 1.0], [0, 0, 1]))['engine'])
        self.assertIsNone(three.plane(skew))

    def test_u_turn_lens_rescues_two_reflectors(self):
        result = api.design(load('T5'))
        self.assertEqual(result['family'], 'lens_two_reflector')  # curvature failure → Port lens (P4c rescue)
        self.assertGreaterEqual(result['candidates'][0]['metrics']['nonparaxial_overlap'], 0.95)
        self.assertEqual(result['lens_review']['trigger'], 'curvature')

    def test_u_turn_needs_lens_and_three_reflectors(self):
        result = api.design(load('T6'))
        self.assertEqual(result['status'], 'Computed')
        self.assertEqual(result['family'], 'lens_three_reflector')
        best = result['candidates'][0]
        self.assertEqual(len(best['scene']['mirrors']), 3)
        self.assertEqual(best['scene']['mirrors'][1]['curvature_ts_per_m'], [0.0, 0.0])  # the flat fold
        self.assertGreaterEqual(best['metrics']['nonparaxial_overlap'], 0.95)
        rows = {r['key']: r for r in result['families']}
        self.assertTrue(rows['lens_three_reflector']['selected'])


class GuidanceTest(unittest.TestCase):
    def test_weak_result_lists_every_structure_tried(self):
        result = api.design(load('T3'))  # tight 1 mm fold: lenses and reflectors collide with the fibre bodies
        rows = {r['key'] for r in result['families']}
        self.assertTrue({'two_reflector', 'lens_two_reflector', 'three_reflector', 'lens_three_reflector'} <= rows)
        message = next(g['message'] for g in result['guidance'] if g['kind'] == 'topology')
        self.assertIn('시도한 구조', message)
        self.assertIn('Port 몸체', message)

    def test_reason_mapping_prefers_the_dominant_rejection(self):
        text = api._reason_ko('No valid two-reflector candidate; most rejected: constraint: reflector enters the Target body')
        self.assertIn('Port 몸체', text)
        self.assertIn('곡률', api._reason_ko('slope: footprint/curvature guard exceeded'))


if __name__ == '__main__':
    unittest.main()
