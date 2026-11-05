import { FormEvent, useEffect, useRef, useState } from 'react';
import { KeyRound, Monitor, ShieldCheck } from 'lucide-react';
import { authApi, cloudSecurityApi, type CloudMfaSetup } from '../api/httpClient';
import type { ApiError } from '../api/types';
import { useAuth } from './AuthContext';
import { AuthenticatorSetup } from './AuthenticatorSetup';
import { CodeInput } from './CodeInput';
import { login } from './cognito';
import type { SecuritySession } from './types';
import { Modal } from '../components/UI';

const when = (time: number) => new Date(time).toLocaleString();

/** Cognito self-service, separate from local credentials and the hosted-login branding. */
export function CloudSecurityPage() {
  const { session, signOut } = useAuth();
  const assessment = session?.user.identityProvider === 'assessment';
  const [sessions, setSessions] = useState<SecuritySession[]>([]);
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [sessionError, setSessionError] = useState('');
  const [notice, setNotice] = useState('');
  const [completed, setCompleted] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [password, setPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [confirmAction, setConfirmAction] = useState<{ title: string; description: string; label: string; run: () => void } | null>(null);
  const [setup, setSetup] = useState<CloudMfaSetup | null>(null);
  const [code, setCode] = useState('');
  const [now, setNow] = useState(Date.now());
  const errorRef = useRef<HTMLParagraphElement>(null);
  const codeRef = useRef<HTMLInputElement>(null);
  const clock = useRef({ server: session?.serverTime ?? Date.now(), at: performance.now() });
  const active = useRef(true);
  const busy = useRef(false);

  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  useEffect(() => {
    clock.current = { server: session?.serverTime ?? Date.now(), at: performance.now() };
    const tick = () => setNow(clock.current.server + performance.now() - clock.current.at);
    tick(); const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [session]);
  const recentlyVerified = !!session?.authenticatedAt && now < session.authenticatedAt + 300000;
  const enabled = recentlyVerified && !pending && !completed && !uncertain;

  async function loadSessions() {
    setLoading(true); setSessionError('');
    try {
      const value = await authApi.sessions();
      if (active.current) setSessions(value.sessions);
    } catch (failure) {
      if (active.current) setSessionError((failure as ApiError).message || 'Your sessions could not be loaded.');
    } finally { if (active.current) setLoading(false); }
  }
  useEffect(() => { void loadSessions(); }, []);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  useEffect(() => {
    if (!setup && !password && !newPassword) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [setup, password, newPassword]);

  async function action(run: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true; setPending(true); setError(''); setNotice('');
    try { await run(); }
    catch (failure) {
      const value = failure as ApiError;
      if (value.outcomeUnknown) {
        setUncertain(true); setSetup(null);
        setError('The result is uncertain and the change may have succeeded. Sign out and sign in again to check before repeating it.');
      } else setError(value.message || 'The security change could not be completed.');
      if (value.status === 401) window.dispatchEvent(new Event('crm-session-expired'));
    } finally { busy.current = false; if (active.current) setPending(false); }
  }

  async function changePassword(event: FormEvent) {
    event.preventDefault();
    if (newPassword !== confirmation) { setError('The new passwords do not match.'); return; }
    await action(async () => {
      try {
        const result = await cloudSecurityApi.changePassword(password, newPassword);
        setNotice(result.notice); setCompleted(true); setSetup(null);
      } finally { setPassword(''); setNewPassword(''); setConfirmation(''); }
    });
  }
  async function confirmSetup(event: FormEvent) {
    event.preventDefault();
    if (!setup) return;
    await action(async () => {
      try {
        const result = await cloudSecurityApi.confirmMfa(setup.setupId, code);
        setSetup(null); setNotice(result.notice); setCompleted(true);
      } finally { setCode(''); codeRef.current?.focus(); }
    });
  }
  function reauthenticate() {
    const run = () => {
      setPassword(''); setNewPassword(''); setConfirmation(''); setSetup(null); setCode('');
      void action(() => login({ prompt: 'login', returnHash: '#security' }));
    };
    if (setup || password || newPassword) setConfirmAction({ title: 'Confirm your identity again?', description: 'Unsaved password fields and authenticator setup details will be cleared before you return to staff sign-in.', label: 'Continue to sign-in', run });
    else run();
  }
  function revoke(id?: string, current = false) {
    setConfirmAction({ title: current ? 'Sign out this session?' : id ? 'Sign out this other session?' : 'Sign out your other sessions?',
      description: current ? 'This browser will return to staff sign-in.' : 'The selected CRM access will end. Other accounts are not affected.',
      label: current ? 'Sign out this session' : 'Sign out', run: () => { void action(async () => {
        if (id) await authApi.revokeSession(id); else await authApi.revokeOthers();
        if (current) { await signOut(); return; }
        setNotice(id ? 'The selected CRM session was signed out.' : 'Your other CRM sessions were signed out.');
        await loadSessions();
      }); } });
  }

  return <div className="security-page cloud-security-page">
    <header className="security-heading"><ShieldCheck size={28} /><div><p className="eyebrow">YOUR STAFF ACCOUNT</p><h1>Sign-in &amp; security</h1>
      <p>Manage your password, authenticator and access to this CRM.</p></div></header>
    {error && <p ref={errorRef} tabIndex={-1} className="login-error" role="alert">{error}</p>}
    {notice && <p className="login-message" role="status">{notice}</p>}
    <section className="security-card cloud-security-verification">
      <div><h2><ShieldCheck size={20} />{completed ? 'Security change completed' : uncertain ? 'Check your account before continuing' : 'Confirm your identity'}</h2>
        {completed || uncertain ? <p>Continue through the staff sign-in page. Use your new password or authenticator if the change succeeded.</p> : <>
          <p>{recentlyVerified ? 'Your recent sign-in allows security changes for a short time.' : assessment ? 'Sign in again with your password before making sensitive changes.' : 'Sign in again with your password and authenticator before making sensitive changes.'}</p>
          {session?.authenticatedAt && <p>Last sign-in: {when(session.authenticatedAt)}. CRM sessions end after 15 idle minutes or one hour overall.</p>}
        </>}
      </div>
      <button className="task-button task-button-secondary" disabled={pending} onClick={() => { if (completed || uncertain) void action(signOut); else reauthenticate(); }}>
        {completed || uncertain ? 'Return to sign-in' : 'Confirm identity again'}
      </button>
    </section>
    {!completed && <>
      <div className="security-grid">
        <section className="security-card"><h2><KeyRound size={20} />Password</h2>
          <p>Use 12–128 characters with uppercase and lowercase letters, a number and a symbol. Do not use whitespace. Cognito checks the configured password policy.</p>
          <form className="security-form" onSubmit={changePassword}>
            <label htmlFor="cloud-current-password">Current password</label><input id="cloud-current-password" type="password" autoComplete="current-password" required maxLength={128} value={password} disabled={!enabled} onChange={event => setPassword(event.target.value)} />
            <label htmlFor="cloud-new-password">New password</label><input id="cloud-new-password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={newPassword} disabled={!enabled} onChange={event => setNewPassword(event.target.value)} />
            <label htmlFor="cloud-confirm-password">Confirm new password</label><input id="cloud-confirm-password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={confirmation} disabled={!enabled} onChange={event => setConfirmation(event.target.value)} />
            <button className="task-button task-button-primary" disabled={!enabled}>{pending ? 'Working…' : 'Update password'}</button>
          </form><p className="cloud-security-hint">A successful password change signs out your CRM sessions.</p>
        </section>
        <section className="security-card"><h2><ShieldCheck size={20} />Authenticator</h2>
          {assessment ? <p>This assessment account signs in with a password. Contact the project operator if you need help signing in.</p> : <>
          <p>Authenticator codes are required for staff sign-in. Keep your current authenticator until the replacement has been verified.</p>
          {setup ? <form className="security-form" onSubmit={confirmSetup}>
            <AuthenticatorSetup id="cloud-setup-key" secret={setup.secret} otpauthUri={setup.otpauthUri} />
            <p>Verify before {when(setup.expiresAt)}. Starting setup in another session replaces this setup.</p>
            <label htmlFor="cloud-setup-code">Code from the new authenticator</label><CodeInput ref={codeRef} id="cloud-setup-code" value={code} onChange={setCode} disabled={!enabled || now >= setup.expiresAt} />
            <div className="cloud-security-actions"><button className="task-button task-button-primary" disabled={!enabled || code.length !== 6 || now >= setup.expiresAt}>Verify replacement</button>
              <button type="button" className="task-button task-button-secondary" disabled={pending} onClick={() => { void action(async () => { await cloudSecurityApi.discardMfa(setup.setupId); setSetup(null); setCode(''); setNotice('Setup discarded. Your current authenticator remains active.'); }); }}>Discard setup</button></div>
          </form> : <button className="task-button task-button-secondary" disabled={!enabled} onClick={() => setConfirmAction({ title: 'Replace your authenticator?', description: 'Keep your current authenticator. It remains active until you verify the new one. Successful replacement signs out your CRM sessions.', label: 'Prepare replacement', run: () => { void action(async () => { setSetup(await cloudSecurityApi.setupMfa()); }); } })}>Replace authenticator</button>}
          <p className="cloud-security-hint">Successful replacement signs out your CRM sessions. The setup key stays only in this page’s memory.</p> </>}
        </section>
      </div>
      <section className="security-card"><div className="security-sessions-heading"><div><h2><Monitor size={20} />CRM sessions</h2>
        <p>These are sessions that have accessed this CRM, not a list of all Cognito devices. At most 100 active sessions are shown. Viewing the list does not extend another session.</p></div>
        <button className="task-button task-button-secondary" disabled={pending || loading} onClick={() => { void loadSessions(); }}>Refresh sessions</button></div>
        {sessionError && <p className="login-error" role="alert">{sessionError}</p>}
        {loading ? <p role="status">Loading your sessions…</p> : !sessionError && (sessions.length ? <ul className="security-sessions">{sessions.map(item => <li key={item.id}>
          <div><strong>{item.current ? 'This session' : 'Another CRM session'}</strong><span>Signed in {when(item.createdAt)}</span><span>Idle deadline {when(item.idleExpiresAt)} · Ends {when(item.expiresAt)}</span></div>
          <button className="task-button task-button-secondary" disabled={!enabled} onClick={() => { void revoke(item.id, item.current); }}>{item.current ? 'Sign out this session' : 'Sign out session'}</button>
        </li>)}</ul> : <p>No active CRM sessions were returned. Refresh to check again.</p>)}
        <button className="task-button task-button-secondary" disabled={!enabled || loading || !!sessionError || !sessions.some(item => !item.current)} onClick={() => { void revoke(); }}>Sign out other sessions</button>
      </section>
    </>}
    <section className="security-card"><h2>Account recovery</h2>
      {assessment ? <p>Contact the project operator if you forget this assessment account's password. Email recovery is not available for these testing addresses.</p> : <>
      <p>Forgotten password: sign out and choose “Forgot your password?” on the staff sign-in page. Reset instructions go to a verified recovery contact. You still need your authenticator for the next sign-in.</p>
      <p>Lost authenticator: contact your authorised project operator for identity verification and controlled recovery. A Root CRM account also needs this operator process. This page cannot bypass MFA.</p>
      </>}
      <p>Local-demo recovery codes do not work with this Cognito account.</p>
    </section>
    <Modal isOpen={!!confirmAction} onClose={() => setConfirmAction(null)} title={confirmAction?.title || 'Confirm security action'} description={confirmAction?.description} busy={pending} unsavedChanges={false}>
      <div className="cloud-security-actions"><button className="task-button task-button-secondary" disabled={pending} onClick={() => setConfirmAction(null)}>Cancel</button>
        <button className="task-button task-button-primary" disabled={pending} onClick={() => { const selected = confirmAction; setConfirmAction(null); selected?.run(); }}>{confirmAction?.label}</button></div>
    </Modal>
  </div>;
}
