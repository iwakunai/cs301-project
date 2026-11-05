/** Isolated UI fixture: page-memory responses only. Never calls AWS or a running CRM API. */
import React from 'react';
import { createRoot } from 'react-dom/client';
import { AuthProvider } from '../../src/auth/AuthContext';
import { CloudSecurityPage } from '../../src/auth/CloudSecurityPage';
import '../../src/index.css';
import '../../src/design-system.css';

const now = Date.now();
const assessment = new URLSearchParams(location.search).get('assessment') === '1';
let role = 'ROOT';
let signedInAt = now;
let fail = false;
let sessions = [
  { id: 'synthetic-current', current: true, createdAt: now, expiresAt: now+3600000, idleExpiresAt: now+900000 },
  { id: 'synthetic-other', current: false, createdAt: now-30000, expiresAt: now+3570000, idleExpiresAt: now+870000 },
];
window.fetch = async (input, options) => {
  const url = String(input);
  if (!url.startsWith('/api/v1/auth/')) throw new Error('Fixture blocked an unexpected destination.');
  const path = url.replace('/api/v1/auth/', '');
  const method = options?.method || 'GET';
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  if (path === 'session' || path === 'activity') return json({ user: { id: 'synthetic-staff', name: 'Synthetic staff member', email: 'staff@example.test', role, status: 'ACTIVE', ...(assessment ? {identityProvider:'assessment'} : {}) }, serverTime: Date.now(), authenticatedAt: signedInAt, expiresAt: now+900000, idleExpiresAt: now+900000, absoluteExpiresAt: now+3600000 });
  if (path === 'sessions' && method === 'GET') return fail ? json({ detail: { code: 'UNAVAILABLE', message: 'Synthetic session list failure.' } }, 503) : json({ sessions });
  if (path === 'cloud/mfa/setup' && method === 'POST') return json({ setupId: 'a'.repeat(32), secret: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567', otpauthUri: 'otpauth://totp/Scrooge%20Bank%3Asynthetic%40example.test?secret=ABCDEFGHIJKLMNOPQRSTUVWXYZ234567&issuer=Scrooge%20Bank', expiresAt: Date.now()+180000 });
  if (path === 'cloud/mfa/confirm') {
    const body = JSON.parse(String(options?.body));
    return body.code !== '123456' ? json({ detail: { code: 'INVALID_CODE', message: 'That code was not accepted. Try the current code from the new authenticator.' } }, 422) : json({ notice: 'Synthetic authenticator replaced. Sign in with the new authenticator.' });
  }
  if (path === 'cloud/change-password') {
    const body = JSON.parse(String(options?.body));
    return body.currentPassword === 'SyntheticWrong!42' ? json({ detail: { code: 'SECURITY_NOT_AUTHORIZED', message: 'The current password was not accepted.' } }, 403) : fail ? json({ detail: { code: 'OUTCOME_UNKNOWN', message: 'Synthetic lost response.' } }, 503) : json({ notice: 'Synthetic password updated. Sign in again.' });
  }
  if (path === 'sessions/revoke-others') { sessions = sessions.filter(item => item.current); return json({ acknowledged: true }); }
  if (path.startsWith('sessions/') && method === 'DELETE') { sessions = sessions.filter(item => item.id !== path.slice(9)); return json({ acknowledged: true }); }
  if (path.startsWith('cloud/mfa/setup/') || path === 'logout') return json({ acknowledged: true });
  return json({ detail: { code: 'NOT_FOUND', message: 'No synthetic response for this operation.' } }, 404);
};

function Fixture() {
  const [epoch, setEpoch] = React.useState(0);
  const qaMode = new URLSearchParams(location.search).get('qa') === '1';
  return <>{qaMode && <aside style={{ padding: 12, background: '#fff4ce', display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
    <strong>Isolated synthetic Security UI — no AWS calls</strong>
    <label>Role <select aria-label="Synthetic role" onChange={event => { role = event.target.value; setEpoch(epoch+1); }}><option value="ROOT">Root</option><option value="ADMIN">Admin</option><option value="AGENT">Agent</option></select></label>
    <button onClick={() => { signedInAt = Date.now()-360000; setEpoch(epoch+1); }}>Expired verification</button>
    <button onClick={() => { signedInAt = Date.now(); setEpoch(epoch+1); }}>Fresh verification</button>
    <button onClick={() => { fail = !fail; }}>Toggle synthetic failure</button>
  </aside>}<main style={{ padding: 16 }}><AuthProvider key={epoch}><CloudSecurityPage /></AuthProvider></main></>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
