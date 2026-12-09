import './style.css';
import { api } from './api';
import { Drawings, type ViewMode } from './drawings';
import { InputPanel } from './panel';
import { ResultsPanel } from './results';
import { Store } from './state';
import type { DesignDocument, Vec3 } from './types';
import { download, el } from './util';
import { Viewer3D } from './viewer3d';
import { deleteBody, duplicateBody } from './scenecards';
import { setLibrary } from './matlib';
import { addRecent, autosave, clearAutosave, deleteTemplate, lastAutosave, prefs, recent, rememberDuration, saveTemplate, setPrefs, templates } from './persist';

const app = document.getElementById('app')!;
const scenarioSelect = el('select', { id: 'scenario', title: 'User Decision Benchmark 시나리오' }) as HTMLSelectElement;
const designButton = el('button', { id: 'design', class: 'primary', title: 'Ctrl+Enter' }, 'Design');
const openInput = el('input', { type: 'file', accept: 'application/json,.json', hidden: '' }) as HTMLInputElement;
const openButton = el('button', {}, '열기');
const exportDoc = el('button', { title: 'pae.design/1' }, '입력 JSON');
const exportResult = el('button', { title: 'pae.result/1' }, '결과 JSON');
const exportSvg = el('button', { title: '현재 2D 도면' }, '도면 SVG');
const exportBundle = el('button', { id: 'export-bundle', title: '선택한 후보의 특허 도면·치수 도면·보고서·3D 모델(glTF/STL) ZIP' },
  '설계 산출물') as HTMLButtonElement;
const title = el('div', { class: 'doc-title' });
// P13 editing tools
const undoButton = el('button', { 'data-action': 'undo', title: '되돌리기 (Ctrl+Z)' }, '↶ 되돌리기') as HTMLButtonElement;
const redoButton = el('button', { 'data-action': 'redo', title: '다시 하기 (Ctrl+Y)' }, '↷ 다시') as HTMLButtonElement;
const modeSelect = el('select', { 'data-key': 'tool.gizmo', title: '3D 손잡이: 이동(W) / 회전(E, Port만)' }) as HTMLSelectElement;
modeSelect.append(el('option', { value: 'translate' }, '이동 (W)'), el('option', { value: 'rotate' }, '회전 (E)'));
const snapSelect = el('select', { 'data-key': 'tool.snap', title: '끌 때 붙는 격자' }) as HTMLSelectElement;
for (const [v, label] of [['0', 'Snap 끔'], ['0.1', 'Snap 0.1 µm'], ['1', 'Snap 1 µm'], ['5', 'Snap 5 µm'], ['10', 'Snap 10 µm'], ['50', 'Snap 50 µm']]) snapSelect.append(el('option', { value: v }, label));
const angleSelect = el('select', { 'data-key': 'tool.snap_deg', title: '회전할 때 붙는 각' }) as HTMLSelectElement;
for (const [v, label] of [['0', '각 Snap 끔'], ['1', '1°'], ['5', '5°'], ['15', '15°']]) angleSelect.append(el('option', { value: v }, label));
const advancedBox = el('input', { type: 'checkbox', 'data-key': 'tool.advanced' }) as HTMLInputElement;
const advancedLabel = el('label', { class: 'check', title: '끄면 기본 입력만 보입니다(공차·Lens·손실 설정과 상세 분석 숨김)' }, advancedBox, ' 고급');
const templateButton = el('button', { 'data-action': 'save-template', title: '현재 입력을 이 브라우저의 내 템플릿으로 저장' }, '템플릿 저장');
const banner = el('div', { class: 'banner', hidden: '' });

const left = el('aside', { class: 'left' });
const viewerBox = el('div', { class: 'viewer' });
const drawingsBox = el('div', { class: 'drawings' });
const right = el('aside', { class: 'right' });
const tabs = el('div', { class: 'tabs' });
const tools = el('div', { class: 'viewer-tools' });

