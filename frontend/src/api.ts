import type { Material } from './matlib';
import type { DesignDocument, Evaluation, JobStatus, Preset, Result, ScenarioEntry, Vec3, WhatIfResult } from './types';

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return (await response.json()) as T;
}

export const api = {
  presets: async () => (await json<{ presets: Preset[] }>(await fetch('api/presets'))).presets,
  scenarios: async () => (await json<{ scenarios: ScenarioEntry[] }>(await fetch('api/scenarios'))).scenarios,
  scenario: async (id: string) => json<DesignDocument>(await fetch(`api/scenarios/${encodeURIComponent(id)}`)),
  preview: async (doc: DesignDocument) => post('api/preview', doc),
  design: async (doc: DesignDocument) => post('api/design', doc),
  /** P5 design outputs (figures, drawing, report, 3-D model) as a ZIP. */
  exportBundle: async (document: DesignDocument, result: Result, candidateId: string | null) => {
    const response = await fetch('api/export', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document, result, candidate_id: candidateId }) });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({ error: response.statusText }));
      throw new Error((detail as { error?: string }).error || `${response.status}`);
    }
    const disposition = response.headers.get('Content-Disposition') || '';
    const name = /filename="([^"]+)"/.exec(disposition)?.[1] || 'design_P5.zip';
    return { name, blob: await response.blob() };
  },
  /** P13 material library, design jobs (progress, cancel) and the edit/evaluate tool. */
  materials: async () => (await json<{ materials: Material[] }>(await fetch('api/materials'))).materials,
  designStart: async (doc: DesignDocument) => postJson<JobStatus>('api/design/start', doc),
  designStatus: async (job: string) => json<JobStatus>(await fetch(`api/design/status?job=${encodeURIComponent(job)}`)),
  designCancel: async (job: string) => postJson<{ cancelled: boolean }>('api/design/cancel', { job }),
  evaluate: async (document: DesignDocument, candidateId: string,
    moves: { body: string; translation_um: Vec3; rotation_mrad: [number, number] }[], compensator: string | null) =>
    postJson<Evaluation>('api/evaluate', { document, candidate_id: candidateId, moves, compensator }),
  whatif: async (doc: DesignDocument) => json<WhatIfResult>(await fetch('api/whatif', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(doc) })),
};

async function post(path: string, doc: DesignDocument): Promise<Result> {
  return json<Result>(await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(doc) }));
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  return json<T>(await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }));
}
