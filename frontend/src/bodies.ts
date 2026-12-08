import type { Body, DesignDocument, Face, MediumBlock, PortName, PortSpec, Vec3 } from './types';

/** P13 scene geometry shared by the 3D view, the 2D drawings and the panels. */
export const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a: Vec3, k: number): Vec3 => [a[0] * k, a[1] * k, a[2] * k];
export const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = (a: Vec3) => Math.hypot(a[0], a[1], a[2]);
export const unitv = (a: Vec3): Vec3 => { const n = len(a); return n > 0 ? mul(a, 1 / n) : [0, 0, 1]; };
const clean = (v: Vec3): Vec3 => v.map((c) => (Math.abs(c) < 1e-12 ? 0 : +c.toPrecision(12))) as Vec3;

/** In-plane axes of a block top face (same rule as design_document.block_axes). */
export function blockAxes(normal: Vec3): [Vec3, Vec3] {
  const n = unitv(normal);
  const a = n.map(Math.abs);
  if (a[2] > 1 - 1e-12) return [[1, 0, 0], [0, 1, 0]];
  if (a[0] > 1 - 1e-12) return [[0, 1, 0], [0, 0, 1]];
  if (a[1] > 1 - 1e-12) return [[1, 0, 0], [0, 0, 1]];
  const ref: Vec3 = a[2] < 0.9 ? [0, 0, 1] : [1, 0, 0];
  const u = unitv(cross(n, ref));
  return [u, cross(n, u)];
}

export function lateralInside(block: MediumBlock, p: Vec3, marginMm = 0): boolean {
  if (!block.size_mm) return true;
  const [u, v] = blockAxes(block.surface_normal);
  const d = sub(p, block.surface_point_mm);
  return Math.abs(dot(d, u)) <= block.size_mm[0] / 2 + marginMm && Math.abs(dot(d, v)) <= block.size_mm[1] / 2 + marginMm;
}

export interface Box { min: Vec3; max: Vec3 }

/** Axis-aligned bounds of a body (cylinder: its bounding box). Same rule as design_document.body_box. */
export function bodyBox(body: Body): Box {
  let size = [...body.size_mm] as Vec3;
  if (body.kind === 'cylinder') {
    const d = size[0], length = size[2];
    const axis = 'xyz'.indexOf(body.axis ?? 'z');
    size = [d, d, d];
    size[axis] = length;
  }
  return { min: body.center_mm.map((c, i) => c - size[i] / 2) as Vec3, max: body.center_mm.map((c, i) => c + size[i] / 2) as Vec3 };
}

export function insideBox(box: Box, p: Vec3, marginMm = 0) {
  return p.every((c, i) => c >= box.min[i] - marginMm && c <= box.max[i] + marginMm);
}

/** A face frame: centre, outward normal and in-face axes (u, v). */
export interface FaceFrame { center: Vec3; normal: Vec3; u: Vec3; v: Vec3; size: [number, number] }
export const FACES: Face[] = ['+x', '-x', '+y', '-y', '+z', '-z'];
export const FACE_LABEL: Record<Face, string> = { '+x': '+X 면', '-x': '−X 면', '+y': '+Y 면', '-y': '−Y 면', '+z': '+Z 면(위)', '-z': '−Z 면(아래)' };
export const SUBSTRATE_FACE_LABEL: Record<Face, string> = { '+z': '상면', '-z': '바닥면', '+x': '옆면 +u', '-x': '옆면 −u', '+y': '옆면 +v', '-y': '옆면 −v' };

function axisOf(face: Face) { return 'xyz'.indexOf(face[1]); }
function signOf(face: Face) { return face[0] === '+' ? 1 : -1; }

