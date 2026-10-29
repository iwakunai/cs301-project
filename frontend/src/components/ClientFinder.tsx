import { useEffect, useRef, useState } from 'react';
import { Search, ArrowUpRight } from 'lucide-react';
import { useApi } from '../api';
import type { ClientProfile } from '../types';

export function ClientFinder({ onNavigate }: { onNavigate: (route: string) => void }) {
  const api = useApi();
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [clients, setClients] = useState<ClientProfile[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focus = (event: KeyboardEvent) => { if ((event.ctrlKey || event.metaKey) && event.key === 'k') { event.preventDefault(); input.current?.focus(); } };
    window.addEventListener('keydown', focus);
    return () => window.removeEventListener('keydown', focus);
  }, []);
  useEffect(() => {
    let current = true;
    if (query.trim().length < 2) { setClients([]); setPending(false); setError(''); return; }
    setPending(true); setError('');
    const timer = window.setTimeout(() => {
      api.listClients({ search: query.trim(), page: 1, pageSize: 5 }).then(result => { if (current) setClients(result.items); }).catch(() => { if (current) { setClients([]); setError('Client search is unavailable. Try the client directory.'); } }).finally(() => { if (current) setPending(false); });
    }, 250);
    return () => { current = false; window.clearTimeout(timer); };
  }, [api, query]);
  return <div className="client-finder" onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }} onKeyDown={event => { if (event.key === 'Escape') { input.current?.focus(); setOpen(false); } }}>
    <form className="workspace-search" onSubmit={event => { event.preventDefault(); setOpen(true); }}>
      <label className="sr-only" htmlFor="workspace-client-search">Find a client</label><input ref={input} id="workspace-client-search" placeholder="Find a client" value={query} onFocus={() => setOpen(true)} onChange={event => { setQuery(event.target.value); setOpen(true); }} autoComplete="off" /><button type="submit" aria-label="Search clients" aria-expanded={open} aria-controls={open ? 'client-finder-results' : undefined}><Search size={16} /></button><kbd aria-hidden="true">Ctrl K</kbd>
    </form>
    {open && <div id="client-finder-results" className="client-finder-results"><p className="eyebrow">AUTHORIZED CLIENTS</p><div role="status">{query.trim().length < 2 ? <p>Enter at least two characters to search.</p> : pending ? <p>Searching your available clients…</p> : error ? <p>{error}</p> : !clients.length ? <p>No matching clients.</p> : <ul>{clients.map(client => <li key={client.id}><button onClick={() => { onNavigate(`client/${client.id}/overview`); setOpen(false); setQuery(''); }}><span><strong>{client.lastName}, {client.firstName}</strong><small>{client.id}</small></span><ArrowUpRight size={16} /></button></li>)}</ul>}</div><button className="finder-directory" onClick={() => { onNavigate('clients'); setOpen(false); }}>Open client directory <ArrowUpRight size={14} /></button></div>}
  </div>;
}
