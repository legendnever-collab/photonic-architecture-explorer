"""P13 usability: material library, package bodies and keep-outs, a finite Substrate, design progress and cancel,
and the edit/evaluate tool on a designed candidate."""

import copy
import json
import pathlib
import sys
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer import api, materials, progress  # noqa: E402
from photonic_architecture_explorer.design_document import (body_box, body_keepouts, lateral_inside,  # noqa: E402
                                                            search_constraints, validate_document)

SCENARIOS = ROOT / 'src' / 'photonic_architecture_explorer' / 'scenarios'
_CACHE = {}


def load(name):
    return json.loads((SCENARIOS / f'{name}.json').read_text(encoding='utf-8'))


def designed(name):
    if name not in _CACHE:
        _CACHE[name] = api.design(load(name))
    return _CACHE[name]


def selected(result):
    return next(c for c in result['candidates'] if c['id'] == result['selected_candidate_id'])


class MaterialLibraryTest(unittest.TestCase):
    def test_reference_values(self):
        # public anchors: Malitson silica 1.44402 @1550, SCHOTT N-BK7 nd 1.5168, BOROFLOAT 33 nd 1.47140 (table),
        # Li silicon 3.4764 @1550, Gissibl IP-Dip within its 450–850 nm data
        cases = [('fused_silica', 1550, 1.444024, 2e-6), ('n_bk7', 587.6, 1.5168, 1e-4), ('borofloat33', 587.6, 1.4714, 3e-4),
                 ('silicon', 1550, 3.4764, 1e-4), ('ip_dip', 650, 1.5273 + 6.5456e-3 / 0.65 ** 2 + 2.5345e-4 / 0.65 ** 4, 1e-9)]
        for mid, wl, n, tol in cases:
            value, extrapolated = materials.index_at(mid, wl)
            self.assertAlmostEqual(value, n, delta=tol, msg=mid)
            self.assertFalse(extrapolated, mid)

    def test_extrapolation_is_flagged(self):
        self.assertTrue(materials.index_at('ip_dip', 1550)[1])
        self.assertTrue(materials.index_at('borofloat33', 1310)[1])
        self.assertFalse(materials.index_at('fused_silica', 1310)[1])

    def test_catalog_carries_sources(self):
        cat = materials.catalog()
        self.assertGreaterEqual(len(cat), 9)
        for m in cat:
            self.assertTrue(m['source'] and m['range_um'][0] < m['range_um'][1], m['id'])


class BodiesTest(unittest.TestCase):
    def test_document_checks(self):
        doc = load('U1-Package')
        self.assertEqual(validate_document(doc), [])
        bad = copy.deepcopy(doc)
        bad['bodies'].append({**bad['bodies'][0]})                    # duplicate id
        bad['bodies'].append({'id': 'x', 'kind': 'sphere', 'center_mm': [0, 0, 0], 'size_mm': [1, 1, 1]})
        bad['bodies'].append({'id': 'y', 'kind': 'cylinder', 'center_mm': [0, 0, 0], 'size_mm': [1, 1, 1]})
        paths = {i['path'] for i in validate_document(bad)}
        self.assertTrue({'bodies[2].id', 'bodies[3].kind', 'bodies[4].axis'} <= paths, paths)

    def test_cylinder_box_and_keepouts(self):
        box = body_box({'kind': 'cylinder', 'axis': 'x', 'center_mm': [1, 0, 0], 'size_mm': [0.125, 0.125, 2]})
        self.assertEqual(box, {'min': [0.0, -0.0625, -0.0625], 'max': [2.0, 0.0625, 0.0625]})
        doc = load('U1-Package')
        labels = [k['label'] for k in body_keepouts(doc)]
        self.assertEqual(labels, ['Lid'])                    # the FAU block holds the Source: its own body
        c = search_constraints(doc)
        self.assertIn('Lid', c.keepout_labels)

    def test_finite_substrate(self):
        doc = load('U1-Package')
        block = doc['medium_block']
        self.assertTrue(lateral_inside(block, [2.9, 1.4, -0.5]))
        self.assertFalse(lateral_inside(block, [3.1, 0, -0.5]))
        moved = copy.deepcopy(doc)
        moved['ports']['target']['position_mm'] = [3.5, 0.0, -0.5]
        self.assertIn('ports.target.position_mm', {i['path'] for i in validate_document(moved)})
        bad = copy.deepcopy(doc)
        bad['medium_block']['size_mm'] = [4.0, -1.0]
        self.assertIn('medium_block.size_mm', {i['path'] for i in validate_document(bad)})

    def test_package_scenario_designs_inside_the_substrate(self):
        result = designed('U1-Package')
        self.assertEqual(result['status'], 'Computed')
        c = selected(result)
        self.assertEqual(c['substrate_check']['status'], 'Pass')
        for cand in result['candidates']:
            self.assertIn('substrate_check', cand)

    def test_small_substrate_moves_the_selection(self):
        doc = load('U1-Package')
        doc['medium_block']['size_mm'] = [2.2, 3.0]          # x from −0.1 to 2.1 mm: some reflectors leave it
        result = api.design(doc)
        checks = [c['substrate_check']['status'] for c in result['candidates'] if 'substrate_check' in c]
        self.assertIn('Fail', checks)
        first_fail = checks.index('Fail')
        self.assertTrue(all(x == 'Fail' for x in checks[first_fail:]))   # failing candidates listed last
        chosen = selected(result)
        if 'Pass' in checks:
            self.assertEqual(chosen['substrate_check']['status'], 'Pass')


