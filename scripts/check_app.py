"""Browser acceptance check for the P1 Workspace (pae-app).

    python scripts/check_app.py --output-dir results/runtime-p1-browser [--chrome PATH]

Starts the packaged server, drives Chromium with Playwright and checks:
  * the page loads without errors and the 3D canvas draws something
  * S1 designs a candidate; every drawn mirror/port coordinate and Fold mirror
    distance equals the engine scene within 1 nm (Gate of Roadmap P1)
  * editing an input marks the result stale and hides it from the drawings
  * failing scenarios show their reason, next step and rejection table
  * P3 glass scenarios: block card, hatched surface band, crossing record, TIR column,
    Fold surface marker at the air-gap distance, reflectors below the surface, 3D slab,
    turning the block off, and the shallow-guide region guidance
  * P4 coma correction: S1 corrected non-paraxial η ≥ 0.95, coefficient table and guidance
  * P3 non-paraxial check: η column and guidance on S1, beyond-guard study card on S3
  * P4 Lens Family on S3: Computed candidates in the table, Lens card, detail, lens drawn in 2D and the unfolded view
  * P4 Lens Family on S5: silicon source lens and silica target lens, both drawn in the unfolded view
  * P4 Family comparison card (S3 selects the lens Family) and the lens pose table
  * P4b alignment card on S1 (passive vs active 90th percentile)
  * P4b Glass what-if on S2b-1550-glass (deeper waveguide gives candidates)
  * P3 q-tensor: S4 (non-coplanar) gives verified candidates, the q-tensor note and guidance,
    beam ellipses in the scene and 2D mirror positions equal to the scene vertices (1 nm)
  * Design Document export round-trips
  * without WebGL the 2D drawings still work
Screenshots and a JSON summary go to the output directory.
"""

import argparse
import json
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from playwright.sync_api import sync_playwright  # noqa: E402

from photonic_architecture_explorer.app import make_server  # noqa: E402

NM = 1e-6  # mm
SWIFTSHADER = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']


def check(condition, message, failures):
    if not condition:
        failures.append(message)
    return condition


def coordinate_gate(page):
    """Compare every drawn marker with the engine scene fetched for the same document."""
    return page.evaluate("""async () => {
      const doc = window.__paeStore.state.doc;
      const res = await (await fetch('api/design', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(doc)})).json();
      const cand = res.candidates.find(c => c.id === window.__paeStore.state.selected) || res.candidates[0];
      const axes = {xy: [0, 1], xz: [0, 2], yz: [1, 2]};
      let worst = 0, count = 0;
      for (const fig of document.querySelectorAll('figure[data-view]')) {
        const view = fig.dataset.view;
        if (view === 'fold') {
          let travelled = 0;
          cand.scene.path.segments.forEach((s, j) => {
            travelled += s.length_mm;
            const line = fig.querySelector(`[data-kind="fold-mirror"][data-id="M${j + 1}"]`);
            if (line) { worst = Math.max(worst, Math.abs(Number(line.dataset.distanceMm) - travelled)); count++; }
          });
          continue;
        }
        const [a, b] = axes[view];
        for (const m of cand.scene.mirrors) {
          const mark = fig.querySelector(`[data-kind="mirror"][data-id="${m.id}"]`);
          worst = Math.max(worst, Math.abs(Number(mark.dataset.uMm) - m.vertex_mm[a]), Math.abs(Number(mark.dataset.vMm) - m.vertex_mm[b]));
          count++;
        }
        for (const name of ['source', 'target']) {
          const mark = fig.querySelector(`[data-kind="port"][data-id="${name}"]`);
          const p = doc.ports[name].position_mm;
          worst = Math.max(worst, Math.abs(Number(mark.dataset.uMm) - p[a]), Math.abs(Number(mark.dataset.vMm) - p[b]));
          count++;
        }
      }
      return {worst, count};
    }""")


def canvas_ink(page):
    return page.evaluate("""() => {
      const gl = document.querySelector('.viewer canvas');
      if (!gl) return -1;
      const c = document.createElement('canvas'); c.width = gl.width; c.height = gl.height;
      const ctx = c.getContext('2d'); ctx.drawImage(gl, 0, 0);
      const d = ctx.getImageData(0, 0, c.width, c.height).data;
      let ink = 0; for (let i = 0; i < d.length; i += 16) if (d[i] < 200 || d[i + 1] < 200 || d[i + 2] < 200) ink++;
      return ink;
    }""")


