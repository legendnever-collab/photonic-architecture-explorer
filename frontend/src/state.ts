import { resolveAttachments } from './bodies';
import { syncMedia } from './media';
import type { DesignDocument, Evaluation, JobStatus, PortName, Preset, Result, ScenarioEntry, WhatIfResult } from './types';

/** P13: what is selected in the scene (Port, Substrate, body, designed element). */
export interface Selection { kind: 'port' | 'body' | 'substrate' | 'element'; id: string }

export interface AppState {
  doc: DesignDocument;
  presets: Preset[];
  scenarios: ScenarioEntry[];
  preview: Result | null;
  result: Result | null;     // last design for `resultFor`
  resultFor: string | null;  // JSON of the document the result belongs to
  selected: string | null;   // candidate id
  activePort: PortName | null;
  busy: boolean;
  error: string | null;
  whatif?: WhatIfResult | null;   // P4b Glass placement what-if for `whatifFor`
  whatifFor?: string | null;
  whatifBusy?: boolean;
  // P13
  selection?: Selection | null;
  hidden?: string[];          // view-only: hidden Ports / Substrate (bodies keep their own `hidden` flag)
  locked?: string[];          // view-only: Ports / Substrate that cannot be dragged
  gizmo?: 'translate' | 'rotate';
  snapUm?: number;            // translation snap (0 = off)
  snapDeg?: number;           // rotation snap (0 = off)
  compare?: string | null;    // second candidate shown for comparison
  advanced?: boolean;         // show advanced cards
  job?: JobStatus | null;
  evaluation?: Evaluation | null;
  measure?: { a: string; b: string } | null;
  clip?: { axis: 'x' | 'y' | 'z'; at: number } | null;
}

type Listener = (state: AppState, changed: Set<keyof AppState>) => void;

const HISTORY_LIMIT = 100;
const COALESCE_MS = 700;   // edits closer together than this (a drag) become one undo step

export class Store {
  private listeners: Listener[] = [];
  private past: string[] = [];
  private future: string[] = [];
  private lastPush = 0;
  private restoring = false;
  constructor(public state: AppState) {}

  subscribe(listener: Listener) {
    this.listeners.push(listener);
  }

  set(patch: Partial<AppState>, opts: { history?: boolean } = {}) {
    if (patch.doc) {
      const next = syncMedia(resolveAttachments(patch.doc));
      const prev = this.state.doc;
      if (prev && !this.restoring && opts.history !== false && JSON.stringify(prev) !== JSON.stringify(next)) {
        const now = Date.now();
        if (now - this.lastPush > COALESCE_MS || !this.past.length) {
          this.past.push(JSON.stringify(prev));
          if (this.past.length > HISTORY_LIMIT) this.past.shift();
        }
        this.lastPush = now;
        this.future = [];
      }
      patch = { ...patch, doc: next };
    }
    const changed = new Set(Object.keys(patch) as (keyof AppState)[]);
    this.state = { ...this.state, ...patch };
    for (const listener of this.listeners) listener(this.state, changed);
  }

  /** Start a new history (a document opened from a file, a scenario or a template). */
  resetHistory() {
    this.past = [];
    this.future = [];
  }

  get canUndo() { return this.past.length > 0; }
  get canRedo() { return this.future.length > 0; }

  undo() {
    const prev = this.past.pop();
    if (prev === undefined) return;
    this.future.push(JSON.stringify(this.state.doc));
    this.restore(prev);
  }

  redo() {
    const next = this.future.pop();
    if (next === undefined) return;
    this.past.push(JSON.stringify(this.state.doc));
    this.restore(next);
  }

  private restore(json: string) {
    this.restoring = true;
    this.lastPush = 0;
    try {
      this.set({ doc: JSON.parse(json) as DesignDocument });
    } finally {
      this.restoring = false;
    }
  }

  /** True when the shown design result was computed for the current document. */
  get resultIsCurrent(): boolean {
    return this.state.result !== null && this.state.resultFor === JSON.stringify(this.state.doc);
  }

  get currentResult(): Result | null {
    return this.resultIsCurrent ? this.state.result : null;
  }

  /** Candidates drawn in 3D/2D: the Computed ones, plus a selected Lens Family review candidate. */
  get drawnCandidates() {
    const result = this.currentResult;
    if (!result) return [];
    const selected = this.selectedCandidate;
    return selected?.review ? [...result.candidates, selected] : result.candidates;
  }

  get selectedCandidate() {
    const result = this.currentResult;
    if (!result) return null;
    const review = result.lens_review?.candidates ?? [];
    return result.candidates.find((c) => c.id === this.state.selected) ?? review.find((c) => c.id === this.state.selected)
      ?? result.candidates[0] ?? review[0] ?? null;
  }

  isHidden(id: string) {
    if (id.startsWith('body:')) return Boolean(this.state.doc.bodies?.find((b) => b.id === id.slice(5))?.hidden);
    return (this.state.hidden ?? []).includes(id);
  }

  isLocked(id: string) {
    if (id.startsWith('body:')) return Boolean(this.state.doc.bodies?.find((b) => b.id === id.slice(5))?.locked);
    return (this.state.locked ?? []).includes(id);
  }
}

export const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
