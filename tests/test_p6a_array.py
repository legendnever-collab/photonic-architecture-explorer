"""P6a: multi-channel arrays (shared vs per-channel optics), telecentric search role, array fixtures."""

import json
import pathlib
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import api, array, search  # noqa: E402
from photonic_architecture_explorer.design_document import validate_document  # noqa: E402
from photonic_architecture_explorer.outputs import assembly, drawing, figures, report  # noqa: E402

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'


def load(name):
    return json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8'))


_CACHE = {}


def designed(name, spec=None):
    key = (name, json.dumps(spec, sort_keys=True))
    if key not in _CACHE:
        doc = load(name)
        if spec is not None:
            doc['array'] = spec
        _CACHE[key] = (doc, api.design(doc))
    return _CACHE[key]


class ValidationTest(unittest.TestCase):
    def test_array_keys(self):
        doc = load('S1')
        doc['array'] = {'channels': 8, 'pitch_um': 127.0, 'target_pitch_um': 250.0, 'source_axis': [0, 1, 0]}
        self.assertEqual(validate_document(doc), [])
        doc['array'] = {'channels': 1, 'pitch_um': 2.0, 'source_axis': [0, 0, 0], 'colour': 'red'}
        paths = sorted(i['path'] for i in validate_document(doc))
        self.assertEqual(paths, ['array', 'array.channels', 'array.pitch_um', 'array.source_axis'])


class GeometryTest(unittest.TestCase):
    def test_offsets_are_centred(self):
        class P:  # minimal Port stand-in
            sagittal = (0.0, 1.0, 0.0)
            direction = (1.0, 0.0, 0.0)

        class Ports:
            source = P()
        pairs, a_s, a_t = array.offsets({'channels': 4, 'pitch_um': 250.0}, Ports())
        np.testing.assert_allclose([ds[1] for ds, _ in pairs], [-375e-6, -125e-6, 125e-6, 375e-6])
        np.testing.assert_allclose(a_t, a_s)
        pairs, _, _ = array.offsets({'channels': 3, 'pitch_um': 100.0, 'target_pitch_um': 200.0}, Ports())
        np.testing.assert_allclose([dt[1] for _, dt in pairs], [-200e-6, 0.0, 200e-6])

    def test_afocal_error(self):
        f = 2e-3
        self.assertAlmostEqual(search.afocal_error([1 / f, 1 / f], 2 * f), 0.0)  # 4f relay: afocal
        self.assertAlmostEqual(search.afocal_error([1 / f, 1 / f], f), 1 / f)

    def test_widen_and_clip_reflectors(self):
        m = (np.zeros(3), np.array([0.0, 0, 1]), np.array([1.0, 0, 0]), np.array([0.0, 1, 0]), 10.0, 20.0, 3e-4, 2e-4, ())
        wide = array._widened([m], np.array([0.0, 1, 0]), 5e-4)[0]
        self.assertAlmostEqual(wide[6], 3e-4)
        self.assertAlmostEqual(wide[7], 7e-4)
        cut, widest = array._clipped([m], np.array([0.0, 1, 0]), 1e-4)
        self.assertAlmostEqual(cut[0][7], 1e-4)
        self.assertAlmostEqual(widest, 2e-4)


class StudyTest(unittest.TestCase):
    def test_s1_imaging_relay_reverses_the_array(self):
        doc, result = designed('S1', {'channels': 4, 'pitch_um': 250.0})
        a = result['array']
        self.assertEqual(a['status'], 'Computed')
        roles = {r for c in result['candidates'] for r in c.get('roles', [])}
        self.assertIn('telecentric_s', roles)  # the array asks for the most telecentric two-reflector relay
        rows = {r['candidate_id']: r for r in a['candidates']}
        exact = [r for r in rows.values() if r['family'] == 'exact']
        self.assertTrue(exact)
        for r in exact:  # two concave reflectors image the Source plane inverted (M ≈ −1)
            self.assertLess(r['magnification'], -0.9)
            self.assertEqual(r['channel_order'], 'reversed')
        self.assertTrue(0.9 < a['centre_eta'] <= 1.0 + 1e-9)
        json.dumps(result)
        self.assertNotIn('_system', json.dumps(result))

    def test_s6_per_channel_beats_shared(self):
        doc, result = designed('S6')
        a = result['array']
        self.assertEqual(a['better'], 'per_channel')
        self.assertGreaterEqual(a['score'], 0.95)
        self.assertTrue(a['per_channel']['valid'])
        self.assertGreater(a['per_channel']['widest_element_um'], 250)  # prescribed apertures exceed the pitch …
        self.assertGreaterEqual(a['per_channel']['eta'], 0.95)           # … but cutting them to it costs < 0.2 dB
        self.assertEqual(len(a['shared']['channels']), 4)

    def test_s6_127_is_limited_by_the_pitch(self):
        doc, result = designed('S6-127')
        self.assertLess(result['array']['score'], 0.95)

    def test_not_a_translation(self):
        doc, result = designed('S1', {'channels': 3, 'pitch_um': 250.0, 'target_pitch_um': 300.0})
        per = result['array']['per_channel']
        self.assertFalse(per['valid'])
        self.assertIn('translation', per['reason'])

    def test_report_section(self):
        doc, result = designed('S6')
        asm = assembly.build(doc, result)
        figs, _ = figures.figure_set(asm)
        html = report.build(asm, result, figs, drawing.sheet(asm), "1.0.0", '2026-01-01')
        self.assertIn('다채널 배열', html)

    def test_no_array_no_review(self):
        doc, result = designed('S1')
        self.assertIsNone(result['array'])
        roles = {r for c in result['candidates'] for r in c.get('roles', [])}
        self.assertNotIn('telecentric_s', roles)


if __name__ == '__main__':
    unittest.main()
