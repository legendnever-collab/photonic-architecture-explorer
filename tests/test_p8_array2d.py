"""P8: 2D arrays (rows × columns), position-error Monte Carlo, neighbour-lens crosstalk, FAU body."""

import math
import unittest

import numpy as np

from photonic_architecture_explorer import array, array_tolerance, closelens, wave
from photonic_architecture_explorer.design_document import port_body_spec, validate_array
from photonic_architecture_explorer.gaussian import Gaussian

LAM = 1.31e-6
X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


def q_of(w0, n=1.0, z=0.0):
    return Gaussian.from_radii((w0, w0), LAM, n).q[0] + z


class Geometry(unittest.TestCase):

    def test_rows_and_columns_are_centred(self):
        g = array.grid({'channels': 3, 'pitch_um': 127.0, 'rows': 2, 'row_pitch_um': 250.0}, X, Y)
        self.assertEqual(len(g['channels']), 6)
        np.testing.assert_allclose(g['b_s'], Z)                       # row axis = direction × column axis
        src = np.array([c['source'] for c in g['channels']])
        np.testing.assert_allclose(src.mean(axis=0), 0.0, atol=1e-15)
        np.testing.assert_allclose(sorted(set(np.round(src[:, 1] * 1e6, 6))), [-127.0, 0.0, 127.0])
        np.testing.assert_allclose(sorted(set(np.round(src[:, 2] * 1e6, 6))), [-125.0, 125.0])
        self.assertEqual([(c['row'], c['column']) for c in g['channels']][:4], [(1, 1), (1, 2), (1, 3), (2, 1)])
        self.assertAlmostEqual(g['min_pitch'], 127e-6)
        t = array.grid({'channels': 2, 'pitch_um': 127.0, 'rows': 2, 'target_pitch_um': 100.0, 'target_row_pitch_um': 50.0}, X, Y)
        tgt = np.array([c['target'] for c in t['channels']])
        np.testing.assert_allclose(sorted(set(np.round(tgt[:, 2] * 1e6, 6))), [-25.0, 25.0])

    def test_validation(self):
        ok = {'channels': 8, 'pitch_um': 127.0, 'rows': 6, 'row_pitch_um': 127.0,
              'position_errors': {'array_shift_um': 0.4, 'trials': 500}}
        self.assertEqual(validate_array(ok), [])
        self.assertEqual(validate_array({'channels': 48, 'pitch_um': 127.0}), [])
        paths = {i['path'] for i in validate_array({'channels': 8, 'pitch_um': 127.0, 'rows': 9})}
        self.assertIn('array.rows', paths)                            # 72 channels > 64
        paths = {i['path'] for i in validate_array({'channels': 2, 'pitch_um': 127.0, 'row_pitch_um': 2,
                                                    'position_errors': {'trials': 5}})}
        self.assertTrue({'array.row_pitch_um', 'array.position_errors.trials'} <= paths)
        self.assertTrue(validate_array({'channels': 2, 'pitch_um': 127.0, 'position_errors': {'lens_um': 1}}))

    def test_fibre_array_gets_a_fau_block(self):
        doc = {'ports': {'source': {'position_mm': [0, 0, 0], 'direction': [1, 0, 0], 'sagittal_axis': [0, 1, 0],
                                    'label': 'SMF-28 Ultra'},
                         'target': {'position_mm': [1, 0, 0], 'direction': [1, 0, 0], 'sagittal_axis': [0, 1, 0],
                                    'label': 'SSC'}},
               'array': {'channels': 8, 'pitch_um': 127.0, 'rows': 6}}
        kind, spec = port_body_spec(doc, 'source')
        self.assertEqual(kind, 'box')
        self.assertAlmostEqual(spec['width_um'], 2 * (3.5 * 127 + 500))
        self.assertAlmostEqual(spec['height_um'], 2 * (2.5 * 127 + 1000))
        self.assertEqual(port_body_spec(doc, 'target')[0], 'halfspace')
        del doc['array']
        self.assertEqual(port_body_spec(doc, 'source')[0], 'fiber')