/** Face of a body (world axes) or of the Substrate (its own frame: u, v in-plane, z along the outward normal). */
export function faceFrame(doc: DesignDocument, bodyId: string, face: Face): FaceFrame | null {
  if (bodyId === 'substrate') {
    const block = doc.medium_block;
    if (!block) return null;
    const n = unitv(block.surface_normal);
    const [u, v] = blockAxes(n);
    const frame: Vec3[] = [u, v, n];
    const k = axisOf(face), s = signOf(face);
    const t = block.thickness_mm ?? null;
    const size = block.size_mm ?? null;
    if (k === 2 && s < 0 && t == null) return null;     // bottom face needs a thickness
    if (k < 2 && (!size || t == null)) return null;     // side faces need size and thickness
    const top = block.surface_point_mm;
    const midDepth = t == null ? 0 : t / 2;
    let center: Vec3;
    if (k === 2) center = s > 0 ? top : sub(top, mul(n, t!));
    else center = add(sub(top, mul(n, midDepth)), mul(frame[k], s * size![k] / 2));
    const normal = mul(frame[k], s);
    const fu = k === 2 ? u : k === 0 ? v : u;
    const fv = cross(normal, fu);
    const extent: [number, number] = k === 2 ? (size ? [size[0], size[1]] : [Infinity, Infinity])
      : k === 0 ? [size![1], t!] : [size![0], t!];
    return { center, normal, u: fu, v: fv, size: extent };
  }
  const body = (doc.bodies ?? []).find((b) => b.id === bodyId);
  if (!body) return null;
  const box = bodyBox(body);
  const k = axisOf(face), s = signOf(face);
  const normal: Vec3 = [0, 0, 0];
  normal[k] = s;
  const center = body.center_mm.map((c, i) => (i === k ? (s > 0 ? box.max[i] : box.min[i]) : c)) as Vec3;
  const u: Vec3 = k === 2 ? [1, 0, 0] : k === 0 ? [0, 1, 0] : [1, 0, 0];
  const v = cross(normal, u);
  const dims = box.max.map((m, i) => m - box.min[i]);
  const iu = u.findIndex((c) => c !== 0), iv = v.findIndex((c) => Math.abs(c) > 0.5);
  return { center, normal, u, v, size: [dims[iu], dims[iv]] };
}

/** Ports attached to faces follow their body (called on every document change). */
export function resolveAttachments(doc: DesignDocument): DesignDocument {
  let ports: Record<PortName, PortSpec> | null = null;
  for (const name of ['source', 'target'] as PortName[]) {
    const port = doc.ports[name];
    const a = port.attach;
    if (!a) continue;
    const f = faceFrame(doc, a.body, a.face);
    if (!f) continue;
    const position = clean(add(add(add(f.center, mul(f.u, a.u_mm)), mul(f.v, a.v_mm)), mul(f.normal, a.standoff_um * 1e-3)));
    const direction = clean(a.direction === 'out' ? f.normal : mul(f.normal, -1));
    let sagittal = port.sagittal_axis;
    if (Math.abs(dot(sagittal, direction)) > 1e-9) sagittal = clean(f.u);
    const same = (x: Vec3, y: Vec3) => x.every((c, i) => Math.abs(c - y[i]) < 1e-12);
    if (same(position, port.position_mm) && same(direction, port.direction) && same(sagittal, port.sagittal_axis)) continue;
    ports = ports ?? { ...doc.ports };
    ports[name] = { ...port, position_mm: position, direction, sagittal_axis: sagittal,
      evidence: { ...port.evidence, placement: { provenance: 'assumed', source: `Attached to ${a.body} ${a.face}` } } };
  }
  return ports ? { ...doc, ports } : doc;
}

/** Offsets (mm) of the array channels from the Source and Target positions (same rule as array.grid). */
export function channelOffsets(doc: DesignDocument): { source: Vec3; target: Vec3 }[] {
  const a = doc.array;
  if (!a || !(a.channels > 0)) return [];
  const d = unitv(doc.ports.source.direction);
  const cols = Math.round(a.channels), rows = Math.round(a.rows ?? 1);
  const ps = a.pitch_um * 1e-3, pt = (a.target_pitch_um ?? a.pitch_um) * 1e-3;
  const rs = (a.row_pitch_um ?? a.pitch_um) * 1e-3, rt = (a.target_row_pitch_um ?? a.row_pitch_um ?? a.pitch_um) * 1e-3;
  const as = unitv(a.source_axis ?? doc.ports.source.sagittal_axis), at = a.target_axis ? unitv(a.target_axis) : as;
  let bs = a.row_axis ? unitv(a.row_axis) : cross(d, as);
  bs = unitv(sub(bs, mul(d, dot(bs, d))));
  const bt = a.target_row_axis ? unitv(a.target_row_axis) : bs;
  const cc = (cols - 1) / 2, rc = (rows - 1) / 2;
  const out: { source: Vec3; target: Vec3 }[] = [];
  for (let i = 0; i < rows; i++) for (let j = 0; j < cols; j++) {
    out.push({ source: add(mul(as, (j - cc) * ps), mul(bs, (i - rc) * rs)), target: add(mul(at, (j - cc) * pt), mul(bt, (i - rc) * rt)) });
  }
  return out;
}

