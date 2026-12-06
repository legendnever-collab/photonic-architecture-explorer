"""P12: the Debye domain test of the ray check, the physical-optics reference for one reflector near a waist,
the mirror literature comparisons (L3, L4) and the mode trace (stations, decomposition, Korean summary)."""

import json
import math
import pathlib
import sys
import unittest

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import api, nonparaxial, physical_optics  # noqa: E402

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'
_CACHE = {}
LAM = 1.55e-6
W0 = 5e-6
ZR = math.pi * W0 ** 2 / LAM
K = 2 * math.pi / LAM


def designed(name):
    if name not in _CACHE:
        _CACHE[name] = api.design(json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8')))
    return _CACHE[name]


def selected(result):
    return next(c for c in result['candidates'] if c['id'] == result['selected_candidate_id'])


def fold(a, curvature):
    """45° fold in air: Source waist at the origin along +x, mirror at x = a, Target waist a past the mirror along +y.
    `curvature`: 0 (flat) or 1 (the paraxial curvature that images one waist on the other)."""
    q0 = 1j * ZR
    qa = q0 + a
    # the mirror must turn 1/R(a) into −1/R(a): power 2/R; tangential power 2κ/cosθ, sagittal 2κcosθ
    inv_r = (1 / qa).real
    c = math.cos(math.radians(45))
    kappas = (curvature * inv_r * c, curvature * inv_r / c)
    mirror = nonparaxial.mirror_tuple((a, 0.0, 0.0), (-c, c, 0.0), (0.0, 0.0, 1.0), kappas, (3 * W0 * math.hypot(1, a / ZR),) * 2)   # 3w: tail ≪ 1e-6
    source = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), q0, q0)
    target = ((a, a, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), q0, q0)
    return source, mirror, target


class DebyeDomainTest(unittest.TestCase):
    def test_flat_mirror_has_no_domain_limit(self):
        _, mirror, _ = fold(ZR, 0.0)
        self.assertIsNone(nonparaxial.debye_domain(np.diag([1j * ZR] * 2), (0, 0, 0), np.diag([1j * ZR] * 2),
                                                   (ZR, ZR, 0), [mirror]))

    def test_curved_mirror_near_a_waist_is_outside(self):
        _, mirror, _ = fold(ZR, 1.0)
        ratio, side = nonparaxial.debye_domain(np.diag([1j * ZR] * 2), (0, 0, 0), np.diag([1j * ZR] * 2),
                                               (ZR, ZR, 0), [mirror])
        self.assertAlmostEqual(ratio, 1.0, places=6)
        self.assertIn(side, ('Source', 'Target'))
        _, far, _ = fold(20 * ZR, 1.0)
        ratio, _ = nonparaxial.debye_domain(np.diag([1j * ZR] * 2), (0, 0, 0), np.diag([1j * ZR] * 2),
                                            (20 * ZR, 20 * ZR, 0), [far])
        self.assertGreater(ratio, nonparaxial.DEBYE_MIN_RAYLEIGH)

    def test_a_lens_side_is_left_to_the_lens_rules(self):
        # lens first on the Source side: that side is not tested; the reflector is still tested from the Target
        lens = nonparaxial.refracting_surface((2 * ZR, 0, 0), (1, 0, 0), 1e4, 0.0, (), 1.0, 1.5, 50e-6)
        _, mirror, _ = fold(4 * ZR, 1.0)
        ratio, side = nonparaxial.debye_domain(np.diag([1j * ZR] * 2), (0, 0, 0), np.diag([1j * ZR] * 2),
                                               (4 * ZR, 4 * ZR, 0), [lens, mirror])
        self.assertEqual(side, 'Target')
        self.assertAlmostEqual(ratio, 4.0, places=6)
        self.assertIsNone(nonparaxial.debye_domain(np.diag([1j * ZR] * 2), (0, 0, 0), np.diag([1j * ZR] * 2),
                                                   (4 * ZR, 0, 0), [lens]))


