"""P9: Fresnel, metal and TIR reflection, polarization ray tracing, loss budget, literature comparison."""

import math
import unittest

import numpy as np

from photonic_architecture_explorer import losses
from photonic_architecture_explorer.design_document import validate_losses


def reflectance(n1, n2, cos_i):
    rs, rp, *_ = losses.fresnel(n1, n2, cos_i)
    return abs(rs) ** 2, abs(rp) ** 2


class Fresnel(unittest.TestCase):

    def test_energy_is_conserved_and_normal_incidence_is_the_textbook_value(self):
        for n1, n2 in [(1.0, 1.4468), (1.4468, 1.0), (1.0, 3.5005), (1.52, 1.4468)]:
            for deg in (0, 10, 25, 40):
                c = math.cos(math.radians(deg))
                if n1 > n2 and math.sin(math.radians(deg)) * n1 / n2 >= 1:
                    continue
                R_s, R_p = reflectance(n1, n2, c)
                *_, T_s, T_p = losses.fresnel(n1, n2, c)
                self.assertAlmostEqual(R_s + T_s, 1.0, places=12)
                self.assertAlmostEqual(R_p + T_p, 1.0, places=12)
            R0 = reflectance(n1, n2, 1.0)[0]
            self.assertAlmostEqual(R0, ((n1 - n2) / (n1 + n2)) ** 2, places=14)
        self.assertAlmostEqual(reflectance(1.0, 3.5, 1.0)[0], 0.30864, places=5)      # uncoated Si: 30.9 % per face

    def test_brewster_and_total_internal_reflection(self):
        n1, n2 = 1.0, 1.4468
        brewster = math.atan(n2 / n1)
        self.assertLess(reflectance(n1, n2, math.cos(brewster))[1], 1e-28)
        critical = math.asin(1 / 1.4468)
        R_s, R_p = reflectance(1.4468, 1.0, math.cos(critical + 0.05))
        self.assertAlmostEqual(R_s, 1.0, places=12)
        self.assertAlmostEqual(R_p, 1.0, places=12)

    def test_metal_reflectance_from_n_and_k(self):
        n = complex(0.392, 8.875)
        R = reflectance(1.0, n, 1.0)[0]
        self.assertAlmostEqual(R, ((n.real - 1) ** 2 + n.imag ** 2) / ((n.real + 1) ** 2 + n.imag ** 2), places=13)
        R_s, R_p = reflectance(1.0, n, math.cos(math.radians(45)))
        self.assertGreater(R_s, R_p)                                        # metals: s reflects more than p at 45°
        nm, source = losses.metal_index('gold', 1.31e-6)
        self.assertAlmostEqual(nm.real, 0.392, places=3)
        self.assertAlmostEqual(nm.imag, 8.875, places=3)
        self.assertIn('Johnson', source)
        with self.assertRaises(losses.LossError):
            losses.metal_index('gold', 0.6e-6)

    def test_literature_gold_mirror(self):
        """Gate (P9): the gold reflectance the budget uses (Johnson & Christy 1972) against an independent measurement
        of evaporated gold (Olmon et al., Phys. Rev. B 86, 235147 (2012); n, k interpolated, refractiveindex.info):
        normal incidence at 1310 / 1550 nm. Recorded difference ≈ 0.75 % / 0.6 % (≈ 0.03 dB per mirror): Johnson &
        Christy's films reflect less in the near infrared."""
        for lam, olmon, expect in [(1.31e-6, complex(0.243, 8.935), 0.0075), (1.55e-6, complex(0.3226, 10.62), 0.006)]:
            jc = losses.metal_index('gold', lam)[0]
            r_jc = reflectance(1.0, jc, 1.0)[0]
            r_ol = reflectance(1.0, olmon, 1.0)[0]
            self.assertGreater(r_jc, 0.975)
            self.assertAlmostEqual(r_ol - r_jc, expect, delta=0.002)