app.append(
  el('header', {}, el('div', { class: 'brand' }, 'Photonic Architecture Explorer'), scenarioSelect, title,
    el('div', { class: 'spacer' }), designButton, openButton, openInput, templateButton, el('span', { class: 'sep' }), exportDoc, exportResult, exportSvg, exportBundle),
  el('div', { class: 'toolbar' }, undoButton, redoButton, el('span', { class: 'sep' }), modeSelect, snapSelect, angleSelect, el('span', { class: 'sep' }), advancedLabel,
    el('span', { class: 'hint' }, 'Ctrl+Z 되돌리기 · W 이동 · E 회전 · F 화면 맞춤 · ? 단축키')),
  banner,
  el('main', {}, left, el('section', { class: 'center' }, el('div', { class: 'viewer-wrap' }, viewerBox, tools), tabs, drawingsBox), right),
);

const store = new Store({
  doc: null as unknown as DesignDocument, presets: [], scenarios: [], preview: null, result: null, resultFor: null,
  selected: null, activePort: null, busy: false, error: null,
});

(window as unknown as { __paeStore: Store }).__paeStore = store; // read-only hook for the browser acceptance check

let previewTimer = 0;
let previewSeq = 0;
store.subscribe((state, changed) => {
  if (changed.has('doc')) {
    title.textContent = state.doc.title;
    window.clearTimeout(previewTimer);
    previewTimer = window.setTimeout(async () => {
      const seq = ++previewSeq;
      try {
        const preview = await api.preview(state.doc);
        if (seq === previewSeq) store.set({ preview, error: null });
      } catch (e) {
        store.set({ error: String(e) });
      }
    }, 150);
  }
});

const panel = new InputPanel(left, store);
const viewer = new Viewer3D(viewerBox, store);
const drawings = new Drawings(drawingsBox, store);
new ResultsPanel(right, store);

for (const [id, label] of [['auto', '주 평면 + Fold'], ['all', '2×2'], ['xy', 'Top XY'], ['xz', 'Front XZ'], ['yz', 'Side YZ'], ['fold', 'Fold'], ['map', '탐색 지도']] as const) {
  const button = el('button', { class: id === 'auto' ? 'tab active' : 'tab', 'data-view': id }, label);
  button.addEventListener('click', () => {
    tabs.querySelectorAll('.tab').forEach((b) => b.classList.toggle('active', b === button));
    drawings.setView(id as ViewMode);
  });
  tabs.append(button);
}
if (!viewer.ok) document.querySelector('.center')!.classList.add('no-3d');
if (viewer.ok) {
  const fit = el('button', { class: 'small' }, '화면 맞춤');
  fit.addEventListener('click', () => viewer.fit());
  const scaleSelect = el('select', { class: 'small', title: 'Beam과 Mode 반경 표시 배율' }) as HTMLSelectElement;
  scaleSelect.append(el('option', { value: 'auto' }, 'Beam 확대 표시'), el('option', { value: 'true' }, 'Beam 실제 크기'));
  scaleSelect.addEventListener('change', () => viewer.setScaleMode(scaleSelect.value as 'auto' | 'true'));
  // P13 view tools: fixed views, zoom to the selection, section cut
  const views: [string, Vec3][] = [['위', [0, 0, 1]], ['앞', [0, -1, 0]], ['옆', [1, 0, 0]], ['등각', [0.55, -1, 0.55]]];
  const viewButtons = views.map(([label, dir]) => {
    const b = el('button', { class: 'small', 'data-view3d': label }, label);
    b.addEventListener('click', () => viewer.viewFrom(dir));
    return b;
  });
  const zoomSel = el('button', { class: 'small', title: '선택한 물체·Port로 확대' }, '선택 확대');
  zoomSel.addEventListener('click', () => viewer.zoomToSelection());
  const clipAxis = el('select', { class: 'small', 'data-key': 'tool.clip_axis', title: '단면: 이 축 값보다 큰 쪽을 잘라 냅니다' }) as HTMLSelectElement;
  clipAxis.append(el('option', { value: '' }, '단면 끔'), el('option', { value: 'x' }, '단면 X'), el('option', { value: 'y' }, '단면 Y'), el('option', { value: 'z' }, '단면 Z'));
  const clipAt = el('input', { type: 'range', min: '0', max: '1000', value: '500', class: 'clip-range', 'data-key': 'tool.clip_at' }) as HTMLInputElement;
  const applyClip = () => {
    const axis = clipAxis.value as 'x' | 'y' | 'z' | '';
    if (!axis) return store.set({ clip: null });
    const doc = store.state.doc;
    const k = 'xyz'.indexOf(axis);
    const vals = [doc.ports.source.position_mm[k], doc.ports.target.position_mm[k], ...(doc.bodies ?? []).map((b) => b.center_mm[k])];
    const lo = Math.min(...vals) - 1, hi = Math.max(...vals) + 1;
    store.set({ clip: { axis, at: lo + (hi - lo) * Number(clipAt.value) / 1000 } });
  };
  clipAxis.addEventListener('change', applyClip);
  clipAt.addEventListener('input', applyClip);
  tools.append(fit, scaleSelect, ...viewButtons, zoomSel, clipAxis, clipAt,
    el('span', { class: 'hint' }, '드래그 회전 · 휠 확대 · 더블클릭으로 Port·물체 선택 후 손잡이로 이동'));
}

