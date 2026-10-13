import { SelectedFile } from './fileRules';
// In-memory, single-client transfer only. Never persist client originals in browser storage.
let handoff: { clientId: string; item: SelectedFile } | null = null;
export function handoffDocument(clientId: string, item: SelectedFile) { handoff = { clientId, item: { ...item, registration: undefined, status: 'selected', error: undefined } }; }
export function takeDocumentHandoff(clientId: string) { const result = handoff?.clientId === clientId ? handoff.item : null; handoff = null; return result; }
export function clearDocumentHandoff() { handoff = null; }
export function isDocumentHandoffTarget(hash: string) { return !!handoff && hash === `#client/${handoff.clientId}/evidence`; }
