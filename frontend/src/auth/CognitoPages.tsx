// Cognito-mode (VITE_AUTH_MODE=cognito) sign-in, callback and security views.
// Custom sign-in reuses the local design; hosted OAuth is an operator-selectable rollback.
// Signed-in self-service lives in CloudSecurityPage;
// the local LoginPage and local credential store remain excluded from cloud builds.
import { useEffect, useRef, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { AuthShell as Shell } from './AuthShell';
import { CognitoSignInPage } from './CognitoSignInPage';
import { authApi } from '../api/httpClient';
import { useAuth } from './AuthContext';
import { completeCallback, finishCallback, login, takeReauthenticationReturn, customSignInMode } from './cognito';
import { CloudSecurityPage } from './CloudSecurityPage';

export function CognitoLoginPage() {
  return customSignInMode ? <CognitoSignInPage /> : <HostedLoginPage />;
}

function HostedLoginPage() {
  const { isSessionExpired } = useAuth();
  const [pending, setPending] = useState(false);
  useEffect(() => {
    const returnHash = takeReauthenticationReturn();
    if (returnHash) { setPending(true); void login({ returnHash }); }
  }, []);
  return <Shell>
    <p className="eyebrow">WELCOME BACK</p>
    <h2>Sign in to the CRM</h2>
    <p className="login-description">{isSessionExpired ? 'Your session ended. Sign in again to continue.' : 'You will continue to the staff sign-in page for your password and authenticator code.'}</p>
    <button disabled={pending} onClick={() => { setPending(true); void login({ ...(isSessionExpired ? { prompt: 'login' as const } : {}), returnHash: window.location.hash }); }}>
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
      <button onClick={() => { void login({ prompt: 'login' }); }}>Start sign-in again<ArrowRight size={18} /></button></>
      : <p role="status" className="login-description">Completing your sign-in…</p>}
  </Shell>;
}

export function CognitoSecurityPage() {
  return <CloudSecurityPage />;
}
