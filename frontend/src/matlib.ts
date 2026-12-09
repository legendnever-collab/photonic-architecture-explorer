/** P13: material library. Library models come from the server (materials.catalog, one source of truth); user
 * materials (measured or in-house values) stay in this browser only and are never sent to the repository. */
export interface Material {
  id: string; label: string; category: string; model: 'constant' | 'cauchy' | 'sellmeier' | 'li_silicon';
  coefficients: number[]; range_um: [number, number]; source: string; user?: boolean;
}

let library: Material[] = [];
const USER_KEY = 'pae.userMaterials.v1';

export function setLibrary(list: Material[]) { library = list; }

export function userMaterials(): Material[] {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as Material[]) : [];
  } catch { return []; }
}

export function saveUserMaterial(label: string, index: number, source: string): Material {
  const m: Material = { id: `user:${label}`, label, category: 'user', model: 'constant', coefficients: [index],
    range_um: [0.2, 20], source: source || '사용자 입력', user: true };
  const list = userMaterials().filter((x) => x.id !== m.id);
  list.push(m);
  try { localStorage.setItem(USER_KEY, JSON.stringify(list)); } catch { /* storage off: kept for this page only */ }
  return m;
}

export function deleteUserMaterial(id: string) {
  try { localStorage.setItem(USER_KEY, JSON.stringify(userMaterials().filter((m) => m.id !== id))); } catch { /* ignore */ }
}

export function allMaterials(): Material[] { return [...library, ...userMaterials()]; }

export function material(id: string | null | undefined): Material | null {
  if (!id) return null;
  return allMaterials().find((m) => m.id === id) ?? null;
}

/** Same models as materials._evaluate (λ in µm). */
export function evaluate(m: Material, wavelengthNm: number): { n: number; extrapolated: boolean } {
  const um = wavelengthNm / 1000, l2 = um * um, c = m.coefficients;
  let n: number;
  if (m.model === 'constant') n = c[0];
  else if (m.model === 'cauchy') n = c.reduce((s, a, i) => s + a / um ** (2 * i), 0);
  else if (m.model === 'sellmeier') {
    let s = 1;
    for (let i = 0; i + 1 < c.length; i += 2) s += (c[i] * l2) / (l2 - c[i + 1]);
    n = Math.sqrt(s);
  } else {
    const [eps, a, b, l1] = c;
    n = Math.sqrt(eps + a / l2 + (b * l1 * l1) / (l2 - l1 * l1));
  }
  return { n, extrapolated: um < m.range_um[0] || um > m.range_um[1] };
}

export function indexOf(id: string | null | undefined, wavelengthNm: number): number | null {
  const m = material(id);
  return m ? +evaluate(m, wavelengthNm).n.toFixed(6) : null;
}

export function materialNote(m: Material, wavelengthNm: number) {
  const { n, extrapolated } = evaluate(m, wavelengthNm);
  return `${m.label}: n ${n.toFixed(5)} @ ${wavelengthNm} nm${extrapolated ? ` (자료 범위 ${m.range_um[0]}–${m.range_um[1]} µm 밖, 외삽)` : ''} · ${m.source}`;
}

const CATEGORY: Record<string, string> = { glass: '유리', polymer: '폴리머', semiconductor: '반도체', gas: '기체', user: '내 재질' };

/** <select> options grouped by category. */
export function materialOptions(select: HTMLSelectElement, current: string | null | undefined, emptyLabel = '직접 입력 (재질 없음)') {
  select.append(Object.assign(document.createElement('option'), { value: '', textContent: emptyLabel }));
  const groups = new Map<string, Material[]>();
  for (const m of allMaterials()) groups.set(m.category, [...(groups.get(m.category) ?? []), m]);
  for (const [cat, list] of groups) {
    const g = document.createElement('optgroup');
    g.label = CATEGORY[cat] ?? cat;
    for (const m of list) g.append(Object.assign(document.createElement('option'), { value: m.id, textContent: m.label }));
    select.append(g);
  }
  select.value = current && material(current) ? current : '';
}