// P13 toolbar behaviour
const syncTools = () => {
  undoButton.disabled = !store.canUndo;
  redoButton.disabled = !store.canRedo;
  modeSelect.value = store.state.gizmo ?? 'translate';
  snapSelect.value = String(store.state.snapUm ?? 0);
  angleSelect.value = String(store.state.snapDeg ?? 0);
  advancedBox.checked = store.state.advanced !== false;
  document.body.classList.toggle('basic', store.state.advanced === false);
};
store.subscribe((state, changed) => {
  syncTools();
  if (changed.has('doc') && state.doc) autosave(state.doc);
});
undoButton.addEventListener('click', () => store.undo());
redoButton.addEventListener('click', () => store.redo());
modeSelect.addEventListener('change', () => store.set({ gizmo: modeSelect.value as 'translate' | 'rotate' }));
snapSelect.addEventListener('change', () => { store.set({ snapUm: Number(snapSelect.value) }); setPrefs({ snapUm: Number(snapSelect.value) }); });
angleSelect.addEventListener('change', () => { store.set({ snapDeg: Number(angleSelect.value) }); setPrefs({ snapDeg: Number(angleSelect.value) }); });
advancedBox.addEventListener('change', () => { store.set({ advanced: advancedBox.checked }); setPrefs({ advanced: advancedBox.checked }); });
templateButton.addEventListener('click', () => {
  const name = window.prompt('템플릿 이름 (이 브라우저에만 저장)', store.state.doc.title);
  if (!name) return;
  saveTemplate(name, store.state.doc);
  fillScenarios();
});

function showBanner(text: string, actions: [string, () => void][]) {
  banner.replaceChildren(el('span', {}, text));
  for (const [label, run] of actions) {
    const b = el('button', { class: 'small' }, label);
    b.addEventListener('click', () => { run(); banner.hidden = true; });
    banner.append(b);
  }
  banner.hidden = false;
}

