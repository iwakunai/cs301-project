// Cognito-mode (VITE_AUTH_MODE=cognito) sign-in, callback and security views.
// Password, TOTP enrolment and recovery all happen in Cognito managed login: no local form,
// fixture hint or authenticator secret is rendered (and the local LoginPage is tree-shaken out).
import { useEffect, useRef, useState } from 'react';
import { ArrowRight, KeyRound, LockKeyhole, ShieldCheck } from 'lucide-react';
import { AssetAttribution, BrandSignature, Mascot } from '../brand/Brand';
import { authApi } from '../api/httpClient';
import { useAuth } from './AuthContext';
import { completeCallback, finishCallback, login } from './cognito';

function Shell({ children }: { children: React.ReactNode }) {
  return <div className="login-shell">
    <section className="login-story">
      <a className="login-brand" href="/" aria-label="Scrooge Global Bank"><BrandSignature /></a>
      <div className="login-story-content"><p className="eyebrow">THE RELATIONSHIP WORKSPACE</p><h1>Relationships,<br />well looked after.</h1>
        <p>A clear view of your clients. A considered next step. One connected workspace for the people behind every relationship.</p>
        <div className="login-mascot-panel"><Mascot name="money" /></div>
        <div className="login-value"><ShieldCheck size={18} /><span>Staff access protected by multi-factor authentication</span></div>
      </div><div><p className="login-footer"><span className="environment-dot" />SYNTHETIC DATA ONLY</p><AssetAttribution /></div>
    </section>
    <main className="login-form-wrap"><div className="login-form-card">
      <div className="login-lock"><LockKeyhole size={24} /></div>{children}
    </div></main>
  </div>;
}

export function CognitoLoginPage() {
  const { isSessionExpired } = useAuth();
  const [pending, setPending] = useState(false);
  return <Shell>
    <p className="eyebrow">WELCOME BACK</p>
    <h2>Sign in to the CRM</h2>
    <p className="login-description">{isSessionExpired ? 'Your session ended. Sign in again to continue.' : 'You will continue to the staff sign-in page for your password and authenticator code.'}</p>
    <button disabled={pending} onClick={() => { setPending(true); void login({ returnHash: window.location.hash }); }}>
      {pending ? 'Opening sign-in…' : 'Sign in with Scrooge staff account'}<ArrowRight size={18} />
    </button>
  </Shell>;
}

export function CognitoCallback() {
  const { acceptSession } = useAuth();
  const [error, setError] = useState('');
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return; // the code is single-use: never exchange twice (StrictMode/dev)
    started.current = true;
    completeCallback()
      .then(async returnHash => {
        const session = await authApi.session();
        finishCallback();
        acceptSession(session, true);
        if (returnHash) window.location.hash = returnHash;
      })
      .catch((failure: unknown) => setError((failure as { message?: string }).message || 'Sign-in could not be completed.'));
  }, [acceptSession]);
  return <Shell>
    <p className="eyebrow">SIGNING IN</p>
    {error ? <><p role="alert" className="login-error">{error}</p>
      <button onClick={() => { void login(); }}>Start sign-in again<ArrowRight size={18} /></button></>
      : <p role="status" className="login-description">Completing your sign-in…</p>}
  </Shell>;
}

export function CognitoSecurityPage() {
  const { session } = useAuth();
  return <div className="security-page">
    <header className="security-heading"><ShieldCheck size={28} /><div><p className="eyebrow">YOUR STAFF ACCOUNT</p><h1>Sign-in & security</h1>
      <p>Your password and authenticator are managed by the staff sign-in service.</p></div></header>
    <section className="security-card"><h2><KeyRound size={20} />Password and authenticator</h2>
      <p>To change your password, sign out and choose “Forgot your password?” on the staff sign-in page. Your authenticator code is still required. Contact an administrator to replace a lost authenticator.</p>
      {session?.authenticatedAt && <p>Signed in at {new Date(session.authenticatedAt).toLocaleString()}. Sessions end after 15 minutes without interaction or one hour after sign-in.</p>}
      <button className="task-button task-button-secondary" onClick={() => { void login({ prompt: 'login', returnHash: '#security' }); }}>Sign in again now</button>
    </section>
  </div>;
}