/** Distance along a ray to an axis-aligned box (slab test), or null. */
export function rayBox(o: Vec3, d: Vec3, box: Box): number | null {
  let t0 = -Infinity, t1 = Infinity;
  for (let i = 0; i < 3; i++) {
    if (Math.abs(d[i]) < 1e-15) {
      if (o[i] < box.min[i] || o[i] > box.max[i]) return null;
      continue;
    }
    const a = (box.min[i] - o[i]) / d[i], b = (box.max[i] - o[i]) / d[i];
    t0 = Math.max(t0, Math.min(a, b));
    t1 = Math.min(t1, Math.max(a, b));
  }
  return t1 >= Math.max(t0, 0) ? Math.max(t0, 0) : null;
}

export interface Issue { level: 'error' | 'warn'; text: string; ids: string[] }

/** P13 placement check (live, in the browser): Ports in bodies, overlapping bodies, Port axes blocked by bodies,
 * Ports outside the Substrate. The design itself re-checks keep-outs on the real optical path. */
export function placementIssues(doc: DesignDocument): Issue[] {
  const out: Issue[] = [];
  const bodies = (doc.bodies ?? []).filter((b) => (b.role ?? 'keepout') === 'keepout');
  const boxes = bodies.map((b) => ({ b, box: bodyBox(b) }));
  const name = (b: Body) => b.label || b.id;
  const ports: [PortName, string][] = [['source', 'Source'], ['target', 'Target']];
  const holder: Partial<Record<PortName, string>> = {};
  for (const [p, label] of ports) {
    const pos = doc.ports[p].position_mm;
    for (const { b, box } of boxes) {
      if (insideBox(box, pos, 1e-3)) {
        holder[p] = b.id;
        if (insideBox(box, pos, -1e-3)) out.push({ level: 'warn', text: `${label} Port가 ${name(b)} 안쪽에 있습니다(이 물체는 ${label}의 몸체로 보고 Keep-out에서 뺍니다)`, ids: [b.id, p] });
        const d = doc.ports[p].direction;
        const outward = p === 'source' ? d : mul(d, -1);   // direction in which light leaves/arrives at the Port
        const probe = add(pos, mul(outward, 2e-3));
        if (insideBox(box, probe, -1e-6)) out.push({ level: 'error', text: `${label} Port의 빛 방향이 자기 물체(${name(b)}) 안쪽을 향합니다`, ids: [b.id, p] });
      }
    }
  }
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i].box, c = boxes[j].box;
    const overlap = [0, 1, 2].every((k) => Math.min(a.max[k], c.max[k]) - Math.max(a.min[k], c.min[k]) > 1e-6);
    if (overlap) out.push({ level: 'warn', text: `${name(boxes[i].b)}와 ${name(boxes[j].b)}가 겹칩니다`, ids: [boxes[i].b.id, boxes[j].b.id] });
  }
  const s = doc.ports.source, t = doc.ports.target;
  const span = len(sub(t.position_mm, s.position_mm));
  for (const [p, label] of ports) {
    const port = doc.ports[p];
    const dir = p === 'source' ? port.direction : mul(port.direction, -1);
    for (const { b, box } of boxes) {
      if (holder[p] === b.id) continue;
      const hit = rayBox(port.position_mm, unitv(dir), box);
      if (hit !== null && hit < span) out.push({ level: 'warn', text: `${label} Port 축이 ${fmt3(hit)} mm 앞에서 ${name(b)}에 막힙니다(반사면이 그 앞에 와야 합니다)`, ids: [b.id, p] });
    }
  }
  const block = doc.medium_block;
  if (block?.size_mm) for (const [p, label] of ports) {
    if (doc.ports[p].medium === 'block' && !lateralInside(block, doc.ports[p].position_mm)) out.push({ level: 'error', text: `${label} Port가 Substrate 가로·세로 범위 밖입니다`, ids: ['substrate', p] });
  }
  return out;
}