function fillScenarios() {
  const keep = scenarioSelect.value;
  scenarioSelect.replaceChildren(el('option', { value: '' }, '시나리오 선택…'));
  const group = (label: string) => { const g = document.createElement('optgroup'); g.label = label; scenarioSelect.append(g); return g; };
  const ex = group('예제 시나리오');
  for (const s of store.state.scenarios) {
    const option = el('option', { value: s.id }, s.title) as HTMLOptionElement;
    if (!s.file) option.disabled = true;
    ex.append(option);
  }
  const tpl = templates();
  if (tpl.length) { const g = group('내 템플릿'); for (const t of tpl) g.append(el('option', { value: `tpl:${t.name}` }, t.name)); }
  const rec = recent();
  if (rec.length) { const g = group('최근 연 파일'); rec.forEach((r, i) => g.append(el('option', { value: `recent:${i}` }, r.name))); }
  scenarioSelect.value = keep;
}

// P13 keyboard shortcuts (not while typing in a field)
document.addEventListener('keydown', (e) => {
  const typing = (e.target as HTMLElement | null)?.closest('input, textarea, select');
  const mod = e.ctrlKey || e.metaKey;
  if (mod && !e.shiftKey && e.key.toLowerCase() === 'z' && !typing) { e.preventDefault(); store.undo(); return; }
  if (mod && (e.key.toLowerCase() === 'y' || (e.shiftKey && e.key.toLowerCase() === 'z')) && !typing) { e.preventDefault(); store.redo(); return; }
  if (typing) return;
  const sel = store.state.selection;
  if (mod && e.key.toLowerCase() === 'd' && sel?.kind === 'body') { e.preventDefault(); duplicateBody(store, sel.id); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && sel?.kind === 'body') { e.preventDefault(); deleteBody(store, sel.id); return; }
  if (mod) return;
  if (e.key === 'w' || e.key === 'W') store.set({ gizmo: 'translate' });
  else if (e.key === 'e' || e.key === 'E') store.set({ gizmo: 'rotate' });
  else if (e.key === 'f' || e.key === 'F') viewer.fit();
  else if (e.key === 'Escape') store.set({ selection: null, activePort: null });
  else if (e.key === '?') showBanner('단축키: Ctrl+Z 되돌리기 · Ctrl+Y 다시 · W 이동 · E 회전(Port) · Delete 물체 삭제 · Ctrl+D 물체 복제 · F 화면 맞춤 · Esc 선택 해제 · Ctrl+Enter 설계', [['닫기', () => undefined]]);
});

/** P13: the design runs as a server job; the browser polls its progress and can cancel it. */
async function runDesign() {
  const doc = store.state.doc;
  if (store.state.busy) return;
  store.set({ busy: true, error: null, job: null, evaluation: null });
  const started = performance.now();
  try {
    let job = await api.designStart(doc);
    store.set({ job });
    let misses = 0;   // a lost status response (busy machine, sleeping laptop) is retried; the server keeps the job
    while (job.state === 'running') {
      await new Promise((r) => window.setTimeout(r, misses ? Math.min(5000, 400 * 2 ** misses) : 400));
      try {
        job = await api.designStatus(job.job);
        misses = 0;
      } catch (e) {
        if (++misses > 8) throw e;
        continue;
      }
      store.set({ job });
    }
    if (job.state === 'done' && job.result) {
      const result = job.result;
      rememberDuration(doc.title, (performance.now() - started) / 1000);
      store.set({ result, resultFor: JSON.stringify(doc), selected: result.selected_candidate_id ?? result.candidates[0]?.id ?? null,
        busy: false, job: null, compare: null });
    } else {
      store.set({ busy: false, job: null, error: job.state === 'cancelled' ? '설계를 취소했습니다.' : `설계 오류: ${job.error ?? job.state}` });
    }
  } catch (e) {
    store.set({ busy: false, job: null, error: String(e) });
  }
}

