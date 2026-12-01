"""P10: sampled-field and grating-coupler Ports, elliptical near-field check, fold mirror in the close-lens family."""

import math
import unittest

import numpy as np
from scipy.optimize import minimize

from photonic_architecture_explorer import closelens, fields, wave
from photonic_architecture_explorer.gaussian import Gaussian

LAM = 1.31e-6
X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


def port(position, direction, sagittal, mfd=(9.2, 9.2)):
    return {'position_mm': position, 'direction': direction, 'sagittal_axis': sagittal, 'mfd_um': list(mfd),
            'wavefront_curvature_per_m': [0.0, 0.0]}


class Fit(unittest.TestCase):

    def test_sampled_gaussian_is_recovered(self):
        """Gate (P10): an exactly Gaussian sampled field (elliptical, curved, offset, tilted) gives back its
        parameters and a content of 1 (analytic: 1)."""
        k = 2 * math.pi / LAM
        st = ss = 0.15e-6
        t = (np.arange(161) - 80) * st
        s = (np.arange(121) - 60) * ss
        T, S = np.meshgrid(t, s)
        truth = [4.0e-6, 2.5e-6, 1500.0, -800.0, 0.4e-6, -0.3e-6, 2e-3, -1e-3]
        f = fields.fit_gaussian(fields._gaussian(T, S, k, truth), st, ss, LAM, 1.0)
        self.assertAlmostEqual(f['content'], 1.0, delta=1e-6)
        np.testing.assert_allclose(f['waist_radius_m'], truth[:2], rtol=1e-5)
        np.testing.assert_allclose(f['curvature_per_m'], truth[2:4], rtol=1e-4)
        np.testing.assert_allclose(f['offset_m'], truth[4:6], atol=1e-11)
        np.testing.assert_allclose(f['tilt_rad'], truth[6:], atol=1e-8)

    def test_uniform_grating_content_is_the_analytic_80_percent(self):
        """Gate (P10): the best overlap of an exponentially decaying near field (uniform grating) with a Gaussian is
        0.80098 (1D optimum, computed here; ≈ 80 % in Taillaert et al., Jpn. J. Appl. Phys. 45, 6071 (2006)); the
        across direction is Gaussian, so the 2D content equals it. Difference ≤ 1e-3."""
        x = np.linspace(0, 40, 400001)
        f = np.exp(-x)
        def neg(p):
            g = np.exp(-((x - p[1]) / p[0]) ** 2)
            return -np.trapezoid(f * g, x) ** 2 / (np.trapezoid(f * f, x) * math.sqrt(math.pi / 2) * p[0])
        analytic = -minimize(neg, [0.7, 0.5], method='Nelder-Mead', options={'xatol': 1e-9, 'fatol': 1e-13}).fun
        self.assertAlmostEqual(analytic, 0.80098, places=4)
        for decay, theta in ((7.6e-6, 0.0), (12e-6, math.radians(10))):
            E, st, ss, _ = fields.grating_field(theta, decay, 200e-6, 10.4e-6)
            fit = fields.fit_gaussian(E, st, ss, LAM, 1.0)
            self.assertAlmostEqual(fit['content'], analytic, delta=1e-3)
            self.assertAlmostEqual(2 * fit['waist_radius_m'][1], 10.4e-6, delta=1e-9)

    def test_grating_equation(self):
        theta = fields.grating_angle(0.4895e-6, 2.85, LAM, 1.0)
        self.assertAlmostEqual(math.sin(theta), 2.85 - 1.31 / 0.4895, places=12)
        with self.assertRaises(fields.FieldError):
            fields.grating_angle(0.2e-6, 2.85, LAM, 1.0)


