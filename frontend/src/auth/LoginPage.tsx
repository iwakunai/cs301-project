import { verifiedQuote } from '../brand/messages';
import { useState, FormEvent } from 'react';
import { ArrowRight, ShieldCheck, LockKeyhole, Loader2, Eye, EyeOff } from 'lucide-react';
import { AssetAttribution, BrandSignature, Mascot, MotionToggle } from '../brand/Brand';
import { useAuth } from './AuthContext';
import { request } from '../api/httpClient';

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
      setComplete(true);
      window.history.replaceState(null, '', '#reset-password');
    } catch (failure: any) { setError(failure.message || 'Unable to reset your password. Request a new recovery link.'); }
    finally { setPending(false); }
  }
  return <main className="reset-shell"><div className="login-form-card reset-card"><div className="login-lock"><LockKeyhole size={23} /></div><p className="eyebrow">STAFF ACCOUNT RECOVERY</p><h2>{complete ? 'Your password is updated' : 'Set a new password'}</h2><p className="login-description">{complete ? 'Existing sessions have been revoked. Sign in again using your new password and authenticator.' : 'This recovery link is single-use and expires after 15 minutes. Your existing authenticator is still required.'}</p>{error && <p role="alert" className="login-error">{error}</p>}{complete ? <button onClick={() => { window.location.hash = '#login'; }}>Return to sign in<ArrowRight size={18} /></button> : <form onSubmit={submit}><label htmlFor="new-password">New password</label><input id="new-password" type="password" autoComplete="new-password" minLength={12} required value={password} onChange={event => setPassword(event.target.value)} /><span className="login-code-help">Use at least 12 characters, including uppercase, lowercase and a number.</span><label htmlFor="confirm-password">Confirm password</label><input id="confirm-password" type="password" autoComplete="new-password" minLength={12} required value={confirmation} onChange={event => setConfirmation(event.target.value)} /><label htmlFor="reset-totp">Authenticator code</label><input id="reset-totp" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={totp} onChange={event => setTotp(event.target.value.replace(/\D/g, ''))} /><button disabled={pending}>{pending ? 'Updating password…' : 'Update password'}</button></form>}<p className="login-development-note">Local development recovery. The reset email is captured in Mailpit; no external email is sent.</p></div></main>;
}

export function LoginPage() {
  const { signIn, isSessionExpired } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setPending(true); setError('');
    try { await signIn(email, password, totp); }
    catch (failure: any) { setError(failure.message || 'Unable to sign in. Please try again.'); }
    finally { setPending(false); }
  }
  return <div className="login-shell">
    <section className="login-story">
      <a className="login-brand" href="#login" aria-label="Scrooge Global Bank"><BrandSignature /></a>
      <div className="login-story-content"><p className="eyebrow">THE RELATIONSHIP WORKSPACE</p><h1>Relationships,<br />well looked after.</h1>
        <p>A clear view of your clients. A considered next step. One connected workspace for the people behind every relationship.</p>
        <div className="login-mascot-panel"><Mascot name="money" /><p><q>{verifiedQuote.text}</q><small className="quote-speaker">{verifiedQuote.speaker}</small></p></div>
        <div className="login-value"><ShieldCheck size={18} /><span>Staff access protected by multi-factor authentication</span></div>
      </div><div><p className="login-footer"><span className="environment-dot" />LOCAL DEVELOPMENT · SYNTHETIC DATA ONLY</p><AssetAttribution /></div>
    </section>
    <main className="login-form-wrap"><div className="login-form-card">
      <div className="login-lock"><LockKeyhole size={24} /></div><p className="eyebrow">WELCOME BACK</p><h2>Sign in to your workspace</h2>
      <p className="login-description">Use your staff account and the current six-digit code from your authenticator.</p>
      {isSessionExpired && <p className="login-message" role="status">Your session expired. Sign in again to continue.</p>}
      {error && <p className="login-error" role="alert">{error}</p>}
      <form onSubmit={submit}>
        <label htmlFor="staff-email">Staff email</label><input id="staff-email" type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} placeholder="you@staff.scroogebank.internal" />
        <label htmlFor="staff-password">Password</label><div className="login-password-control"><input id="staff-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)} /><button type="button" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>
        <label htmlFor="staff-totp">Authenticator code</label><input id="staff-totp" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoComplete="one-time-code" required value={totp} onChange={event => setTotp(event.target.value.replace(/\D/g, ''))} placeholder="000000" /><span className="login-code-help">Enter the current 6-digit code from your authenticator app.</span>
        <button type="submit" disabled={pending}>{pending ? <Loader2 size={18} className="animate-spin" /> : <ArrowRight size={18} />}<span>{pending ? 'Signing in…' : 'Sign in securely'}</span></button>
      </form>
      <p className="login-trust-note"><ShieldCheck size={16} /><span>Authorized staff only. Your current role and client assignments govern access.</span></p><MotionToggle />
    </div></main>
  </div>;
}
