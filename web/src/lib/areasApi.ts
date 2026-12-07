/**
 * Areas: the list, and the seed names to show if it ever fails.
 */
import { api } from './apiClient';
import type { AreaRow } from './types';
import type { AreaSummary } from './areaSummaryTypes';

export const areasApi = {
  list: () => api.get<AreaRow[]>('/areas'),
  summary: () => api.get<{ items: AreaSummary[] }>('/areas/summary'),
};

/** The seed Areas CONTEXT.md documents as shipping by default. Used only
 * if GET /areas ever 404s (e.g. an older API build), so the UI has *a*
 * name to show instead of a bare id — never asserted as authoritative,
 * and never written back anywhere. */
export const FALLBACK_SEED_AREAS: AreaRow[] = [
  { id: 1, name: 'Fitness', pinned: false },
  { id: 2, name: 'Financial', pinned: false },
  { id: 3, name: 'Work', pinned: false },
  { id: 4, name: 'Career', pinned: false },
  { id: 5, name: 'Personal', pinned: false },
  { id: 6, name: 'Leisure', pinned: false },
];