class Resolve(unittest.TestCase):

    def doc(self, target):
        return {'wavelength_nm': 1310.0, 'ambient_index': 1.0, 'ports': {'source': port([0, 0, 0], X, Y), 'target': target}}

    def test_grating_target_is_the_reverse_of_its_emission(self):
        g = {'period_um': 0.4895, 'n_eff': 2.85, 'decay_length_um': 7.6, 'length_um': 60.0, 'mfd_across_um': 10.4,
             'surface_normal': [0, 0, -1], 'waveguide_direction': [-1, 0, 0]}
        doc, info = fields.resolve(self.doc({'position_mm': [0.5, 0, 0.45], 'grating': g}))
        p = doc['ports']['target']
        theta = math.radians(info['target']['emission_angle_deg'])
        np.testing.assert_allclose(p['direction'], [math.sin(theta), 0, math.cos(theta)], atol=1e-12)
        np.testing.assert_allclose(np.abs(p['sagittal_axis']), [0, 1, 0], atol=1e-12)
        self.assertEqual(p['position_mm'], [0.5, 0, 0.45])
        self.assertAlmostEqual(info['target']['grating_start_before_centre_um'], 3.8, delta=0.05)   # |E|² centroid L_d/2
        self.assertNotIn('grating', p)
        self.assertEqual(fields.validate(self.doc({'position_mm': [0, 0, 1], 'grating': {**g, 'n_eff': 9}}))[0]['path'],
                         'ports.target.grating.n_eff')

    def test_sampled_field_with_offset_and_tilt_moves_the_port(self):
        k = 2 * math.pi / LAM
        step = 0.2e-6
        u = (np.arange(64) - 31.5) * step
        T, S = np.meshgrid(u, u)
        E = fields._gaussian(T, S, k, [2.0e-6, 2.0e-6, 0.0, 0.0, 0.5e-6, 0.0, 5e-3, 0.0])
        spec = {'re': E.real.tolist(), 'im': E.imag.tolist(), 'step_t_um': 0.2, 'step_s_um': 0.2}
        target = {**port([1, 0, 0], X, Y), 'field': spec}
        self.assertEqual(fields.validate(self.doc(target)), [])
        doc, info = fields.resolve(self.doc(target))
        p = doc['ports']['target']
        t_axis = np.cross(Y, X)                    # t = s × d
        np.testing.assert_allclose(p['position_mm'], (np.array([1, 0, 0]) + 0.5e-3 * t_axis).tolist(), atol=1e-9)
        self.assertAlmostEqual(float(np.dot(p['direction'], t_axis)), 5e-3, delta=1e-6)
        self.assertAlmostEqual(info['target']['content'], 1.0, delta=1e-6)
        self.assertAlmostEqual(p['mfd_um'][0], 4.0, delta=1e-4)


class Elliptical(unittest.TestCase):

    def test_elliptical_field_check_matches_the_analytic_overlap(self):
        """Gate (P10): elliptical, mismatched modes through free space and through a weak surface: the per-axis
        field check against the paraxial (ABCD) overlap, difference ≤ 1e-3."""
        qs = Gaussian.from_radii((4.0e-6, 2.5e-6), LAM, 1.0).q
        qt = Gaussian.from_radii((5.0e-6, 3.5e-6), LAM, 1.0).q
        L = 300e-6
        r = wave.check(wave.Stack(L, 1.0, []), LAM, qs, qt, 60e-6)
        analytic = closelens.overlap_axes(tuple(q + L for q in qs), qt, LAM, 1.0)
        self.assertEqual(r['status'], 'Computed')
        self.assertIn('elliptical', r)
        self.assertAlmostEqual(r['normalized_mode_overlap'], analytic, delta=1e-3)
        # a weak plano-convex surface (f ≈ 4.5 mm) 100 µm in: paraxial ABCD vs field check
        c = 1 / 2.0e-3
        surf = wave.Surface(100e-6, c, 0.0, (), 1.0, 1.45, 60e-6, 'absent')
        q_end, n_end = closelens.trace(qs, 1.0, [(100e-6, 1.0, 1.45, c)], L)
        analytic = closelens.overlap_axes(q_end, Gaussian.from_radii((5.0e-6, 3.5e-6), LAM, 1.45).q, LAM, n_end)
        r = wave.check(wave.Stack(L, 1.0, [surf]), LAM, qs, Gaussian.from_radii((5.0e-6, 3.5e-6), LAM, 1.45).q, 120e-6)
        self.assertAlmostEqual(r['normalized_mode_overlap'], analytic, delta=1e-3)


class Fold(unittest.TestCase):

    def test_two_axes_meeting_at_a_mirror_are_unfolded(self):
        doc = {'wavelength_nm': 1310.0, 'ambient_index': 1.0,
               'ports': {'source': port([0, 0, 0], X, Y), 'target': port([0.4, 0, 0.5], Z, Y)}}
        lay, why = closelens.layout(doc)
        self.assertIsNone(why)
        self.assertAlmostEqual(lay.length, 0.9e-3, delta=1e-12)
        self.assertAlmostEqual(lay.fold['z'], 0.4e-3, delta=1e-12)
        self.assertAlmostEqual(lay.fold['incidence_deg'], 45.0, places=9)
        np.testing.assert_allclose(closelens._world(lay, 0.9e-3), [0.4e-3, 0, 0.5e-3], atol=1e-15)
        np.testing.assert_allclose(closelens._world(lay, 0.2e-3), [0.2e-3, 0, 0], atol=1e-15)
        np.testing.assert_allclose(closelens._world_dir(lay, 0.6e-3, lay.axis), Z, atol=1e-15)
        doc['ports']['target'] = port([0.4, 0.1, 0.5], Z, Y)        # axes skew: neither coaxial nor meeting
        self.assertIsNone(closelens.layout(doc)[0])


if __name__ == '__main__':
    unittest.main()