class PhysicalOpticsTest(unittest.TestCase):
    def test_flat_mirror_matches_the_analytic_overlap(self):
        for x in (0.5, 1.0):
            source, mirror, target = fold(x * ZR, 0.0)
            r = physical_optics.check_single(source, mirror, target, K)
            analytic = 1 / (1 + (2 * x * ZR / (2 * ZR)) ** 2)    # two equal waists 2a apart
            self.assertEqual(r['status'], 'Computed')
            self.assertAlmostEqual(r['normalized_mode_overlap'], analytic, delta=0.01 * analytic)

    def test_curved_mirror_near_a_waist_couples(self):
        # the ray check is far too low here (0.009 at a = z_R); physical optics gives ≈ 0.996
        source, mirror, target = fold(ZR, 1.0)
        r = physical_optics.check_single(source, mirror, target, K)
        self.assertEqual(r['status'], 'Computed')
        self.assertGreater(r['normalized_mode_overlap'], 0.99)


class MirrorLiteratureTest(unittest.TestCase):
    """L3 (SMF → SMF) and L4 (VCSEL → SMF), Dietrich et al. 2018: one TIR freeform mirror in a printed block."""

    def check(self, name, measured_db):
        result = designed(name)
        self.assertEqual(result['status'], 'Computed')
        c = selected(result)
        self.assertEqual(c['family'], 'single_reflector')
        check = c['nonparaxial_check']
        self.assertEqual(check['status'], 'Computed')
        self.assertIn('physical optics', check['method'])
        self.assertEqual(check['ray_check']['status'], 'Outside domain')
        total = c['loss_budget']['total_db']['average']
        self.assertLess(total, measured_db)     # no roughness, shape error or misalignment in the model
        self.assertGreater(total, 0.2)
        items = {it['item'] for it in c['loss_budget']['items']}
        self.assertTrue({'mode', 'fresnel_block', 'mirrors'} <= items, items)
        return c

    def test_l3_smf_to_smf(self):
        c = self.check('L3-Mirror', 0.6)
        self.assertGreater(c['nonparaxial_check']['normalized_mode_overlap'], 0.99)

    def test_l4_vcsel_to_smf(self):
        c = self.check('L4-VCSEL', 1.1)
        self.assertGreater(c['nonparaxial_check']['normalized_mode_overlap'], 0.9)


class ModeTraceTest(unittest.TestCase):
    def test_stations_decomposition_and_summary(self):
        c = selected(designed('L3-Mirror'))
        mt = c['mode_trace']
        labels = [s['label'] for s in mt['stations']]
        self.assertTrue(labels[0].startswith('Source'))
        self.assertTrue(any('직전' in x for x in labels[1:-1]) and any('직후' in x for x in labels[1:-1]), labels)
        self.assertTrue(labels[-1].startswith('Target 직전'))
        d = mt['decomposition']
        for axis in d['axes']:
            self.assertAlmostEqual(axis['eta'], axis['size_factor'] * axis['curvature_factor'], places=9)
            self.assertLessEqual(axis['eta'], 1 + 1e-12)
        self.assertAlmostEqual(d['separable_estimate'], d['axes'][0]['eta'] * d['axes'][1]['eta'], places=9)
        self.assertAlmostEqual(d['final_eta'], c['nonparaxial_check']['normalized_mode_overlap'], places=12)
        # the reflected beam is traced forward and k is taken in the medium where it arrives: the separable estimate
        # equals the engine's paraxial η (round modes, fold axes = Port axes)
        for name in ('L3-Mirror', 'L4-VCSEL'):
            dd = selected(designed(name))['mode_trace']['decomposition']
            self.assertAlmostEqual(dd['separable_estimate'], dd['paraxial_eta'], delta=1e-3)
        before, after = mt['stations'][1], mt['stations'][2]
        self.assertAlmostEqual(before['mfd_ts_um'][0], after['mfd_ts_um'][0], delta=1e-6)   # no jump at a reflection
        self.assertGreaterEqual(len(mt['summary_ko']), 3)
        self.assertTrue(all(isinstance(t, str) and t for t in mt['summary_ko']))
        self.assertTrue(any('물리광학' in t or 'Physical Optics' in t for t in mt['summary_ko']), mt['summary_ko'])

    def test_single_reflector_outputs_build(self):
        # P5 outputs (report, drawings, models) for a single-reflector candidate; the curvatures are plain floats
        from photonic_architecture_explorer.outputs import export
        doc = json.loads((SCENARIOS / 'L3-Mirror.json').read_text(encoding='utf-8'))
        result = designed('L3-Mirror')
        mirror = selected(result)['scene']['mirrors'][0]
        self.assertTrue(all(type(k) is float for k in mirror['curvature_ts_per_m']))
        _, files = export.files(doc, result, version='1.1.0', date='2026-12-07')
        report = next(v for k, v in files.items() if k.endswith('report.html'))
        text = report.decode('utf-8') if isinstance(report, bytes) else report
        self.assertIn('Mode Profile 변화 (P12)', text)

    def test_total_score_needs_a_budget(self):
        self.assertIsNone(api._total_score({'metrics': {}}))
        self.assertEqual(api._total_score({'metrics': {'total_coupling': 0.9}}), 0.9)