class Overlap(unittest.TestCase):

    def test_offset_and_tilt_overlap_matches_numerical_integration(self):
        k = 2 * math.pi * 1.45 / LAM
        x = np.linspace(-60e-6, 60e-6, 40001)
        for q1, q2, dx, th in [(q_of(4e-6, 1.45) + 30e-6, q_of(5e-6, 1.45), 1.3e-6, 4e-3),
                               (q_of(10e-6, 1.45) - 200e-6, q_of(9e-6, 1.45) + 50e-6, -2.0e-6, -6e-3),
                               (q_of(3e-6, 1.45), q_of(3e-6, 1.45), 0.0, 0.0)]:
            u1 = np.exp(-1j * k * (x - dx) ** 2 / (2 * q1) - 1j * k * th * x)
            u2 = np.exp(-1j * k * x ** 2 / (2 * q2))
            num = abs(np.trapezoid(u1 * np.conj(u2), x)) ** 2 / (np.trapezoid(abs(u1) ** 2, x) * np.trapezoid(abs(u2) ** 2, x))
            self.assertAlmostEqual(float(array_tolerance.overlap_1d(q1, q2, k, dx, th)), num, places=9)
        # aligned: the closelens overlap of P7a
        self.assertAlmostEqual(float(array_tolerance.overlap_1d(q_of(4e-6) + 1e-5, q_of(5e-6), 2 * math.pi / LAM, 0, 0)) ** 2,
                               closelens.overlap_axes((q_of(4e-6) + 1e-5,) * 2, (q_of(5e-6),) * 2, LAM, 1.0), places=12)

    def test_centroid_through_a_decentred_4f_relay(self):
        f = 1e-3
        # thin lenses in air: a surface of power 1/f into n = 2 and a flat exit at the same z
        elements = [(f, 1.0, 2.0, 1 / f), (f, 2.0, 1.0, 0.0), (3 * f, 1.0, 2.0, 1 / f), (3 * f, 2.0, 1.0, 0.0)]
        groups = [0, 0, 1, 1]
        # point source at the front focus offset by e: imaged to −e with no tilt (magnification −1, reduced frame)
        y, u, n = array_tolerance._ray(elements, groups, np.zeros((2, 1)), np.array([2e-6]), np.zeros(1), 1.0, 0.0, 4 * f)
        self.assertAlmostEqual(float(y[0]), -2e-6, delta=1e-15)
        self.assertAlmostEqual(float(u[0]), 0.0, delta=1e-12)
        # first lens decentred by δ: the beam lands at +δ with slope −δ/f (thin-lens algebra)
        d = 0.5e-6
        y, u, n = array_tolerance._ray(elements, groups, np.array([[d], [0.0]]), np.zeros(1), np.zeros(1), 1.0, 0.0, 4 * f)
        self.assertAlmostEqual(float(y[0]), d, delta=1e-15)
        self.assertAlmostEqual(float(u[0]), -d / f, delta=1e-12)


class Crosstalk(unittest.TestCase):

    def test_disk_fraction_integrates_to_the_disk_area(self):
        r = np.linspace(0, 400e-6, 200001)
        for p, R in [(127e-6, 50e-6), (30e-6, 60e-6), (0.0, 40e-6)]:
            area = np.trapezoid(wave.disk_fraction(r, p, R) * 2 * np.pi * r, r)
            self.assertAlmostEqual(area / (math.pi * R * R), 1.0, places=4)

    def test_gaussian_neighbour_power_matches_brute_force(self):
        w, R, d = 10e-6, 30e-6, 50e-6
        x = np.linspace(d - R, d + R, 1601)
        yy = np.linspace(-R, R, 1601)
        X_, Y_ = np.meshgrid(x, yy)
        intensity = 2 / (math.pi * w * w) * np.exp(-2 * (X_ ** 2 + Y_ ** 2) / w ** 2) * (((X_ - d) ** 2 + Y_ ** 2) <= R * R)
        brute = np.trapezoid(np.trapezoid(intensity, yy, axis=0), x)
        self.assertAlmostEqual(closelens.neighbour_power(w, R, d) / brute, 1.0, delta=5e-3)

    def test_field_neighbour_power_in_free_space_is_the_gaussian_tail(self):
        """No elements: the radial field at z is the Gaussian of radius w(z), so both calculations agree."""
        q0 = (q_of(4.6e-6),) * 2
        z = 400e-6
        frac, _, _ = wave.neighbour_power(wave.Stack(1e-3, 1.0, []), LAM, q0, z, 60e-6, 25e-6)
        w = closelens.radius(q0[0] + z, LAM, 1.0)
        self.assertAlmostEqual(frac / closelens.neighbour_power(w, 25e-6, 60e-6), 1.0, delta=0.02)


class Roles(unittest.TestCase):

    def test_two_dimensional_arrays_ask_for_both_telecentric_axes(self):
        from photonic_architecture_explorer.api import array_roles
        self.assertIn('telecentric_both', array_roles({'array': {'channels': 8, 'pitch_um': 127, 'rows': 6}}, None))
        self.assertEqual(array_roles({'array': {'channels': 8, 'pitch_um': 127}}, None), ('telecentric_s',))


if __name__ == '__main__':
    unittest.main()