def design(page, timeout_s=480):
    """Run Design and wait for the result (S3 runs the P4 Lens Family, ~20–60 s; slow Windows runners take several times
    longer). An error card or a timeout raises with the app state, so a CI log says what happened."""
    page.click('#design')
    state = "() => { const s = window.__paeStore.state; return JSON.stringify({busy: s.busy, error: s.error, job: s.job}); }"
    try:
        outcome = page.wait_for_function(
            "() => document.querySelector('[data-result-status]') ? 'result'"
            " : (!window.__paeStore.state.busy && window.__paeStore.state.error ? 'error' : false)", timeout=timeout_s * 1000).json_value()
    except Exception as exc:
        raise RuntimeError(f'design did not finish in {timeout_s} s: {page.evaluate(state)}') from exc
    if outcome == 'error':
        raise RuntimeError(f'design failed: {page.evaluate(state)}')
    page.wait_for_timeout(500)
    return page.get_attribute('[data-result-status]', 'data-result-status')


def load_scenario(page, scenario):
    page.select_option('#scenario', scenario)
    page.wait_for_function(f"window.__paeStore.state.doc.scenario === '{scenario}' && window.__paeStore.state.preview", timeout=20000)
    page.wait_for_timeout(300)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'results/runtime-p1-browser')
    parser.add_argument('--chrome', default=None, help='Chromium/Chrome executable (default: Playwright Chromium)')
    parser.add_argument('--channel', default=None, help='Playwright browser channel, e.g. msedge or chrome')
    parser.add_argument('--url', default=None, help='Check an already running Workspace (e.g. the Windows package)')
    args = parser.parse_args()
    from photonic_architecture_explorer import parallel
    parallel.enable()
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    server = None
    if args.url:
        url = args.url if args.url.endswith('/') else args.url + '/'
    else:
        server = make_server(0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{server.server_address[1]}/'
    failures, summary = [], {}
    with sync_playwright() as pw:
        launch = {'args': SWIFTSHADER, **({'executable_path': args.chrome} if args.chrome else {}),
                  **({'channel': args.channel} if args.channel else {})}
        browser = pw.chromium.launch(**launch)
        page = browser.new_page(viewport={'width': 1600, 'height': 1000}, accept_downloads=True)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_selector("body[data-ready='1']", timeout=30000)
        page.wait_for_function('window.__paeStore.state.preview', timeout=20000)
        page.wait_for_timeout(800)
        summary['canvas_ink_initial'] = canvas_ink(page)
        check(summary['canvas_ink_initial'] > 50, '3D canvas did not draw', failures)

        status = design(page)
        summary['S1_status'] = status
        check(status == 'Computed', f'S1 status {status}', failures)
        check(page.locator('[data-candidate]').count() >= 1, 'S1 candidate table empty', failures)
        np_cells = page.evaluate("""() => [...document.querySelectorAll('[data-nonparaxial]')].map(td => Number(td.dataset.nonparaxial))""")
        summary['S1_nonparaxial'] = np_cells
        check(np_cells and all(0 < v <= 1 for v in np_cells) and page.locator('[data-guidance="nonparaxial"]').count() == 1,
              f'S1 non-paraxial column/guidance: {np_cells}', failures)
        corrected = page.evaluate("""() => [...document.querySelectorAll('[data-corrected]')].filter(td => td.dataset.corrected !== '')
          .map(td => Number(td.dataset.corrected))""")  # P4c rows without a corrected surface (Lens + one reflector) are blank
        summary['S1_corrected'] = corrected
        check(corrected and all(v >= 0.95 for v in corrected) and page.locator('[data-freeform="Computed"]').count() == 1
              and page.locator('[data-guidance="freeform"]').count() == 1, f'S1 corrected surfaces (P4 gate): {corrected}', failures)
        passive = page.eval_on_selector_all('[data-alignment-passive]', 'els => els.map(e => Number(e.getAttribute("data-alignment-passive")))')
        best = page.eval_on_selector_all('[data-alignment-best]', 'els => els.map(e => Number(e.getAttribute("data-alignment-best")))')
        summary['S1_alignment_p90_db'] = {'passive': passive, 'active': best}
        check(len(passive) == 1 and len(best) == 1 and best[0] < passive[0], f'S1 alignment card: {passive} {best}', failures)
        page.locator('[data-card="alignment"]').screenshot(path=str(out / 'p4b_S1_alignment.png'))
        page.screenshot(path=str(out / 'p1_S1_auto.png'))
        for view in ('all', 'xz', 'fold'):
            page.click(f'.tab[data-view="{view}"]')
            page.wait_for_timeout(200)
            gate = coordinate_gate(page)
            summary[f'coordinate_gate_{view}'] = gate
            check(gate['count'] > 0 and gate['worst'] <= NM, f'coordinate gate {view}: {gate}', failures)
            page.screenshot(path=str(out / f'p1_S1_{view}.png'))
        page.click('.tab[data-view="auto"]')

        with page.expect_download() as info:
            page.click('text=입력 JSON')
        exported = json.loads(Path(info.value.path()).read_text(encoding='utf-8'))
        current = page.evaluate('window.__paeStore.state.doc')
        check(exported == current, 'exported Design Document differs from the editor state', failures)

        page.fill('[data-key="target.position_mm.2"]', '2.5')
        page.dispatch_event('[data-key="target.position_mm.2"]', 'change')
        page.wait_for_selector('.card.stale', timeout=10000)
        check(page.locator('[data-kind="mirror"]').count() == 0, 'stale result still drawn', failures)
        summary['stale_hidden'] = True
        page.screenshot(path=str(out / 'p1_stale.png'))

        load_scenario(page, 'S2b-1550')
        status = design(page)
        text = page.inner_text('[data-result-status]')
        summary['S2b-1550_status'] = status
        check(status == 'Computed' and 'Near-match' in text and page.locator('[data-guidance="exact_outside_guard"]').count() == 1,
              f'S2b near-match view: {status} {text[:120]}', failures)
        check(page.locator('.family.near_match').count() >= 3, 'S2b near-match candidates not labelled', failures)
        page.screenshot(path=str(out / 'p2_S2b-1550.png'))
        page.click('.tab[data-view="map"]')
        page.wait_for_timeout(300)
        gate = page.evaluate("""() => {
          const res = window.__paeStore.state.result;
          let worst = 0, count = 0;
          for (const c of res.candidates) {
            const mark = document.querySelector(`[data-kind="map-candidate"][data-id="${c.id}"]`);
            worst = Math.max(worst, Math.abs(Number(mark.dataset.aMm) - c.parameters_mm.a), Math.abs(Number(mark.dataset.cMm) - c.parameters_mm.c));
            count++;
          }
          return {worst, count, cells: document.querySelectorAll('[data-kind="map-cells"] rect').length};
        }""")
        summary['map_gate'] = gate
        check(gate['count'] >= 3 and gate['worst'] <= NM and gate['cells'] == 64 * 64, f'map view: {gate}', failures)
        page.screenshot(path=str(out / 'p2_S2b_map.png'))
        page.click('.tab[data-view="auto"]')

        load_scenario(page, 'S2a-1550')
        page.click('[data-action="add-keepout"]')
        page.wait_for_function("(window.__paeStore.state.doc.constraints?.keepouts_mm || []).length === 1", timeout=10000)
        status = design(page)
        summary['S2a-1550_keepout_status'] = status
        check(page.locator('[data-kind="keepout"]').count() >= 1, 'keep-out box not drawn in 2D', failures)
        hits = page.evaluate("""() => {
          const doc = window.__paeStore.state.doc, k = doc.constraints.keepouts_mm[0];
          const hit = (p, q) => { let lo = 0, hi = 1;
            for (let i = 0; i < 3; i++) { const d = q[i] - p[i];
              if (Math.abs(d) < 1e-15) { if (p[i] < k.min[i] || p[i] > k.max[i]) return false; continue; }
              let t0 = (k.min[i] - p[i]) / d, t1 = (k.max[i] - p[i]) / d; if (t0 > t1) [t0, t1] = [t1, t0];
              lo = Math.max(lo, t0); hi = Math.min(hi, t1); if (lo > hi) return false; }
            return true; };
          return window.__paeStore.state.result.candidates.map(c => c.scene.path.points_mm)
            .some(pts => pts.slice(1).some((q, i) => hit(pts[i], q)));
        }""")
        check(status in ('Computed', 'Fail') and not hits, f'keep-out violated or bad status: {status} {hits}', failures)
        page.screenshot(path=str(out / 'p2_S2a_keepout.png'))

        load_scenario(page, 'S2a-1550-glass')
        check(page.is_checked('[data-key="glass.enabled"]'), 'glass card not enabled for glass scenario', failures)
        check(page.locator('[data-kind="glass-surface"]').count() >= 1, 'glass surface not drawn in 2D', failures)
        status = design(page)
        summary['S2a-1550-glass_status'] = status
        check(status == 'Computed' and page.locator('[data-crossing="source"]').count() == 1, f'glass design view: {status}', failures)
        check(page.locator('[data-tir]').count() >= 2, 'TIR/coating column missing', failures)
        glass = page.evaluate("""() => {
          const c = window.__paeStore.selectedCandidate, out = {};
          const surface = document.querySelector('[data-kind="fold-surface"]');
          out.fold_surface_mm = surface ? Number(surface.getAttribute('data-distance-mm')) : null;
          out.gap_mm = window.__paeStore.state.result.crossing.ambient_length_mm;
          out.mirror_v = [...document.querySelectorAll('figure[data-view="xz"] [data-kind="mirror"]')].map(m => Number(m.getAttribute('data-v-mm')));
          out.surface_mm = [...document.querySelectorAll('figure[data-view="xz"] [data-kind="glass-surface"]')].map(m => Number(m.getAttribute('data-mm')));
          let slab = false;
          const v = window.__paeViewer; if (v && v.world) v.world.traverse(o => { if (o.userData && o.userData.kind === 'glass') slab = true; });
          out.slab = slab; out.webgl = Boolean(v && v.ok); out.candidate = c && c.id;
          return out; }""")
        summary['glass_view'] = glass
        check(glass['fold_surface_mm'] is not None and abs(glass['fold_surface_mm'] - glass['gap_mm']) < NM,
              f'Fold surface marker not at the air gap: {glass}', failures)
        check(glass['mirror_v'] and all(v < 0 for v in glass['mirror_v']) and glass['surface_mm'] == [0],
              f'reflectors not drawn below the glass surface: {glass}', failures)
        check(glass['slab'] or not glass['webgl'], '3D glass slab missing', failures)
        page.screenshot(path=str(out / 'p3_S2a-1550-glass.png'))
        page.uncheck('[data-key="glass.enabled"]')
        page.wait_for_function("!window.__paeStore.state.doc.medium_block && !window.__paeStore.state.doc.ports.target.medium", timeout=10000)
        check(page.locator('[data-kind="glass-surface"]').count() == 0, 'glass still drawn after turning it off', failures)

        load_scenario(page, 'S2b-1550-glass')
        status = design(page)
        summary['S2b-1550-glass_status'] = status
        check(status == 'Fail' and page.locator('[data-guidance="block_region"]').count() == 1,
              f'shallow IOX guidance missing: {status}', failures)
        page.screenshot(path=str(out / 'p3_S2b-1550-glass.png'))

        load_scenario(page, 'S4')
        status = design(page)
        summary['S4_status'] = status
        check(status == 'Computed' and page.locator('[data-model="qtensor"]').count() == 1
              and page.locator('[data-guidance="qtensor"]').count() == 1, f'S4 q-tensor view: {status}', failures)
        s4 = page.evaluate("""() => window.__paeStore.selectedCandidate.scene.beam.samples
          .every(s => s.ellipse && s.ellipse.major_um >= s.ellipse.minor_um)""")
        check(s4, 'S4 beam samples lack ellipses', failures)
        page.click('.tab[data-view="all"]')
        page.wait_for_timeout(200)
        gate = coordinate_gate(page)
        summary['S4_coordinate_gate_all'] = gate
        check(gate['count'] > 0 and gate['worst'] <= NM, f'S4 coordinate gate: {gate}', failures)
        page.screenshot(path=str(out / 'p3_S4_qtensor.png'))

        load_scenario(page, 'S3')
        status = design(page)
        text = page.inner_text('[data-result-status]')
        summary['S3_status'] = status
        check(status == 'Computed' and 'Lens Family' in text and page.locator('[data-guidance="port_divergence"]').count() >= 1,
              f'S3 lens family view: {status} {text[:80]}', failures)
        page.screenshot(path=str(out / 'p1_S3.png'))
        check(page.locator('[data-guard="source"].fail').count() == 1, 'S3 source guard not shown as Fail', failures)
        check(page.locator('[data-card="nonparaxial-study"] [data-study]').count() >= 1
              and page.locator('[data-guidance="nonparaxial_study"]').count() == 1, 'S3 non-paraxial study missing', failures)
        page.locator('[data-card="nonparaxial-study"]').screenshot(path=str(out / 'p3_S3_study.png'))
        rows = page.locator('[data-card="lens-review"] [data-lens-candidate]')
        check(rows.count() >= 1 and page.locator('[data-guidance="lens_review"]').count() == 1, 'S3 lens review card missing', failures)
        etas = [float(v) for v in page.eval_on_selector_all('[data-lens-eta]', 'els => els.map(e => e.dataset.lensEta)') if v]
        summary['S3_lens_review_eta'] = etas
        accepted = page.eval_on_selector_all('[data-lens-accepted]', 'els => els.map(e => e.dataset.lensAccepted)')
        check(etas and min(e for e, a in zip(etas, accepted) if a == 'true') >= 0.95
              and page.locator('tr[data-candidate]').count() == accepted.count('true'),
              f'S3 lens family η {etas} accepted {accepted}', failures)
        if rows.count():
            rows.first.click()
            page.wait_for_timeout(400)
            check(page.locator('[data-lens-detail]').count() == 1, 'S3 lens detail missing', failures)
            check(page.locator('[data-family-row="lens_two_reflector"][data-selected="true"]').count() == 1
                  and page.locator('[data-lens-pose] [data-decenter-1db]').count() >= 1, 'S3 family card or lens pose missing', failures)
            summary['S3_lens_decenter_1db_um'] = page.eval_on_selector_all('[data-decenter-1db]', 'els => els.map(e => e.getAttribute("data-decenter-1db"))')
            page.click('.tab[data-view="all"]')
            page.wait_for_timeout(300)
            check(page.locator('[data-kind="lens"]').count() >= 2 and page.locator('[data-kind="fold-lens"]').count() == 1,
                  'S3 lens not drawn in 2D / unfolded view', failures)
            page.screenshot(path=str(out / 'p4_S3_lens_family.png'))
            page.locator('[data-card="lens-review"]').screenshot(path=str(out / 'p4_S3_lens_card.png'))
            page.locator('[data-card="families"]').screenshot(path=str(out / 'p4_S3_families.png'))
            page.locator('[data-lens-detail]').screenshot(path=str(out / 'p4_S3_lens_detail.png'))
        load_scenario(page, 'S2b-1550-glass')
        status = design(page)
        page.click('[data-action="whatif"]')
        page.wait_for_selector('[data-whatif-row="target_depth"]', timeout=240000)
        found = page.get_attribute('[data-whatif-row="target_depth"]', 'data-found')
        summary['S2b_glass_whatif_target_depth_mm'] = found
        summary['S2b_glass_whatif_rows'] = [r.inner_text() for r in page.locator('[data-whatif-row]').all()]
        check(status == 'Fail' and found not in (None, '') and float(found) <= 0.4, f'S2b-glass what-if: {status} {found}', failures)
        page.locator('[data-card="whatif"]').screenshot(path=str(out / 'p4b_S2b_glass_whatif.png'))
        load_scenario(page, 'S5')
        status = design(page)
        summary['S5_status'] = status
        materials = page.eval_on_selector_all('[data-lens-material]', 'els => els.map(e => e.dataset.lensMaterial)')
        summary['S5_lens_materials'] = materials
        check(status == 'Computed' and materials == ['Silicon', 'Fused silica']
              and page.locator('[data-kind="fold-lens"]').count() == 2, f'S5 lens family view: {status} {materials}', failures)
        page.screenshot(path=str(out / 'p4_S5_lens_family.png'))

        # P4c: Families with 0 and 3 reflectors, and the Port body inputs
        load_scenario(page, 'T1')
        check(page.locator('[data-key="constraints.port_bodies.source.kind"]').count() == 1, 'Port body input missing', failures)
        status = design(page)
        summary['T1_status'] = status
        check(status == 'Computed' and page.locator('[data-family-row="direct_lens_pair"][data-selected="true"]').count() == 1,
              f'T1 direct lens pair: {status}', failures)
        page.locator('tr[data-candidate]').first.click()
        page.wait_for_timeout(400)
        check(page.locator('[data-lens-detail]').count() == 1, 'T1 lens detail missing', failures)
        page.click('.tab[data-view="all"]')
        page.wait_for_timeout(300)
        check(page.locator('[data-kind="lens"]').count() >= 2 and page.locator('[data-kind="mirror"]').count() == 0,
              'T1 lens pair drawing', failures)
        page.screenshot(path=str(out / 'p4c_T1_direct_lens_pair.png'))
        # P5: the design-output bundle of the selected candidate
        with page.expect_download(timeout=60000) as info:
            page.click('#export-bundle')
        bundle = out / info.value.suggested_filename
        info.value.save_as(str(bundle))
        import zipfile
        names = zipfile.ZipFile(bundle).namelist()
        summary['P5_bundle'] = {'file': bundle.name, 'entries': len(names)}
        for need in ('report.html', 'drawing/dimensions.svg', 'figures/FIG1_perspective.svg', 'model/assembly.gltf'):
            check(any(n.endswith(need) for n in names), f'P5 bundle lacks {need}', failures)
        check(bundle.name.startswith('T1_') and bundle.name.endswith('_P5.zip'), f'P5 bundle name {bundle.name}', failures)
        report = next(n for n in names if n.endswith('report.html'))
        (out / 'p5_T1_report.html').write_bytes(zipfile.ZipFile(bundle).read(report))
        page2 = browser.new_page(viewport={'width': 1100, 'height': 1400})
        page2.goto((out / 'p5_T1_report.html').resolve().as_uri())
        check(page2.locator('svg').count() == 5, 'P5 report figures', failures)
        page2.screenshot(path=str(out / 'p5_T1_report.png'), full_page=False)
        page2.close()
        load_scenario(page, 'T2')
        status = design(page)
        check(status == 'Computed' and page.locator('[data-family-row="direct_free"][data-selected="true"]').count() == 1,
              f'T2 direct free space: {status}', failures)
        page.screenshot(path=str(out / 'p4c_T2_direct_free.png'))
        # P6a: the S3 relay as a 4-channel array at 250 µm
        load_scenario(page, 'S6')
        check(page.locator('[data-key="array.channels"]').count() == 1, 'array inputs missing', failures)
        status = design(page, 600)
        summary['S6_status'] = status
        check(page.locator('[data-card="array"]').count() == 1, 'array card missing', failures)
        check(page.locator('[data-array-channel]').count() == 4, 'array channel rows', failures)
        check(page.locator('[data-array-candidate].selected').count() == 1, 'array recommendation row', failures)
        page.locator('[data-card="array"]').screenshot(path=str(out / 'p6a_S6_array.png'))
        # P4d: elliptical → round, collinear: lens pair + cylindrical telescope
        load_scenario(page, 'T7')
        status = design(page, 900)
        summary['T7_status'] = status
        check(status == 'Computed' and page.locator('[data-family-row="direct_anamorphic"][data-selected="true"]').count() == 1,
              f'T7 lens pair + cylindrical telescope: {status}', failures)
        page.locator('tr[data-candidate]').first.click()
        page.wait_for_timeout(400)
        check(page.locator('[data-lens-detail] tbody tr[data-lens-material]').count() == 4, 'T7 lens detail rows', failures)
        page.click('.tab[data-view="all"]')
        page.wait_for_timeout(300)
        check(page.locator('[data-kind="lens"]').count() >= 4, 'T7 four lens outlines', failures)
        page.screenshot(path=str(out / 'p4d_T7_anamorphic.png'))
        load_scenario(page, 'S7-A')
        status = design(page, 900)
        summary['S7-A_status'] = status
        check(status == 'Computed' and page.locator('[data-family-row="close_lens"][data-selected="true"]').count() == 1,
              f'S7-A close lenses at 127 µm: {status}', failures)
        page.locator('tr[data-candidate]').first.click()
        page.wait_for_timeout(400)
        check(page.locator('[data-close-lens]').count() == 2 and page.locator('[data-wave-check="Computed"]').count() == 1,
              'S7-A close-lens detail rows and field check', failures)
        check(page.locator('[data-card="array"]').count() == 1, 'S7-A array card', failures)
        check(page.locator('[data-card="fabrication"] tr[data-fab-row]').count() == 7, 'S7-A fabrication card rows', failures)
        check(page.locator('[data-card="array"] [data-channel-map="1x8"] td[data-channel]').count() == 8, 'S7-A P8 channel map', failures)
        check(page.locator('[data-card="array"] tr[data-tolerance-term]').count() >= 5, 'S7-A P8 tolerance terms', failures)
        check(page.locator('[data-card="losses"] tr[data-loss-item="total"]').count() == 1, 'S7-A P9 loss card', failures)
        check(page.locator('[data-card="array"] [data-budget-map="1x8"] td[data-channel]').count() == 8, 'S7-A P9 channel budget', failures)
        page.screenshot(path=str(out / 'p7a_S7A_close_lens.png'))
        load_scenario(page, 'T6')
        status = design(page, 900)  # three reflectors + Lens fits: ≈ 2 min locally, slower on CI runners
        summary['T6_status'] = status
        check(status == 'Computed' and page.locator('[data-family-row="lens_three_reflector"][data-selected="true"]').count() == 1,
              f'T6 lens + three reflectors: {status}', failures)
        page.locator('tr[data-candidate]').first.click()
        page.wait_for_timeout(400)
        page.click('.tab[data-view="all"]')
        page.wait_for_timeout(300)
        check(page.locator('[data-kind="mirror"]').count() >= 3, 'T6 three mirrors not drawn', failures)
        page.screenshot(path=str(out / 'p4c_T6_three_reflector.png'))
        page.locator('[data-card="families"]').screenshot(path=str(out / 'p4c_T6_families.png'))
        load_scenario(page, 'S10-B')   # P10: grating Target behind a fold mirror
        status = design(page, 600)
        summary['S10-B_status'] = status
        check(status == 'Computed' and page.locator('[data-card="port-fields"] tr[data-port-field="target"]').count() == 1,
              f'S10-B grating Port card: {status}', failures)
        check(page.locator('[data-card="losses"] tr[data-loss-item="field_content"]').count() == 1, 'S10-B field content item', failures)
        page.screenshot(path=str(out / 'p10_S10B_grating_fold.png'))
        load_scenario(page, 'L2-Facet')   # P11: literature case, one printed lens on the SMF facet, bare laser
        check(page.locator('select[data-key="families.rank"]').input_value() == 'total', 'L2 rank selector not total', failures)
        check(page.locator('input[data-key="lens_design.material_index"]').input_value() == '1.52', 'L2 material index input', failures)
        check(page.locator('input[data-key="lens_design.forms.none"]').is_checked(), 'L2 bare Port form not checked', failures)
        status = design(page, 300)
        summary['L2-Facet_status'] = status
        source_form = page.locator('[data-close-lens="source"] td').nth(1).inner_text() if status == 'Computed' else ''
        check(status == 'Computed' and 'Lens 없음' in source_form, f'L2 bare source Port: {status} {source_form}', failures)
        shape = page.locator('[data-card="lens-shape"]')   # P12: lens shape tolerances on the field check
        check(shape.count() == 1 and shape.locator('tr[data-shape-term]').count() >= 3 and shape.locator('[data-shape-mc]').count() == 1,
              'L2 lens shape card', failures)
        if shape.count():
            shape.screenshot(path=str(out / 'p12_L2_lens_shape.png'))
        check(page.locator('input[data-key="lens_design.shape_tolerances.radius_pct"]').count() == 1, 'L2 shape tolerance inputs', failures)
        check(page.locator('input[data-key="losses.port_internal.target"]').count() == 1, 'Port internal loss input', failures)
        page.screenshot(path=str(out / 'p11_L2_facet_lens.png'))

        load_scenario(page, 'L3-Mirror')   # P12: TIR mirror literature case, physical optics and the mode viewer
        status = design(page, 300)
        summary['L3-Mirror_status'] = status
        card = page.locator('[data-card="mode-trace"]')
        check(status == 'Computed' and card.count() == 1, f'L3 mode card: {status}', failures)
        if card.count():
            kinds = [card.locator('[data-station]').nth(i).get_attribute('data-station') for i in range(card.locator('[data-station]').count())]
            check(kinds[:1] == ['source'] and kinds[-2:] == ['arrival', 'target'] and len(kinds) >= 5, f'L3 mode stations {kinds}', failures)
            check(card.locator('canvas.mode-map').count() == len(kinds), 'L3 mode maps', failures)
            check(card.locator('svg.mode-envelope polyline').count() == 2 and card.locator('svg.mode-cut').count() == 2,
                  'L3 envelope and Target cuts', failures)
            check(card.locator('tr[data-mode-axis]').count() == 2 and card.locator('ol.mode-summary li').count() >= 3,
                  'L3 decomposition and Korean summary', failures)
            check('Physical Optics' in card.inner_text(), 'L3 physical optics method shown', failures)
            card.screenshot(path=str(out / 'p12_L3_mode_card.png'))
            page.click('[data-action="mode-open"]')
            check(page.locator('.mode-modal [data-station]').count() == len(kinds), 'L3 mode window', failures)
            page.screenshot(path=str(out / 'p12_L3_mode_window.png'))
            page.keyboard.press('Escape')
            check(page.locator('.mode-modal').count() == 0, 'L3 mode window closes on Escape', failures)
        detail = page.locator('[data-nonparaxial-detail]')
        check(detail.count() >= 1 and 'Physical Optics' in detail.first.inner_text(), 'L3 physical optics detail line', failures)

        # P13 usability: package bodies, attached Port, materials, units, undo/redo, progress, evaluate, compare
        load_scenario(page, 'U1-Package')
        st = lambda expr: page.evaluate(f'() => {expr}')   # noqa: E731
        check(st('window.__paeStore.state.doc.ports.source.position_mm.join(",")') == '0,0,0.1', 'U1 Source on the FAU bottom face', failures)
        check(page.locator('[data-outline]').count() >= 5, 'U1 scene list (2 Ports, Substrate, 2 bodies)', failures)
        check(page.locator('[data-body]').count() == 2, 'U1 body cards', failures)
        check(page.locator('svg [data-kind="body"]').count() >= 2, 'U1 bodies in the 2D drawings', failures)
        check(page.locator('[data-key="glass.material"]').input_value() == 'fused_silica', 'U1 Substrate material', failures)
        page.select_option('[data-key="glass.material"]', 'n_bk7')
        page.wait_for_timeout(400)
        n_ui = st('window.__paeStore.state.doc.medium_block.index')
        from photonic_architecture_explorer.materials import index_at
        check(abs(n_ui - index_at('n_bk7', 1550.0)[0]) < 1e-6, f'browser material model = server model ({n_ui})', failures)
        page.click('[data-action="undo"]')
        page.wait_for_timeout(400)
        check(st('window.__paeStore.state.doc.medium_block.material') == 'fused_silica', 'undo restores the material', failures)
        page.click('[data-body="fau-1"] summary')
        page.fill('[data-key="body.fau-1.center.2"]', '900um')
        page.press('[data-key="body.fau-1.center.2"]', 'Enter')
        page.wait_for_timeout(600)
        z = st('window.__paeStore.state.doc.ports.source.position_mm[2]')
        check(abs(z - 0.15) < 1e-9, f'attached Source follows the FAU block (z {z})', failures)
        page.click('[data-action="undo"]')
        page.wait_for_timeout(400)
        check(abs(st('window.__paeStore.state.doc.ports.source.position_mm[2]') - 0.1) < 1e-9, 'undo moves the block and the Source back', failures)
        check(page.locator('[data-card="placement"]').count() == 1 and page.locator('[data-card="measure"]').count() == 1, 'U1 placement and measure cards', failures)
        page.click('#design')
        page.wait_for_selector('[data-card="progress"]', timeout=20000)
        # the card first reads "계산 시작 중…" until the first job status arrives; on a fast machine the result may come first
        seen = page.wait_for_function(
            "() => { const c = document.querySelector('[data-card=\"progress\"]');"
            " if (c && c.innerText.includes('계산 중 ·')) return 'stage';"
            " return document.querySelector('[data-result-status]') ? 'done' : false; }", timeout=300000).json_value()
        check(seen in ('stage', 'done'), f'U1 progress card ({seen})', failures)
        page.wait_for_selector('[data-result-status]', timeout=300000)
        page.wait_for_timeout(500)
        check(page.get_attribute('[data-result-status]', 'data-result-status') == 'Computed', 'U1 design', failures)
        check(page.locator('[data-substrate-check="Pass"]').count() == 1, 'U1 selected candidate inside the Substrate', failures)
        row = page.locator('[data-edit-row]').first.get_attribute('data-edit-row')
        page.fill(f'[data-key="edit.{row}.t0"]', '2')
        page.press(f'[data-key="edit.{row}.t0"]', 'Enter')
        page.click('[data-action="evaluate"]')
        page.wait_for_selector('[data-evaluation="Computed"]', timeout=60000)
        check('dB' in page.locator('[data-evaluation]').inner_text(), 'U1 evaluate a moved element', failures)
        page.select_option('[data-key="compare.candidate"]', index=1)
        page.wait_for_timeout(400)
        check(page.locator('[data-compare]').count() == 1 and page.locator('svg [data-kind="compare"]').count() >= 1, 'U1 compare candidates', failures)
        page.screenshot(path=str(out / 'p13_U1_package.png'))
        page.uncheck('[data-key="tool.advanced"]')
        page.wait_for_timeout(300)
        check(not page.locator('[data-card="constraints"]').is_visible(), 'basic mode hides the advanced cards', failures)
        page.check('[data-key="tool.advanced"]')
        check(not errors, f'page errors: {errors}', failures)
        summary['page_errors'] = errors

        no_gl = browser.new_context(viewport={'width': 1400, 'height': 900}).new_page()
        no_gl.add_init_script("""HTMLCanvasElement.prototype.getContext = new Proxy(HTMLCanvasElement.prototype.getContext,
          {apply(t, self, a) { return /webgl/.test(a[0]) ? null : Reflect.apply(t, self, a); }});""")
        no_gl.goto(url)
        no_gl.wait_for_selector("body[data-ready='1']", timeout=30000)
        no_gl.wait_for_function('window.__paeStore.state.preview', timeout=20000)
        check(no_gl.locator('.fallback').count() == 1, 'WebGL fallback message missing', failures)
        status = design(no_gl)
        check(status == 'Computed' and no_gl.locator('[data-kind="mirror"]').count() > 0, 'no-WebGL 2D drawings missing', failures)
        no_gl.screenshot(path=str(out / 'p1_no_webgl.png'))
        browser.close()
    if server:
        server.shutdown()
    summary['browser'] = args.channel or args.chrome or 'playwright-chromium'
    summary['status'] = 'Pass' if not failures else 'Fail'
    summary['failures'] = failures
    (out / 'p1_browser.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == '__main__':
    raise SystemExit(main())
