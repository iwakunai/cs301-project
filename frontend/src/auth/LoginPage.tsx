import { useEffect, useRef, useState, FormEvent } from 'react';
import { ArrowRight, ShieldCheck, LockKeyhole, Loader2, Eye, EyeOff } from 'lucide-react';
import { AssetAttribution, BrandSignature, Mascot, MotionToggle } from '../brand/Brand';
import { useAuth } from './AuthContext';
import { authApi, request } from '../api/httpClient';
import type { ApiError } from '../api/types';
import type { AuthSession, LoginChallenge } from './types';
import { CodeInput } from './CodeInput';
import { AuthenticatorSetup } from './AuthenticatorSetup';

const failureMessage = (failure: unknown) => (failure as ApiError).message || 'The request could not be completed. Try again.';
export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  return <section className="auth-recovery-codes"><h2>Save your recovery codes</h2><p>These codes are shown only once. Store them in your password manager or another safe place. Each code can be used once when you cannot use your authenticator.</p><ul aria-label="Recovery codes">{codes.map(code => <li key={code}><code>{code}</code></li>)}</ul><label className="auth-check"><input type="checkbox" checked={saved} onChange={event => setSaved(event.target.checked)} />I have saved my recovery codes securely</label><button type="button" disabled={!saved} onClick={onDone}>Continue</button></section>;
}
export function PasswordResetPage() {
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [totp, setTotp] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [complete, setComplete] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('');
    if (password !== confirmation) { setError('The passwords do not match.'); return; }
    setPending(true);
    try {
      const token = window.location.hash.split('/')[1] || '';
      await request('/auth/reset-password', 'POST', { token, password, totp });
      window.dispatchEvent(new Event('crm-session-expired'));
      setComplete(true); setPassword(''); setConfirmation(''); setTotp('');
      window.history.replaceState(null, '', '#reset-password');
    } catch (failure) { setError(failureMessage(failure)); }
    finally { setPending(false); }
  }
  return <main className="reset-shell"><div className="login-form-card reset-card"><div className="login-lock"><LockKeyhole size={23} /></div><p className="eyebrow">STAFF ACCOUNT RECOVERY</p><h2>{complete ? 'Your password is updated' : 'Set a new password'}</h2><p className="login-description">{complete ? 'Existing sessions have been revoked. Sign in again using your new password and authenticator.' : 'This recovery link is single-use and expires after 15 minutes. Your existing authenticator is still required.'}</p>{error && <p role="alert" className="login-error">{error}</p>}{complete ? <button onClick={() => { window.location.hash = '#login'; }}>Return to sign in<ArrowRight size={18} /></button> : <form onSubmit={submit}><label htmlFor="new-password">New password</label><input id="new-password" type="password" autoComplete="new-password" minLength={15} maxLength={128} required value={password} onChange={event => setPassword(event.target.value)} /><span className="login-code-help">Use 15–128 characters. A unique passphrase is welcome; common or compromised passwords are rejected.</span><label htmlFor="confirm-password">Confirm password</label><input id="confirm-password" type="password" autoComplete="new-password" minLength={15} maxLength={128} required value={confirmation} onChange={event => setConfirmation(event.target.value)} /><label htmlFor="reset-totp">Authenticator code</label><CodeInput id="reset-totp" value={totp} onChange={setTotp} /><button disabled={pending || totp.length !== 6}>{pending ? 'Updating password…' : 'Update password'}</button></form>}<p className="login-development-note">Demo environment · Use synthetic data only. Recovery messages stay in the demo inbox.</p></div></main>;
}

