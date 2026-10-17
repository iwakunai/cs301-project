import { FormEvent, useEffect, useState } from 'react';
import { KeyRound, ShieldCheck } from 'lucide-react';
import { authApi } from '../api/httpClient';
import type { ApiError } from '../api/types';
import type { SecuritySession } from './types';
import { useAuth } from './AuthContext';
import { CodeInput } from './CodeInput';
import { RecoveryCodes } from './LoginPage';
import { AuthenticatorSetup } from './AuthenticatorSetup';

const formatTime = (time: number) => new Date(time).toLocaleString();
export function SecurityPage() {
  const { acceptSession, refreshSession } = useAuth();
  const [sessions, setSessions] = useState<SecuritySession[]>([]);
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [verified, setVerified] = useState(false);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [setup, setSetup] = useState<{ secret: string; otpauthUri: string; expiresAt: number } | null>(null);
  const [setupCode, setSetupCode] = useState('');
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  async function loadSessions() {
    setLoading(true);
    try { setSessions((await authApi.sessions()).sessions); }
    catch (failure) { setError((failure as ApiError).message || 'Could not load your sessions.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void loadSessions(); }, []);
  useEffect(() => {
    if (!setup && !recoveryCodes) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener('beforeunload', warn); return () => window.removeEventListener('beforeunload', warn);
  }, [setup, recoveryCodes]);
  async function action(run: () => Promise<void>) {
    if (pending) return;
    setPending(true); setError(''); setNotice('');
    try { await run(); }
    catch (failure) {
      const error = failure as ApiError;
      if (/RECENT_AUTH|REAUTH/.test(error.code || '')) setVerified(false);
      if (error.status === 401 && /SESSION|UNAUTHENTICATED|AUTH_REQUIRED|STAFF_DISABLED/.test(error.code || '')) window.dispatchEvent(new Event('crm-session-expired'));
      setError(error.outcomeUnknown ? 'The response was lost. Check your session and security settings before repeating the action. Newly generated recovery codes cannot be retrieved; generate a replacement set only when ready to invalidate the previous set.' : error.message || 'The request could not be completed.');
    } finally { setPending(false); }
  }
  async function reauthenticate(event: FormEvent) {
    event.preventDefault();
    await action(async () => {
      try { acceptSession(await authApi.reauthenticate(password, code)); setVerified(true); setNotice('Identity verified. Sensitive changes are available for a short time.'); }
      finally { setPassword(''); setCode(''); }
    });
  }
  async function changePassword(event: FormEvent) {
    event.preventDefault();
    if (newPassword !== confirmation) { setError('The new passwords do not match.'); return; }
    await action(async () => { await authApi.changePassword(newPassword); setNewPassword(''); setConfirmation(''); setVerified(false); window.dispatchEvent(new Event('crm-session-expired')); });
  }
  async function confirmFactor(event: FormEvent) {
    event.preventDefault();
    await action(async () => {
      const result = await authApi.confirmMfa(setupCode);
      setSetup(null); setSetupCode(''); setRecoveryCodes(result.recoveryCodes); setVerified(false); setNotice(result.notice || 'Authenticator updated. Save the new recovery codes.');
      await refreshSession(); await loadSessions();
    });
  }
  return <div className="security-page">
    <header className="security-heading"><ShieldCheck size={28} /><div><p className="eyebrow">YOUR STAFF ACCOUNT</p><h1>Sign-in & security</h1><p>Manage your password, authenticator and active sessions.</p></div></header>
    {error && <p className="login-error" role="alert">{error}</p>}
    {notice && <p className="login-message" role="status">{notice}</p>}
    {recoveryCodes ? <div className="security-card login-form-card"><RecoveryCodes codes={recoveryCodes} onDone={() => { setRecoveryCodes(null); setNotice('Recovery codes hidden. Keep your saved copy safe.'); }} /></div> : <>
    <section className="security-card"><h2><KeyRound size={20} />Confirm your identity</h2><p>Sensitive changes require your password and a current authenticator code, or an unused recovery code. Verification expires after a short time.</p>
      {verified ? <p className="auth-verified"><ShieldCheck size={18} />Identity recently verified</p> : <form className="security-form" onSubmit={reauthenticate}>
        <label htmlFor="security-password">Current password</label><input id="security-password" type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={event => setPassword(event.target.value)} disabled={pending} />
        <label htmlFor="security-code">Authenticator or recovery code</label><input id="security-code" type="text" autoComplete="one-time-code" required maxLength={80} value={code} onChange={event => setCode(event.target.value)} disabled={pending} />
        <button className="task-button task-button-primary" disabled={pending}>{pending ? 'Verifying…' : 'Verify identity'}</button>
      </form>}
    </section>
    <div className="security-grid">
      <section className="security-card"><h2>Password</h2><p>Use 15–128 characters. Choose a unique passphrase and avoid common or reused passwords. You can paste from your password manager.</p><form className="security-form" onSubmit={changePassword}>
        <label htmlFor="security-new-password">New password</label><input id="security-new-password" type="password" autoComplete="new-password" required minLength={15} maxLength={128} value={newPassword} onChange={event => setNewPassword(event.target.value)} disabled={pending || !verified} />
        <label htmlFor="security-confirm-password">Confirm new password</label><input id="security-confirm-password" type="password" autoComplete="new-password" required minLength={15} maxLength={128} value={confirmation} onChange={event => setConfirmation(event.target.value)} disabled={pending || !verified} />
        <button className="task-button task-button-primary" disabled={pending || !verified}>Update password</button>
      </form></section>
      <section className="security-card"><h2>Authenticator</h2><p>Replacing your authenticator keeps the current one active until you verify the new one. Successful replacement signs out other sessions and invalidates older recovery codes.</p>
        {setup ? <form className="security-form" onSubmit={confirmFactor}><p>Add a time-based account in your authenticator using this manual setup key. Keep the key private. Complete setup before {formatTime(setup.expiresAt)}.</p><AuthenticatorSetup id="security-setup-key" secret={setup.secret} otpauthUri={setup.otpauthUri} /><label htmlFor="security-setup-code">Code from new authenticator</label><CodeInput id="security-setup-code" value={setupCode} onChange={setSetupCode} disabled={pending} /><button className="task-button task-button-primary" disabled={pending || setupCode.length !== 6}>Verify new authenticator</button><button className="task-button task-button-secondary" type="button" disabled={pending} onClick={() => { setSetup(null); setSetupCode(''); }}>Discard setup</button></form> : <button className="task-button task-button-secondary" disabled={pending || !verified} onClick={() => action(async () => { setSetup(await authApi.setupMfa()); })}>Replace authenticator</button>}
        <h3>Recovery codes</h3><p>Generate a new set only when you can save it now. This immediately invalidates every previous recovery code. Codes are shown once and never saved in this browser.</p><button className="task-button task-button-secondary" disabled={pending || !verified} onClick={() => { if (window.confirm('Invalidate all previous recovery codes and show a replacement set now?')) void action(async () => { const result = await authApi.recoveryCodes(); setRecoveryCodes(result.recoveryCodes); setNotice(result.notice); }); }}>Replace recovery codes</button>
      </section>
    </div>
    </>}
    <section className="security-card"><div className="security-sessions-heading"><div><h2>Active sessions</h2><p>Sessions end after 15 minutes without interaction or one hour after sign-in. Viewing this list does not keep another session active.</p></div><button className="task-button task-button-secondary" disabled={pending || loading} onClick={() => { setError(''); void loadSessions(); }}>Refresh sessions</button></div>
      {loading ? <p role="status">Loading sessions…</p> : sessions.length ? <ul className="security-sessions">{sessions.map(session => <li key={session.id}><div><strong>{session.current ? 'This session' : 'Another staff session'}</strong><span>Signed in {formatTime(session.createdAt)}</span><span>Idle deadline {formatTime(session.idleExpiresAt)} · Ends {formatTime(session.expiresAt)}</span></div><button className="task-button task-button-secondary" disabled={pending} onClick={() => { if (window.confirm(session.current ? 'Sign out this session?' : 'Revoke this session?')) void action(async () => { await authApi.revokeSession(session.id); if (session.current) window.dispatchEvent(new Event('crm-session-expired')); else await loadSessions(); }); }}>{session.current ? 'Sign out' : 'Revoke'}</button></li>)}</ul> : <p>No active sessions could be listed. Refresh to check again.</p>}
      <button className="task-button task-button-secondary" disabled={pending || loading} onClick={() => { if (window.confirm('Sign out every other session?')) void action(async () => { await authApi.revokeOthers(); setNotice('Other sessions signed out.'); await loadSessions(); }); }}>Sign out other sessions</button>
    </section>
  </div>;
}

export function SessionWarning() {
  const { idleWarning, staySignedIn, signOut } = useAuth();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  if (!idleWarning) return null;
  return <aside className="auth-session-warning" aria-label="Session ending soon"><p role="status">Your session ends in less than two minutes. Continue to refresh the idle deadline; the one-hour sign-in limit still applies.</p>{error && <p role="alert">{error}</p>}<button disabled={pending} onClick={async () => { setPending(true); setError(''); try { await staySignedIn(); } catch { setError('Could not extend this session. Check your connection.'); } finally { setPending(false); } }}>Continue working</button><button disabled={pending} onClick={async () => { setPending(true); try { await signOut(); } catch { setError('Sign out could not be confirmed. Try again.'); } finally { setPending(false); } }}>Sign out</button></aside>;
}
