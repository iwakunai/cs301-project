import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ArrowRight, Eye, EyeOff, Loader2, ShieldCheck } from 'lucide-react';
import { AuthShell } from './AuthShell';
import { CodeInput } from './CodeInput';
import { AuthenticatorSetup } from './AuthenticatorSetup';
import { useAuth } from './AuthContext';
import { authApi } from '../api/httpClient';
import { acceptCustomTokens, clearTokens, customSignInClient, takeReauthenticationReturn } from './cognito';
import type { SignInStep } from './cognitoCustom';

type Screen = 'PASSWORD' | 'TOTP' | 'SETUP' | 'NEW_PASSWORD' | 'RESET_REQUEST' | 'RESET_CODE' | 'COMPLETE';

export function CognitoSignInPage() {
  const { acceptSession, isSessionExpired } = useAuth();
  const [screen, setScreen] = useState<Screen>('PASSWORD');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [code, setCode] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [setup, setSetup] = useState<{ secret: string; otpauthUri: string } | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const codeRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);
  const busy = useRef(false);
  const mounted = useRef(true);
  const sdk = useRef<Awaited<ReturnType<typeof customSignInClient>> | null>(null);
  const [expiresAt, setExpiresAt] = useState(0);

  useEffect(() => { mounted.current = true; return () => { mounted.current = false; sdk.current?.clearCustomChallenge(); }; }, []);
  useEffect(() => { if (screen === 'TOTP' || screen === 'SETUP' || screen === 'RESET_CODE') codeRef.current?.focus(); }, [screen]);
  useEffect(() => { if (error) { if (screen === 'TOTP' || screen === 'SETUP') codeRef.current?.focus(); else errorRef.current?.focus(); } }, [error, screen]);
  useEffect(() => {
    if (!expiresAt) return;
    const timer = window.setTimeout(() => { void restart('This sign-in expired. Enter your email and password again.'); }, Math.max(0, expiresAt - Date.now()));
    return () => window.clearTimeout(timer);
  }, [expiresAt]);
  useEffect(() => {
    if (!setup) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn); return () => window.removeEventListener('beforeunload', warn);
  }, [setup]);

  async function restart(message = '') {
    const client = await customSignInClient(); sdk.current = client; client.clearCustomChallenge();
    if (!mounted.current) return;
    setScreen('PASSWORD'); setPassword(''); setConfirmation(''); setCode(''); setSetup(null); setExpiresAt(0); setError(''); setNotice(message);
    requestAnimationFrame(() => emailRef.current?.focus());
  }
  async function next(value: SignInStep) {
    if (!mounted.current) return;
    setCode(''); setPassword(''); setConfirmation('');
    if (value.kind === 'DONE') {
      setSetup(null); setExpiresAt(0); acceptCustomTokens(value.tokens, value.provider); setScreen('COMPLETE');
      // Cognito identity alone is insufficient: SQL must confirm current employment,
      // exclusive role, session cutoff and authorization before opening the workspace.
      try {
        const session = await authApi.session();
        if (!mounted.current) return;
        const resume = takeReauthenticationReturn();
        acceptSession(session, true);
        if (resume && resume !== '#login') window.location.hash = resume;
      } catch { clearTokens(); await restart(); throw new Error('CRM_SESSION_REJECTED'); }
    } else {
      setSetup(value.kind === 'SETUP' ? value : null); setScreen(value.kind);
      setExpiresAt(Date.now() + 180000);
    }
  }
  async function submit(event: FormEvent) {
    event.preventDefault(); if (busy.current) return;
    if ((screen === 'NEW_PASSWORD' || screen === 'RESET_CODE') && password !== confirmation) { setError('The passwords do not match.'); return; }
    busy.current = true; setPending(true); setError(''); setNotice('');
    try {
      const client = await customSignInClient();
      if (!mounted.current) return;
      sdk.current = client;
      if (screen === 'PASSWORD') await next(await client.startCustomSignIn(email, password));
      else if (screen === 'TOTP' || screen === 'SETUP' || screen === 'NEW_PASSWORD') await next(await client.answerCustomChallenge(screen === 'NEW_PASSWORD' ? password : code));
      else if (screen === 'RESET_REQUEST') {
        await client.requestCustomPasswordReset(email); setScreen('RESET_CODE');
        setNotice('If your account can receive a reset code, it was sent to its established contact. Otherwise contact your staff administrator.');
      } else if (screen === 'RESET_CODE') {
        await client.finishCustomPasswordReset(email, code, password);
        await restart('Your password is updated. Sign in with your new password and authenticator.');
      }
    } catch (failure) {
      const client = await customSignInClient();
      if (!mounted.current) return;
      const rejectedByCrm = (failure as Error).message === 'CRM_SESSION_REJECTED';
      if (['TOTP', 'SETUP', 'NEW_PASSWORD'].includes(screen) && !client.customChallengePending()) await restart();
      setError(rejectedByCrm ? 'Your CRM access could not be confirmed. Sign in again or contact your staff administrator.' : client.customAuthMessage(failure));
      setCode(''); setPassword(''); setConfirmation('');
    } finally { busy.current = false; if (mounted.current) setPending(false); }
  }
  const challenge = ['TOTP', 'SETUP', 'NEW_PASSWORD'].includes(screen);
  const needsPassword = screen === 'PASSWORD' || screen === 'NEW_PASSWORD' || screen === 'RESET_CODE';
  const needsCode = screen === 'TOTP' || screen === 'SETUP' || screen === 'RESET_CODE';
  const newPassword = screen === 'NEW_PASSWORD' || screen === 'RESET_CODE';
  const title = { PASSWORD: 'Sign in to your workspace', TOTP: 'Verify it’s you', SETUP: 'Set up your authenticator', NEW_PASSWORD: 'Set your staff password', RESET_REQUEST: 'Help signing in', RESET_CODE: 'Reset your password', COMPLETE: 'Opening your workspace' }[screen];
  return <AuthShell>
    <p className="eyebrow">{challenge ? 'ACCOUNT VERIFICATION' : 'WELCOME BACK'}</p><h2>{title}</h2>
    <p className="login-description">{screen === 'PASSWORD' ? 'Use your staff email and password. We’ll ask for your authenticator next.'
      : screen === 'TOTP' ? 'Open your authenticator app and enter your current six-digit code.'
      : screen === 'SETUP' ? 'Add your staff account to an authenticator app, then enter its current code.'
      : screen === 'NEW_PASSWORD' ? 'Replace your temporary password. Authenticator verification follows before access is granted.'
      : screen === 'RESET_REQUEST' ? 'Request a reset code for your established staff contact. Lost your authenticator? Contact your authorized staff administrator.'
      : screen === 'RESET_CODE' ? 'Enter the reset code and choose a new password. Your authenticator is still required for sign-in.' : 'Checking your staff access and current role…'}</p>
    {isSessionExpired && screen === 'PASSWORD' && <p role="status" className="login-message">Your previous session ended. Sign in again to continue.</p>}
    {notice && <p role="status" className="login-message">{notice}</p>}
    {error && <p id="cloud-signin-error" ref={errorRef} tabIndex={-1} className="login-error" role="alert">{error}</p>}
    {screen === 'COMPLETE' ? <p role="status">Confirming your CRM access…</p> : <form onSubmit={submit}>
      {(screen === 'PASSWORD' || screen === 'RESET_REQUEST') && <><label htmlFor="staff-email">Staff email</label><input ref={emailRef} id="staff-email" type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} disabled={pending} placeholder="you@yourbank.com" /></>}
      {setup && <AuthenticatorSetup id="cloud-signin-setup-key" {...setup} />}
      {needsCode && <><label htmlFor="staff-totp">{screen === 'RESET_CODE' ? 'Password reset code' : 'Authenticator code'}</label><CodeInput id="staff-totp" ref={codeRef} value={code} onChange={setCode} disabled={pending} invalid={!!error} describedBy={`cloud-code-help${error ? ' cloud-signin-error' : ''}`} /><span id="cloud-code-help" className="login-code-help">Enter all 6 digits. You can paste or autofill your code.</span></>}
      {needsPassword && <><label htmlFor="staff-password">{newPassword ? 'New password' : 'Password'}</label><div className="login-password-control"><input id="staff-password" type={showPassword ? 'text' : 'password'} autoComplete={newPassword ? 'new-password' : 'current-password'} required minLength={newPassword ? 12 : undefined} maxLength={128} value={password} onChange={event => setPassword(event.target.value)} disabled={pending} /><button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword} onClick={() => setShowPassword(value => !value)}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>
        {newPassword && <><span className="login-code-help">Use at least 12 characters with uppercase and lowercase letters, a number and a symbol.</span><label htmlFor="confirm-staff-password">Confirm new password</label><input id="confirm-staff-password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={confirmation} onChange={event => setConfirmation(event.target.value)} disabled={pending} /></>}
      </>}
      <button type="submit" disabled={pending || (needsCode && code.length !== 6)}>{pending ? <Loader2 size={18} className="animate-spin" /> : <ArrowRight size={18} />}<span>{pending ? 'Please wait…' : screen === 'PASSWORD' || screen === 'NEW_PASSWORD' ? 'Continue' : screen === 'RESET_REQUEST' ? 'Send reset code' : screen === 'RESET_CODE' ? 'Update password' : 'Verify and sign in'}</span></button>
    </form>}
    {screen !== 'COMPLETE' && <div className="auth-alternatives">{screen === 'PASSWORD' ? <button className="auth-text-button" type="button" disabled={pending} onClick={() => { setScreen('RESET_REQUEST'); setPassword(''); setError(''); setNotice(''); }}>Need help signing in?</button>
      : <button className="auth-text-button" type="button" disabled={pending} onClick={() => { void restart(); }}>Back to sign in</button>}
      {screen === 'RESET_CODE' && <button className="auth-text-button" type="button" disabled={pending} onClick={() => { setScreen('RESET_REQUEST'); setCode(''); setPassword(''); setConfirmation(''); setError(''); }}>Request another reset code</button>}
    </div>}
    <p className="login-trust-note"><ShieldCheck size={16} /><span>Authorized staff only. Your current role and client assignments govern access.</span></p>
  </AuthShell>;
}