const fmt3 = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(1) : v.toPrecision(3));

/** P13 placement summary: what the optics in between has to do. */
export function placementSummary(doc: DesignDocument) {
  const s = doc.ports.source, t = doc.ports.target;
  const delta = sub(t.position_mm, s.position_mm);
  const deviation = Math.acos(Math.max(-1, Math.min(1, dot(unitv(s.direction), unitv(t.direction))))) * 180 / Math.PI;
  const along = dot(delta, unitv(s.direction));
  const lateral = len(sub(delta, mul(unitv(s.direction), along)));
  let crossing: Vec3 | null = null;
  const block = doc.medium_block;
  if (block) {
    const n = block.surface_normal;
    const denom = dot(unitv(s.direction), n);
    if (Math.abs(denom) > 1e-12) {
      const tt = dot(sub(block.surface_point_mm, s.position_mm), n) / denom;
      if (tt > 0) crossing = add(s.position_mm, mul(unitv(s.direction), tt));
    }
  }
  return { delta, distance: len(delta), deviation, along, lateral, crossing };
}

/** Named points for the measuring tool. */
export function namedPoints(doc: DesignDocument, elements: { id: string; at: Vec3 }[]): { id: string; label: string; at: Vec3; dir?: Vec3 }[] {
  const out: { id: string; label: string; at: Vec3; dir?: Vec3 }[] = [
    { id: 'source', label: 'Source Port', at: doc.ports.source.position_mm, dir: doc.ports.source.direction },
    { id: 'target', label: 'Target Port', at: doc.ports.target.position_mm, dir: doc.ports.target.direction },
    { id: 'origin', label: '원점', at: [0, 0, 0] },
  ];
  if (doc.medium_block) out.push({ id: 'substrate', label: 'Substrate 상면 기준점', at: doc.medium_block.surface_point_mm, dir: doc.medium_block.surface_normal });
  for (const b of doc.bodies ?? []) {
    const box = bodyBox(b);
    out.push({ id: `body:${b.id}`, label: `${b.label || b.id} 중심`, at: b.center_mm });
    out.push({ id: `bodytop:${b.id}`, label: `${b.label || b.id} 윗면 중심`, at: [b.center_mm[0], b.center_mm[1], box.max[2]] });
  }
  for (const e of elements) out.push({ id: `el:${e.id}`, label: `${e.id} 꼭짓점`, at: e.at });
  return out;
}

export const BODY_PRESETS: { key: string; label: string; body: Omit<Body, 'id' | 'center_mm'> }[] = [
  { key: 'pic', label: 'PIC chip', body: { label: 'PIC chip', kind: 'box', size_mm: [3, 3, 0.725], material: 'silicon', role: 'keepout' } },
  { key: 'fau', label: 'FAU block', body: { label: 'FAU block', kind: 'box', size_mm: [4, 2, 1.5], material: 'fused_silica', role: 'keepout' } },
  { key: 'fibre', label: 'Fiber (Ø125 µm)', body: { label: 'Fiber', kind: 'cylinder', axis: 'x', size_mm: [0.125, 0.125, 2], material: 'fused_silica', role: 'keepout' } },
  { key: 'lid', label: 'Lid', body: { label: 'Lid', kind: 'box', size_mm: [4, 4, 0.3], material: 'n_bk7', role: 'keepout' } },
  { key: 'box', label: '빈 상자', body: { label: '상자', kind: 'box', size_mm: [1, 1, 1], role: 'keepout' } },
  { key: 'cyl', label: '원기둥', body: { label: '원기둥', kind: 'cylinder', axis: 'z', size_mm: [0.5, 0.5, 1], role: 'keepout' } },
];

export function newBodyId(doc: DesignDocument, base: string) {
  const ids = new Set((doc.bodies ?? []).map((b) => b.id));
  const stem = base.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'body';
  let i = 1;
  while (ids.has(`${stem}-${i}`)) i++;
  return `${stem}-${i}`;
}