async function loadScenario(id: string) {
  let doc: DesignDocument | null = null;
  if (id.startsWith('tpl:')) doc = templates().find((t) => t.name === id.slice(4))?.doc ?? null;
  else if (id.startsWith('recent:')) doc = recent()[Number(id.slice(7))]?.doc ?? null;
  else doc = await api.scenario(id);
  if (!doc) return;
  store.resetHistory();
  store.set({ doc: JSON.parse(JSON.stringify(doc)), result: null, resultFor: null, selected: null, activePort: null, selection: null,
    evaluation: null, compare: null, measure: null }, { history: false });
  if (id.startsWith('tpl:')) {
    const name = id.slice(4);
    showBanner(`내 템플릿 "${name}"을 열었습니다.`, [['닫기', () => undefined], ['이 템플릿 삭제', () => { deleteTemplate(name); fillScenarios(); }]]);
  }
}

designButton.addEventListener('click', runDesign);
document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) runDesign(); });
scenarioSelect.addEventListener('change', () => loadScenario(scenarioSelect.value));
openButton.addEventListener('click', () => openInput.click());
openInput.addEventListener('change', async () => {
  const file = openInput.files?.[0];
  if (!file) return;
  try {
    const doc = JSON.parse(await file.text()) as DesignDocument;
    store.resetHistory();
    store.set({ doc, result: null, resultFor: null, selected: null, activePort: null, selection: null }, { history: false });
    addRecent(file.name, doc);
    fillScenarios();
    scenarioSelect.value = '';
  } catch (e) {
    store.set({ error: `JSON을 읽을 수 없습니다: ${e}` });
  }
  openInput.value = '';
});
const stem = () => (store.state.doc.scenario || store.state.doc.title || 'design').replace(/[^\w.-]+/g, '_');
exportDoc.addEventListener('click', () => download(`${stem()}.pae-design.json`, JSON.stringify(store.state.doc, null, 2), 'application/json'));
exportResult.addEventListener('click', () => {
  const result = store.currentResult;
  if (result) download(`${stem()}.pae-result.json`, JSON.stringify(result, null, 2), 'application/json');
  else store.set({ error: '현재 입력에 대한 Design 결과가 없습니다' });
});
exportSvg.addEventListener('click', () => drawings.exportSvg());
exportBundle.addEventListener('click', async () => {
  const result = store.currentResult;
  if (!result || !result.candidates?.length) {
    store.set({ error: '내보낼 후보가 없습니다. 먼저 Design을 실행하세요' });
    return;
  }
  const label = exportBundle.textContent;
  exportBundle.disabled = true;
  exportBundle.textContent = '만드는 중…';
  try {
    const candidate = store.selectedCandidate?.id ?? result.selected_candidate_id ?? result.candidates[0].id;
    const { name, blob } = await api.exportBundle(store.state.doc, result, candidate);
    download(name, blob, 'application/zip');
    exportBundle.dataset.last = name;
  } catch (e) {
    store.set({ error: `산출물을 만들 수 없습니다: ${e instanceof Error ? e.message : e}` });
  } finally {
    exportBundle.disabled = false;
    exportBundle.textContent = label;
  }
});

(async () => {
  const [presets, scenarios, materials] = await Promise.all([api.presets(), api.scenarios(), api.materials().catch(() => [])]);
  setLibrary(materials);
  const p = prefs();
  store.state.scenarios = scenarios;
  fillScenarios();
  const doc = await api.scenario('S1');
  scenarioSelect.value = 'S1';
  store.set({ presets, scenarios, doc, advanced: p.advanced !== false, snapUm: p.snapUm ?? 0, snapDeg: p.snapDeg ?? 0, gizmo: 'translate' }, { history: false });
  const saved = lastAutosave();
  if (saved && JSON.stringify(saved.doc) !== JSON.stringify(doc)) {
    showBanner(`마지막 작업 "${saved.name}" (${new Date(saved.savedAt).toLocaleString()})이 남아 있습니다.`, [
      ['복구', () => { store.resetHistory(); scenarioSelect.value = ''; store.set({ doc: saved.doc, result: null, resultFor: null, selected: null }, { history: false }); }],
      ['버리기', () => clearAutosave()],
    ]);
  }
  panel.render();
  document.body.dataset.ready = '1';
})();
