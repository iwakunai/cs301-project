// Cognito managed login with authorization code + PKCE (VITE_AUTH_MODE=cognito builds only).
// Public build-time values only: VITE_COGNITO_DOMAIN (https://<prefix>.auth.<region>.amazoncognito.com)
// and VITE_COGNITO_CLIENT_ID. The API stays same-origin (/api/v1 through CloudFront): no CORS.
//
// The access token lives in memory only. The refresh token is kept in sessionStorage (this tab only)
// so a reload does not force a new sign-in: a deliberate trade-off, bounded by the 1-hour refresh
// lifetime and revoked on sign-out. Mutations are never retried automatically.

export const cognitoMode = import.meta.env.VITE_AUTH_MODE === 'cognito';

const domain = (import.meta.env.VITE_COGNITO_DOMAIN || '').replace(/\/$/, '');
const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID || '';
const PKCE_KEY = 'crm.cognito.pkce';
const REFRESH_KEY = 'crm.cognito.refresh';
const REAUTH_KEY = 'crm.cognito.reauthenticate';
const redirectUri = () => `${location.origin}/auth/callback`;
const logoutUri = () => `${location.origin}/`;

let accessToken: string | null = null;
let accessExpiresAt = 0;
let refreshTimer: number | undefined;
let refreshing: Promise<boolean> | null = null;
let tokenGeneration = 0;

const base64url = (bytes: ArrayBuffer | Uint8Array) => btoa(String.fromCharCode(...new Uint8Array(bytes)))
  .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const random = (size = 32) => base64url(crypto.getRandomValues(new Uint8Array(size)));

interface TokenResponse { access_token: string; refresh_token?: string; expires_in: number }

function store(tokens: TokenResponse) {
  accessToken = tokens.access_token;
  accessExpiresAt = Date.now() + tokens.expires_in * 1000;
  if (tokens.refresh_token) sessionStorage.setItem(REFRESH_KEY, tokens.refresh_token);
  window.clearTimeout(refreshTimer);
  // Refresh about a minute before the 15-minute access token expires.
  refreshTimer = window.setTimeout(() => { void refresh(); }, Math.max(5000, tokens.expires_in * 1000 - 60000));
}

export function clearTokens() {
  tokenGeneration++;
  accessToken = null; accessExpiresAt = 0;
  window.clearTimeout(refreshTimer);
  sessionStorage.removeItem(REFRESH_KEY);
}

export const currentAccessToken = () => (accessToken && Date.now() < accessExpiresAt ? accessToken : null);
export const hasRefreshToken = () => !!sessionStorage.getItem(REFRESH_KEY);

async function tokenRequest(body: Record<string, string>): Promise<TokenResponse> {
  const response = await fetch(`${domain}/oauth2/token`, {
    method: 'POST', cache: 'no-store', credentials: 'omit', signal: AbortSignal.timeout(15000),
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_id: clientId, ...body }),
  });
  if (!response.ok) throw new Error('Sign-in could not be completed.');
  return response.json();
}

export async function login(options: { prompt?: 'login'; returnHash?: string } = {}) {
  if (options.prompt === 'login') {
    // Classic hosted UI ignores prompt=login. End its cookie session first, then
    // start a NEW PKCE exchange on return; /logout does not document PKCE parameters.
    sessionStorage.setItem(REAUTH_KEY, options.returnHash || '#security');
    const token = currentAccessToken();
    if (token) {
      try {
        await fetch(`${import.meta.env.VITE_API_BASE_URL || '/api/v1'}/auth/logout`, {
          method: 'POST', credentials: 'omit', cache: 'no-store', signal: AbortSignal.timeout(10000),
          headers: { Authorization: `Bearer ${token}` },
        });
      } catch { /* Still revoke the refresh token and end the Cognito cookie below. */ }
    }
    await logout();
    return;
  }
  const verifier = random(48);
  const challenge = base64url(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier)));
  const state = random(24);
  sessionStorage.setItem(PKCE_KEY, JSON.stringify({ verifier, state, returnHash: options.returnHash || '' }));
  const params = new URLSearchParams({
    response_type: 'code', client_id: clientId, redirect_uri: redirectUri(), scope: 'openid email profile aws.cognito.signin.user.admin',
    code_challenge_method: 'S256', code_challenge: challenge, state,
    ...(options.prompt ? { prompt: options.prompt } : {}),
  });
  location.assign(`${domain}/oauth2/authorize?${params}`);
}

export function takeReauthenticationReturn(): string | null {
  const value = sessionStorage.getItem(REAUTH_KEY);
  sessionStorage.removeItem(REAUTH_KEY);
  return value?.startsWith('#') ? value : null;
}

// Snapshot at load: completeCallback() clears the URL immediately, but the callback view must stay
// mounted (to show success or an error) until sign-in has fully finished.
let callbackPending = cognitoMode && location.pathname === '/auth/callback';
export const isCallback = () => callbackPending;
export const finishCallback = () => { callbackPending = false; };

// Returns the hash route to resume, after exchanging the one-time code.
export async function completeCallback(): Promise<string> {
  const params = new URLSearchParams(location.search);
  const saved = JSON.parse(sessionStorage.getItem(PKCE_KEY) || 'null') as { verifier: string; state: string; returnHash: string } | null;
  sessionStorage.removeItem(PKCE_KEY);
  // Never leave the code in the address bar or history.
  history.replaceState(null, '', '/');
  if (params.get('error') || !saved || !params.get('code') || params.get('state') !== saved.state) {
    throw new Error('This sign-in link is invalid or expired. Start sign-in again.');
  }
  store(await tokenRequest({ grant_type: 'authorization_code', code: params.get('code')!, redirect_uri: redirectUri(), code_verifier: saved.verifier }));
  return saved.returnHash;
}

export function refresh(): Promise<boolean> {
  const token = sessionStorage.getItem(REFRESH_KEY);
  if (!token) return Promise.resolve(false);
  const generation = tokenGeneration;
  refreshing ??= tokenRequest({ grant_type: 'refresh_token', refresh_token: token })
    .then(tokens => { if (generation !== tokenGeneration) return false; store(tokens); return true; })
    .catch(() => { clearTokens(); window.dispatchEvent(new Event('crm-session-expired')); return false; })
    .finally(() => { refreshing = null; });
  return refreshing;
}

export async function logout() {
  const token = sessionStorage.getItem(REFRESH_KEY);
  clearTokens();
  if (token) {
    try {
      await fetch(`${domain}/oauth2/revoke`, { method: 'POST', credentials: 'omit', signal: AbortSignal.timeout(10000),
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams({ token, client_id: clientId }) });
    } catch { /* The refresh token still expires within the hour; the CRM session is already revoked. */ }
  }
  location.assign(`${domain}/logout?${new URLSearchParams({ client_id: clientId, logout_uri: logoutUri() })}`);
}