class ProgressTest(unittest.TestCase):
    def test_stages_and_cancel(self):
        job = progress.Job()
        progress.bind(job)
        try:
            api.design(load('S1'))
            self.assertEqual(job.stage, '배열 검토')
            self.assertEqual(job.stage_index, len(progress.STAGES))
            job2 = progress.Job()
            job2.cancelled = True
            progress.bind(job2)
            with self.assertRaises(progress.Cancelled):
                api.design(load('S1'))
        finally:
            progress.bind(None)

    def test_server_job(self):
        import time
        import urllib.request
        from photonic_architecture_explorer.app import make_server
        server = make_server(0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_address[1]}'

        def post(path, body):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
            return json.loads(urllib.request.urlopen(req).read())
        try:
            job = post('/api/design/start', load('S1'))
            for _ in range(600):
                status = json.loads(urllib.request.urlopen(f"{base}/api/design/status?job={job['job']}").read())
                if status['state'] != 'running':
                    break
                time.sleep(0.2)
            self.assertEqual(status['state'], 'done')
            self.assertEqual(status['result']['status'], 'Computed')
            materials_list = json.loads(urllib.request.urlopen(f'{base}/api/materials').read())['materials']
            self.assertIn('n_bk7', [m['id'] for m in materials_list])
        finally:
            server.shutdown()


class EvaluateTest(unittest.TestCase):
    def test_moves_compensation_and_errors(self):
        doc = load('S1')
        result = designed('S1')
        cid = result['selected_candidate_id']
        base = {'document': doc, 'candidate_id': cid}
        zero = api.evaluate({**base, 'moves': []})
        self.assertEqual(zero['status'], 'Computed')
        self.assertAlmostEqual(zero['chief_loss_db'], 0.0, places=12)
        moved = api.evaluate({**base, 'moves': [{'body': 'M1', 'translation_um': [2, 0, 0]}]})
        self.assertGreater(moved['chief_loss_db'], 0)
        # small move: the exact chief-ray trace and the linear model of the tolerance study agree
        self.assertAlmostEqual(moved['chief_loss_db'], moved['linear_loss_db'], delta=0.05 * moved['linear_loss_db'])
        comp = api.evaluate({**base, 'moves': [{'body': 'M1', 'translation_um': [2, 0, 0]}], 'compensator': 'M2'})
        self.assertLess(comp['compensation']['chief_loss_db'], 0.01 * moved['chief_loss_db'])
        self.assertEqual(api.evaluate({**base, 'moves': [{'body': 'M9'}]})['status'], 'Invalid')
        other = copy.deepcopy(doc)
        other['title'] = 'not designed'
        self.assertEqual(api.evaluate({'document': other, 'candidate_id': cid, 'moves': []})['status'], 'Uncomputed')

    def test_close_lens_axial_move(self):
        doc = load('L2-Facet')
        result = designed('L2-Facet')
        cid = result['selected_candidate_id']
        out = api.evaluate({'document': doc, 'candidate_id': cid, 'moves': [{'body': 'L2', 'translation_um': [0, 0, 1.0]}]})
        self.assertEqual(out['status'], 'Computed')
        lens_shape = selected(result)['lens_shape']
        vertex = next(t for t in lens_shape['terms'] if t['term'] == 'vertex')
        # moving the whole bonded lens by 1 µm costs about what the body-length (vertex) term costs at 1 µm
        self.assertGreater(out['field_check']['loss_db'], 0)
        self.assertLess(out['field_check']['loss_db'], 3 * vertex['loss_db_at_tolerance'] + 0.05)
        bad = api.evaluate({'document': doc, 'candidate_id': cid, 'moves': [{'body': 'L2', 'translation_um': [1, 0, 0]}]})
        self.assertEqual(bad['status'], 'Invalid')


if __name__ == '__main__':
    unittest.main()
