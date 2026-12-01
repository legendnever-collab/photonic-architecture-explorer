"""P7b: manufacturing profiles, GRIN fibre lenses, lens layers on faces, one-sided lenses."""

import math
import unittest

from photonic_architecture_explorer import closelens, fabrication, wave
from photonic_architecture_explorer.design_document import validate_document
from photonic_architecture_explorer.gaussian import DomainError, Gaussian

LAM = 1.31e-6
SILICA = 1.4468


def q_of(w0, n):
    return Gaussian.from_radii((w0, w0), LAM, n).q


class Profiles(unittest.TestCase):

    def test_every_limit_has_provenance_and_source(self):
        for p in fabrication.table():
            self.assertIn(p['material_provenance'], ('literature', 'assumed'))
            for key, limit in p['limits'].items():
                self.assertIn(limit['provenance'], ('literature', 'assumed'), key)
                self.assertTrue(limit['source'])
        self.assertEqual({p['category'] for p in fabrication.table()},
                         {'유리 MLA', '폴리머(3D 프린트·NIL)', 'Fiber 끝 Lens·GRIN', 'Si Lens', 'Glass molding', 'Glass injection molding'})

    def test_materials(self):
        self.assertAlmostEqual(fabrication.material('polymer_3d', LAM)['index'], 1.4944, places=3)   # Gissibl 2017 Cauchy
        self.assertAlmostEqual(fabrication.material('silicon', LAM)['index'], 3.50, places=2)
        self.assertAlmostEqual(fabrication.material('glass_mla', LAM)['index'], SILICA, places=3)
        gp = fabrication.grin_parameters(LAM)
        self.assertAlmostEqual(math.sqrt(gp['n0'] ** 2 - gp['n_clad'] ** 2), 0.275, places=9)   # NA definition
        self.assertAlmostEqual(gp['n0'] * math.sqrt(1 - (gp['g'] * gp['core_radius']) ** 2), gp['n_clad'], places=9)
        with self.assertRaises(DomainError):
            fabrication.material('silicon', 1.0e-6)   # absorbing

    def test_document_accepts_fabrication(self):
        base = {'schema': 'pae.design/1', 'wavelength_nm': 1310.0, 'ambient_index': 1.0,
                'ports': {name: {'position_mm': [i, 0, 0], 'direction': [1, 0, 0], 'sagittal_axis': [0, 1, 0],
                                 'mfd_um': [9.2, 9.2], 'wavefront_curvature_per_m': [0, 0]}
                          for i, name in enumerate(('source', 'target'))}}
        self.assertEqual(validate_document({**base, 'lens_design': {'fabrication': 'all'}}), [])
        self.assertEqual(validate_document({**base, 'lens_design': {'fabrication': ['silicon', 'fiber_grin']}}), [])
        self.assertTrue(validate_document({**base, 'lens_design': {'fabrication': ['diamond']}}))


class Forms(unittest.TestCase):

    def test_grin_quarter_pitch_matches_the_ray_matrix(self):
        gp = fabrication.grin_parameters(LAM)
        side = closelens._grin_side(q_of(4.6e-6, 1.0), 1.0, LAM, 0.25, 1e-3, 1e-3)
        self.assertAlmostEqual(side.notes['grin_length_um'], math.pi / (2 * gp['g']) * 1e6, places=6)
        w_expected = LAM / (math.pi * gp['n0'] * 4.6e-6 * gp['g'])   # collimated waist at a quarter pitch
        self.assertAlmostEqual(side.notes['beam_radius_at_end_um'], w_expected * 1e6, delta=0.05)
        length = side.extent[1] + 100e-6
        q_in = closelens._port_q(q_of(4.6e-6, 1.0), 1.0, gp['n0'])
        q_end, _ = closelens.trace(q_in, gp['n0'], side.paraxial, length)
        r = wave.check(wave.Stack(length, gp['n0'], side.surfaces), LAM, q_in, q_end, 2 * gp['core_radius'])
        self.assertEqual(r['status'], 'Computed')
        self.assertGreater(r['normalized_mode_overlap'], 0.9999)

    def _layer(self, n_port, n1, n2, w0, material):
        q = q_of(w0, n_port)
        side = closelens._surface_side('surface', q, n_port, LAM, 180e-6, n1, n2, math.inf, 1.15, n_layer=material)
        planes = [x for x in side.surfaces if isinstance(x, wave.Plane)]
        self.assertEqual(len(planes), 1)
        length = 400e-6
        q_end, n_end = closelens.trace(q, n_port, side.paraxial, length)
        r = wave.check(wave.Stack(length, n_port, side.surfaces), LAM, q, q_end, 2 * side.radius)
        return side, r, n_end

    def test_polymer_layer_on_an_entry_face(self):
        side, r, n_end = self._layer(1.0, 1.0, SILICA, 4.6e-6, 1.52)
        surface = next(x for x in side.surfaces if isinstance(x, wave.Surface))
        self.assertEqual((surface.n_before, surface.n_after), (1.0, 1.52))
        self.assertAlmostEqual(n_end, SILICA)
        self.assertGreater(r['normalized_mode_overlap'], 0.99)

    def test_polymer_layer_on_an_exit_face(self):
        side, r, n_end = self._layer(SILICA, SILICA, 1.0, 4.0e-6, 1.52)
        self.assertIsInstance(side.surfaces[0], wave.Plane)      # block → layer at the face, then the curved surface
        self.assertEqual(n_end, 1.0)
        self.assertGreater(r['normalized_mode_overlap'], 0.99)

    def test_one_sided_lens_needs_a_high_index_at_ssc_divergence(self):
        """A one-sided plate lens (flat face to the Port) for a 3 µm SSC: fused silica cannot keep a positive edge,
        silicon (n 3.5) collimates it (the high index keeps the ray bending small)."""
        q = q_of(1.5e-6, 1.0)
        with self.assertRaises(DomainError):
            closelens._singlet_side(q, 1.0, LAM, 15e-6, fabrication.material('glass_mla', LAM), math.inf, 1.15,
                                    1e-3, 1e-3, two_sided=False)
        si = closelens._singlet_side(q, 1.0, LAM, 15e-6, fabrication.material('silicon', LAM), math.inf, 1.15,
                                     1e-3, 1e-3, two_sided=False)
        length = si.extent[1] + 100e-6
        q_end, _ = closelens.trace(q, 1.0, si.paraxial, length)
        r = wave.check(wave.Stack(length, 1.0, si.surfaces), LAM, q, q_end, 2 * si.radius)
        self.assertGreater(r['normalized_mode_overlap'], 0.98)

    def test_profile_geometry_limits(self):
        q = q_of(1.5e-6, 1.0)
        options, reasons = closelens.side_options(q, 1.0, LAM, [], 0.2e-3, 40e-6, 1.15, 1e-3, None, ('singlet',),
                                                  profile='glass_molding')
        self.assertFalse(options)
        self.assertTrue(any('100 µm' in r or 'edge' in r or 'space' in r for r in reasons))
        options, reasons = closelens.side_options(q, 1.0, LAM, [], 0.2e-3, 40e-6, 1.15, 1e-3, None, ('singlet',),
                                                  profile='fiber_grin', fiber_port=False)
        self.assertEqual(options, [])
        self.assertIn('fibre Ports only', reasons[0])


if __name__ == '__main__':
    unittest.main()