if __name__ == '__main__':
    unittest.main()


class EdgeCouplerLossTest(unittest.TestCase):
    """P12: a Port-internal loss (Edge coupler / taper transition) entered from literature or measurement."""

    def test_entered_loss_adds_to_the_total_per_axis(self):
        doc = json.loads((SCENARIOS / 'L2-Facet.json').read_text(encoding='utf-8'))
        base = selected(api.design(doc))['loss_budget']
        doc['losses']['port_internal'] = {'source': {'db_s': 0.5, 'db_t': 1.5, 'source': 'test'}}
        budget = selected(api.design(doc))['loss_budget']
        self.assertAlmostEqual(budget['total_db']['s_axis'] - base['total_db']['s_axis'], 0.5, places=9)
        self.assertAlmostEqual(budget['total_db']['t_axis'] - base['total_db']['t_axis'], 1.5, places=9)
        self.assertAlmostEqual(budget['pdl_db'] - base['pdl_db'], 1.0, places=6)
        item = next(i for i in budget['items'] if i['item'] == 'port_internal')
        self.assertIn('test', item['detail'])

    def test_document_checks(self):
        from photonic_architecture_explorer.design_document import validate_losses
        self.assertEqual(validate_losses({'port_internal': {'target': {'db': 1.0, 'source': 'Xu 2023'}}}), [])
        for bad in ({'port_internal': {'target': {'db': 1.0, 'db_s': 1.0}}}, {'port_internal': {'target': {'db_s': 1.0}}},
                    {'port_internal': {'target': {'db': -1}}}, {'port_internal': {'middle': {'db': 1}}}):
            self.assertTrue(validate_losses(bad), bad)