export function LoginPage() {
  const { acceptSession, isSessionExpired } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [challenge, setChallenge] = useState<LoginChallenge | null>(null);
  const [setup, setSetup] = useState<{ secret: string; otpauthUri: string } | null>(null);
  const [completed, setCompleted] = useState<(AuthSession & { recoveryCodes?: string[] }) | null>(null);
  const [method, setMethod] = useState<'TOTP' | 'RECOVERY_CODE'>('TOTP');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  const [checking, setChecking] = useState(true);
  const [uncertain, setUncertain] = useState(false);
  const [help, setHelp] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [remaining, setRemaining] = useState(0);
  const [retryUntil, setRetryUntil] = useState(0);
  const [retrySeconds, setRetrySeconds] = useState(0);
  const timing = useRef({ until: 0 });
  const codeRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const restore = (value: LoginChallenge) => {
    timing.current.until = performance.now() + Math.max(0, value.expiresAt - value.serverTime);
    setRemaining(Math.ceil((value.expiresAt - value.serverTime) / 1000));
    setChallenge(value); setPassword(''); setCode(''); setHelp(false); setMethod('TOTP'); setSetup(null);
  };
  useEffect(() => {
    let active = true;
    authApi.challenge().then(value => { if (active) restore(value); }).catch((failure: ApiError) => {
      if (active && (!failure.status || failure.status >= 500)) { setError('We could not check for an unfinished sign-in. Check your connection and retry.'); setUncertain(true); }
    }).finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, []);
  useEffect(() => { if (challenge) codeRef.current?.focus(); }, [challenge, method, setup]);
  useEffect(() => {
    if (!setup && !completed?.recoveryCodes?.length) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener('beforeunload', warn); return () => window.removeEventListener('beforeunload', warn);
  }, [setup, completed]);
  useEffect(() => {
    const tick = () => {
      setRetrySeconds(Math.max(0, Math.ceil((retryUntil - performance.now()) / 1000)));
      if (!challenge) return;
      const seconds = Math.max(0, Math.ceil((timing.current.until - performance.now()) / 1000));
      setRemaining(seconds);
      if (!seconds) { setChallenge(null); setSetup(null); setCode(''); setMethod('TOTP'); setNotice('This sign-in expired. Enter your email and password to start again.'); emailRef.current?.focus(); }
    };
    const timer = window.setInterval(tick, 500); return () => clearInterval(timer);
  }, [challenge, retryUntil]);
  const finish = (value: AuthSession & { recoveryCodes?: string[] }) => {
    setCode(''); setSetup(null); setChallenge(null); setPassword('');
    if (value.recoveryCodes?.length) setCompleted(value); else acceptSession(value, true);
  };
  async function recoverOutcome() {
    setPending(true); setError('');
    try {
      try { finish(await authApi.session()); setUncertain(false); return; }
      catch (failure) { if ((failure as ApiError).status !== 401) throw failure; }
      try { restore(await authApi.challenge()); setNotice('Sign-in is still pending. Enter a current code and choose Verify when ready.'); }
      catch (failure) { if ((failure as ApiError).status !== 401) throw failure; setChallenge(null); setSetup(null); setNotice('No pending sign-in remains. Enter your credentials again.'); }
      setUncertain(false);
    } catch { setError('We still cannot confirm the outcome. Check your connection, then check sign-in status again.'); }
    finally { setPending(false); }
  }
  function handleFailure(failure: ApiError) {
    setCode('');
    if (failure.outcomeUnknown || !failure.status) { setPassword(''); setUncertain(true); setError('The response was lost. Check sign-in status before trying again.'); return; }
    if (failure.status === 429) { const seconds = Math.max(1, failure.retryAfterSeconds || 60); setRetrySeconds(seconds); setRetryUntil(performance.now() + seconds * 1000); }
    if (/CHALLENGE.*(EXPIRED|EXHAUSTED|INVALID|REQUIRED)|MFA_CHALLENGE/.test(failure.code || '')) { setChallenge(null); setSetup(null); setMethod('TOTP'); }
    setError(failureMessage(failure)); requestAnimationFrame(() => codeRef.current?.focus());
  }
  async function submit(event: FormEvent) {
    event.preventDefault(); if (pending || uncertain || retrySeconds) return;
    setPending(true); setError(''); setNotice('');
    try { if (challenge) finish(await authApi.verify(code, method)); else restore(await authApi.start(email, password)); }
    catch (failure) { handleFailure(failure as ApiError); }
    finally { setPending(false); }
  }
  async function cancel() {
    setPending(true); setError('');
    try { await authApi.cancel(); setChallenge(null); setSetup(null); setCode(''); setPassword(''); setMethod('TOTP'); setNotice('Enter the account you want to use.'); requestAnimationFrame(() => emailRef.current?.focus()); }
    catch (failure) { handleFailure(failure as ApiError); }
    finally { setPending(false); }
  }
  async function setupAuthenticator() {
    setPending(true); setError(''); try { setSetup(await authApi.loginSetup()); } catch (failure) { handleFailure(failure as ApiError); } finally { setPending(false); }
  }
  async function requestHelp(event: FormEvent) {
    event.preventDefault(); setPending(true); setError('');
    try { await request('/auth/forgot-password', 'POST', { email }); setNotice('If this account can receive a reset link, a message will be sent through its established contact. The authenticator is still required.'); }
    catch (failure) { handleFailure(failure as ApiError); }
    finally { setPending(false); }
  }
  return <div className="login-shell">
    <section className="login-story">
      <a className="login-brand" href="#login" aria-label="Scrooge Global Bank"><BrandSignature /></a>
      <div className="login-story-content"><p className="eyebrow">THE RELATIONSHIP WORKSPACE</p><h1>Relationships,<br />well looked after.</h1>
        <p>A clear view of your clients. A considered next step. One connected workspace for the people behind every relationship.</p>
        <div className="login-mascot-panel"><Mascot name="money" /></div>
        <div className="login-value"><ShieldCheck size={18} /><span>Staff access protected by multi-factor authentication</span></div>
      </div><div><p className="login-footer"><span className="environment-dot" />DEMO ENVIRONMENT · USE SYNTHETIC DATA ONLY</p><AssetAttribution /></div>
    </section>
    <main className="login-form-wrap"><div className="login-form-card">
      <div className="login-lock"><LockKeyhole size={24} /></div>
      {completed?.recoveryCodes?.length ? <RecoveryCodes codes={completed.recoveryCodes} onDone={() => acceptSession(completed, true)} /> : <>
      <p className="eyebrow">{challenge ? 'STEP 2 OF 2 · ACCOUNT VERIFICATION' : 'WELCOME BACK'}</p>
      <h2>{challenge ? challenge.nextStep === 'SETUP' ? 'Set up your authenticator' : 'Verify it’s you' : help ? 'Help signing in' : 'Sign in to your workspace'}</h2>
      <p className="login-description">{challenge ? challenge.nextStep === 'SETUP' ? 'Add your staff account to an authenticator app before entering your workspace.' : `Continue as ${challenge.maskedEmail}. ${method === 'TOTP' ? 'Open your authenticator app for your current code.' : 'Enter one of your saved, single-use recovery codes.'}` : help ? 'Request a password reset using your established staff contact. Lost your authenticator too? Contact your authorized staff administrator for assisted recovery.' : 'Use your staff email and password. We’ll ask for your authenticator next.'}</p>
      {isSessionExpired && <p className="login-message" role="status">Your session expired or was signed out. Sign in again to continue.</p>}
      {notice && <p className="login-message" role="status">{notice}</p>}
      {error && <p id="auth-error" className="login-error" role="alert">{error}</p>}
      {checking ? <p role="status">Checking for an unfinished sign-in…</p> : uncertain ? <button disabled={pending} onClick={recoverOutcome}>{pending ? 'Checking…' : 'Check sign-in status'}</button> : <>
      {challenge?.nextStep === 'SETUP' && !setup ? <button disabled={pending || !!retrySeconds} onClick={setupAuthenticator}>{pending ? 'Preparing setup…' : 'Set up authenticator'}</button> : <form onSubmit={help ? requestHelp : submit}>
        {!challenge ? <><label htmlFor="staff-email">Staff email</label><input ref={emailRef} id="staff-email" type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} placeholder="you@staff.scroogebank.internal" disabled={pending} />
        {!help && <><label htmlFor="staff-password">Password</label><div className="login-password-control"><input id="staff-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required maxLength={128} value={password} onChange={event => setPassword(event.target.value)} disabled={pending} /><button type="button" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div></>}</> : <>
          {setup && <AuthenticatorSetup id="login-setup-key" secret={setup.secret} otpauthUri={setup.otpauthUri} />}
          <label htmlFor="staff-totp">{method === 'TOTP' ? 'Authenticator code' : 'Recovery code'}</label>
          {method === 'TOTP' ? <CodeInput ref={codeRef} id="staff-totp" value={code} onChange={setCode} disabled={pending} invalid={!!error} describedBy={`auth-code-help${error ? ' auth-error' : ''}`} /> : <input ref={codeRef} id="staff-totp" autoComplete="off" required value={code} onChange={event => setCode(event.target.value)} disabled={pending} aria-describedby="auth-code-help" />}
          <span id="auth-code-help" className="login-code-help">{method === 'TOTP' ? 'Enter all 6 digits. You can paste or autofill your code.' : 'A recovery code can be used only once.'}</span>
          <p className="auth-expiry">Complete this sign-in in {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')}. Your authenticator rotates its code separately.</p>
        </>}
        {retrySeconds > 0 && <p className="login-message"><span role="status">Too many attempts. Wait before trying again.</span><span aria-live="off"> Try again in {retrySeconds} seconds.</span></p>}
        <button type="submit" disabled={pending || !!retrySeconds || (challenge && method === 'TOTP' && code.length !== 6) || undefined}>{pending ? <Loader2 size={18} className="animate-spin" /> : <ArrowRight size={18} />}<span>{pending ? 'Please wait…' : challenge ? challenge.nextStep === 'SETUP' ? 'Verify and enable authenticator' : 'Verify and sign in' : help ? 'Request reset link' : 'Continue'}</span></button>
      </form>}
      {challenge ? <div className="auth-alternatives"><button className="auth-text-button" type="button" disabled={pending} onClick={cancel}>Change account / start again</button>{challenge.methods?.includes('RECOVERY_CODE') && <button className="auth-text-button" type="button" disabled={pending} onClick={() => { setCode(''); setError(''); setMethod(value => value === 'TOTP' ? 'RECOVERY_CODE' : 'TOTP'); }}>{method === 'TOTP' ? 'Use a recovery code' : 'Use authenticator instead'}</button>}<details><summary>Can’t use your authenticator?</summary><p>Use a saved recovery code if available. Otherwise contact your authorized staff administrator. A password reset does not remove authenticator protection.</p></details></div> : <button className="auth-text-button" type="button" disabled={pending} onClick={() => { setHelp(value => !value); setError(''); setNotice(''); setPassword(''); }}>{help ? 'Back to sign in' : 'Need help signing in?'}</button>}
      </>}
      </>}
      <p className="login-trust-note"><ShieldCheck size={16} /><span>Authorized staff only. Your current role and client assignments govern access.</span></p><MotionToggle />
    </div></main>
  </div>;
}