class Polarization(unittest.TestCase):

    def test_ideal_mirror_matches_the_perfect_conductor_law(self):
        """P(E) for r_s = −1, r_p = +1 equals E_r = −E + 2(E·N)N (tangential E reverses, normal E kept)."""
        rng = np.random.default_rng(1)
        for _ in range(5):
            d_in = losses._unit(rng.normal(size=3))
            N = losses._unit(rng.normal(size=3))
            if abs(d_in @ N) < 0.2:
                continue
            N = N if d_in @ N > 0 else -N
            d_out = d_in - 2 * (d_in @ N) * N
            s = losses._s_axis(d_in, N, np.array([0.0, 1.0, 0.0]))
            P = losses.p_matrix(d_in, d_out, s, -1.0, 1.0)
            E = np.cross(d_in, rng.normal(size=3))
            np.testing.assert_allclose(P @ E, -E + 2 * (E @ N) * N, atol=1e-12)

    def _scene(self, points, mirrors=(), indices=None):
        segments = []
        for k, (a, b) in enumerate(zip(points[:-1], points[1:])):
            d = np.subtract(b, a)
            seg = {'start_mm': list(a), 'end_mm': list(b), 'length_mm': float(np.linalg.norm(d)),
                   'direction': list(d / np.linalg.norm(d)), 's_axis': [0.0, 1.0, 0.0] if k == 0 else [0.0, 0.0, 1.0]}
            if indices:
                seg['index'] = indices[k]
            segments.append(seg)
        return {'path': {'segments': segments}, 'mirrors': [{'id': f'M{i + 1}', 'vertex_mm': list(m)} for i, m in enumerate(mirrors)]}

    def test_out_of_plane_periscope_rotates_the_polarization(self):
        """+x → mirror → +y → mirror → +z: two folds in perpendicular planes; ideal mirrors keep the power and
        PDL is 0, and the result is independent of which E is launched."""
        pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 1, 1)]
        scene = self._scene(pts, mirrors=pts[1:3])
        events, P, (d0, s0, t0), d_end = losses.walk(scene, 1.0, 1.0, None, 1.31e-6, {'mirror': 'ideal'})
        self.assertEqual([e['kind'] for e in events], ['mirror', 'mirror'])
        for E in (s0, t0):
            out = P @ E
            self.assertAlmostEqual(float(np.linalg.norm(out)), 1.0, places=12)
            self.assertAlmostEqual(float(abs(out @ d_end)), 0.0, places=12)

    def test_budget_of_a_glass_plate_and_two_gold_mirrors(self):
        doc = {'ambient_index': 1.0, 'wavelength_nm': 1310.0,
               'ports': {'source': {'label': 'SSC'}, 'target': {'label': 'SSC'}}, 'losses': {'port_facets': 'none'}}
        # air → glass → air at normal incidence: two faces of R = 3.36 %
        scene = self._scene([(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)], indices=[1.0, 1.4468, 1.0])
        b = losses.budget({'scene': scene}, doc, 1.0, None, 0.9)
        R = ((1.4468 - 1) / (1.4468 + 1)) ** 2
        self.assertAlmostEqual(b['transmission']['average'], (1 - R) ** 2, places=12)
        self.assertAlmostEqual(b['total_coupling']['s_axis'], 0.9 * (1 - R) ** 2, places=12)
        self.assertAlmostEqual(b['pdl_db'], 0.0, places=9)
        doc['losses'] = {'port_facets': 'none', 'block_coating': 'ar', 'lens_coating': 'ar', 'ar_reflectance': 0.005}
        b = losses.budget({'scene': scene}, doc, 1.0, None, 1.0)
        self.assertAlmostEqual(b['transmission']['average'], 0.995 ** 2, places=12)
        # a planar 90° + 90° fold on gold: PDL from |r_s|² ≠ |r_p|² at 45°
        pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (2, 1, 0)]
        b = losses.budget({'scene': self._scene(pts, mirrors=pts[1:3])}, {**doc, 'losses': {'port_facets': 'none'}}, 1.0, None, 1.0)
        nm = losses.metal_index('gold', 1.31e-6)[0]
        R_s, R_p = reflectance(1.0, nm, math.cos(math.radians(45)))
        self.assertAlmostEqual(b['transmission']['s_axis'] * b['transmission']['t_axis'], (R_s * R_p) ** 2, places=12)
        self.assertAlmostEqual(b['pdl_db'], 10 * math.log10((R_s / R_p) ** 2), places=9)
        self.assertEqual([i['item'] for i in b['items']], ['mode', 'mirrors'])


class Document(unittest.TestCase):

    def test_validation(self):
        self.assertEqual(validate_losses({'lens_coating': 'ar', 'mirror': 'aluminum', 'ar_reflectance': 0.001,
                                          'port_facets': {'source': 1.4677}, 'absorption_db_per_mm': {'lens': 0.1}}), [])
        paths = {i['path'] for i in validate_losses({'mirror': 'copper', 'ar_reflectance': 0.5, 'port_facets': 'x',
                                                     'absorption_db_per_mm': {'glass': 1}, 'colour': 1})}
        self.assertEqual(paths, {'losses', 'losses.mirror', 'losses.ar_reflectance', 'losses.port_facets',
                                 'losses.absorption_db_per_mm'})


if __name__ == '__main__':
    unittest.main()