def _pair(name):
    """(lay, a, b, trim) and the shape study of the selected close-lens candidate."""
    grab = {}
    original = api.shape_review

    def spy(document, candidates, selected_id):
        original(document, candidates, selected_id)
        chosen = next(c for c in candidates if c['id'] == selected_id)
        grab.update(pair=chosen['_pair'], study=chosen.get('lens_shape'))
    api.shape_review = spy
    try:
        api.design(json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8')))
    finally:
        api.shape_review = original
    return grab['pair'], grab['study']


class LensShapeTest(unittest.TestCase):
    """P12: lens shape tolerances on the near-field check."""

    @classmethod
    def setUpClass(cls):
        cls.pair, cls.study = _pair('L2-Facet')

    def base(self):
        from photonic_architecture_explorer import closelens
        lay, a, b, trim = self.pair
        q_s = closelens._port_q(lay.q_source, lay.n_source, a.n_port)
        q_t = closelens._port_q(lay.q_target, lay.n_target, b.n_port)
        return (lay, a, b, tuple(trim), q_s, q_t, closelens._widest(lay, a, b, trim))

    def test_perturbations_change_the_sag_as_defined(self):
        from photonic_architecture_explorer import lens_shape
        _, _, b, _ = self.pair
        i = next(k for k, e in enumerate(b.surfaces) if lens_shape._curved(e))
        e = b.surfaces[i]
        r = np.linspace(0, e.radius, 7)
        formed, _ = lens_shape.perturb(b, [('form', i, 0.3e-6)])
        self.assertAlmostEqual(float(formed.surfaces[i].sag(e.radius)[0] - e.sag(e.radius)[0]), 0.3e-6, delta=1e-12)
        shrunk, _ = lens_shape.perturb(b, [('shrinkage', None, 0.02)])
        f = 0.98
        s = shrunk.surfaces[i]
        np.testing.assert_allclose(s.sag(r * f)[0], f * e.sag(r)[0], atol=1e-12)    # z'(r) = f·z(r/f)
        self.assertAlmostEqual(s.radius, e.radius * f, delta=1e-15)

    def test_one_db_tolerances_are_one_db_on_the_field_check(self):
        from photonic_architecture_explorer import lens_shape
        base = self.base()
        lay, a, b = base[:3]
        terms = lens_shape.terms_of(a, 'source', lens_shape.DEFAULTS) + lens_shape.terms_of(b, 'target', lens_shape.DEFAULTS)
        eta0 = lens_shape._eta_job(*base)
        scale = {'radius': 100, 'gradient': 100, 'shrinkage': 100, 'conic': 1, 'form': 1e6, 'vertex': 1e6}
        checked = 0
        for i, row in enumerate(self.study['terms']):
            if row['one_db_tolerance'] is None or not row['one_db_converged']:
                continue
            x = row['one_db_tolerance'] / scale[row['term']]
            worst = max(-10 * math.log10(lens_shape._eta_job(*lens_shape._job(base, terms, [s * x if j == i else 0.0
                                                                                            for j in range(len(terms))])) / eta0)
                        for s in (-1, 1))
            self.assertAlmostEqual(worst, 1.0, delta=0.06, msg=row)
            checked += 1
        self.assertGreaterEqual(checked, 2)

    def test_study_record(self):
        s = self.study
        self.assertEqual(s['status'], 'Computed')
        self.assertTrue({'radius', 'conic', 'form', 'vertex'} <= {t['term'] for t in s['terms']})
        mc = s['monte_carlo']
        self.assertEqual(mc['failed'], 0)
        self.assertLessEqual(mc['median_db'], mc['p90_db'])
        self.assertLessEqual(mc['p90_db'], mc['p99_db'])
        self.assertLessEqual(mc['p99_db'], mc['max_db'])
        self.assertEqual(s['tolerances']['form_pv_um']['provenance'], 'literature')

    def test_no_tolerance_no_study(self):
        from photonic_architecture_explorer import lens_shape
        lay, a, b, trim = self.pair
        zero = {k: 0.0 for k in ('radius_pct', 'conic', 'vertex_um', 'form_pv_um', 'shrinkage_pct')}
        self.assertEqual(lens_shape.study(lay, a, b, trim, zero)['status'], 'Uncomputed')

    def test_field_follows_paraxial_where_the_beam_is_paraxial(self):
        # SMF-side surface lens of S8-A (MFD ≈ 10 µm, low NA): loss curvature vs radius error, field check against the
        # paraxial ABCD overlap (both around their own optimum: the pair was trimmed on the field check)
        from photonic_architecture_explorer import closelens, lens_shape
        (lay, a, b, trim), _ = _pair('S8-A')
        q_s = closelens._port_q(lay.q_source, lay.n_source, a.n_port)
        q_t = closelens._port_q(lay.q_target, lay.n_target, b.n_port)
        widest = closelens._widest(lay, a, b, trim)
        i = next(k for k, e in enumerate(a.surfaces) if lens_shape._curved(e))
        field, parax = {}, {}
        eta0, p0 = lens_shape._eta_job(lay, a, b, trim, q_s, q_t, widest), closelens.paraxial_eta(lay, a, b, trim)
        for d in (-0.1, -0.05, 0.05, 0.1):
            a2, _ = lens_shape.perturb(a, [('radius', i, d)])
            field[d] = -10 * math.log10(lens_shape._eta_job(lay, a2, b, trim, q_s, q_t, widest) / eta0)
            parax[d] = -10 * math.log10(closelens.paraxial_eta(lay, a2, b, trim) / p0)

        def curvature(v):   # L(d) + L(−d) = 2A d² + const
            return (v[0.1] + v[-0.1] - v[0.05] - v[-0.05]) / (2 * (0.1 ** 2 - 0.05 ** 2))
        self.assertAlmostEqual(curvature(field) / curvature(parax), 1.0, delta=0.2)
