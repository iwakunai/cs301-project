import { useEffect, useRef } from 'react';

const guards = new Set<() => { dirty: boolean; busy: boolean }>();
export function confirmWorkspaceLeave(message = 'Leave this client workspace and discard unsaved notes, selected files or recordings?') {
  const states = Array.from(guards, read => read());
  if (states.some(state => state.busy)) { window.alert('An original is uploading or a message is being submitted. Wait for its outcome before leaving.'); return false; }
  return !states.some(state => state.dirty) || window.confirm(message);
}
const clientInHash = (hash: string) => /^#\/?client\/([^/]+)/.exec(hash)?.[1];
/** Moving between sections of one client is not leaving that client's workspace. */
export function hashChangeMessage(from: string, to: string) {
  const client = clientInHash(from);
  return client && client === clientInHash(to) ? 'Switch to another section of this client and discard unsaved notes, selected files or recordings?' : undefined;
}
export function useDraftGuard(dirty: boolean, busy = false) {
  const state = useRef({ dirty, busy }); state.current = { dirty, busy };
  useEffect(() => {
    const read = () => state.current; guards.add(read);
    const warn = (event: BeforeUnloadEvent) => { if (state.current.dirty || state.current.busy) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', warn);
    return () => { guards.delete(read); window.removeEventListener('beforeunload', warn); };
  }, []);
}
