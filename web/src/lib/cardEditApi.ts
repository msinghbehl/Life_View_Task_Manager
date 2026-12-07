/**
 * The Card editor (ticket 153): one read, `GET /programs/{id}/next`, and the
 * four Slot writes `api_routes/training_slots.py` already serves. Split out
 * of `trainingApi.ts` to keep that file from growing.
 *
 * Every prescription figure here is where the next Session opens, never the
 * Slot's stored seed: a prescription write re-seeds the Slot (ticket 129), so
 * the page sends back what it shows (D3).
 */
import { api } from './apiClient';
import type { CardioSlot } from './cardioApi';
import type { PreviewSlot } from './trainingApi';

/** A live Slot as the next Session opens it, plus its exercise's name. */
export interface NextSlot extends PreviewSlot {
  exercise_name: string;
}

export interface NextCard {
  id: number;
  name: string;
  position: number;
  slots: NextSlot[];
  /** Ticket 176: rendered after the strength Slots, in their own order. */
  cardio_slots: CardioSlot[];
}

export interface ProgramNext {
  program_id: number;
  /** A Session is open: it keeps its own list, and edits start with the next one. */
  session_open: boolean;
  cards: NextCard[];
}

/** The four figures a save writes together, all scaled integers (LVTM-0007). */
export interface Prescription {
  target_sets: number;
  rep_lo: number;
  rep_hi: number;
  load: number;
}

/** A changed exercise starts over: no weight and no jump size carry across (150's swap). */
export type SlotEdit = Prescription | (Prescription & { exercise_id: number; increment: null });

export const cardEditApi = {
  programNext: (programId: number) => api.get<ProgramNext>(`/programs/${programId}/next`),
  editSlot: (slotId: number, body: SlotEdit) => api.patch<{ ok: true }>(`/slots/${slotId}`, body),
  addSlot: (cardId: number, body: Prescription & { exercise_id: number }) =>
    api.post<{ id: number }>(`/cards/${cardId}/slots`, body),
  removeSlot: (slotId: number) => api.delete<void>(`/slots/${slotId}`),
  reorderSlots: (cardId: number, slotIds: number[]) =>
    api.put<{ ok: true }>(`/cards/${cardId}/slots/order`, { slot_ids: slotIds }),
};
