// Amplify handles SRP and challenge transitions, never CRM roles or database authorization.
// Its temporary token store is memory-only. The existing cognito.ts manager owns the final
// access token (memory), refresh token (this tab), refresh timer and revocation.
import { Amplify } from 'aws-amplify';
import { signIn, confirmSignIn, fetchAuthSession, resetPassword, confirmResetPassword } from 'aws-amplify/auth';
import { cognitoUserPoolsTokenProvider } from 'aws-amplify/auth/cognito';

export type SignInStep =
  | { kind: 'TOTP' }
  | { kind: 'SETUP'; secret: string; otpauthUri: string }
  | { kind: 'NEW_PASSWORD' }
  | { kind: 'DONE'; tokens: { access_token: string; refresh_token: string; expires_in: number }; provider?: 'staff' | 'assessment' };

const temporary = new Map<string, string>();
let configured = '';
let provider: 'staff' | 'assessment' = 'staff';
let generation = 0;
let pending: SignInStep['kind'] | null = null;
let busy = false;
let writable = true;

function clearSavedChallenge() {
  // Amplify 6.22 also writes short-lived pending-sign-in metadata separately from
  // its token store. This UI deliberately restarts pending sign-in after reload.
  for (const name of ['username', 'challengeName', 'signInSession', 'expiry']) sessionStorage.removeItem(`CognitoSignInState.${name}`);
}

export function clearCustomChallenge() {
  generation++; pending = null; writable = false; temporary.clear(); clearSavedChallenge();
}

function configure(email = '') {
  provider = import.meta.env.VITE_ASSESSMENT_ENABLED === '1' && ['admin@crm.com', 'agent1@crm.com'].includes(email.trim().toLowerCase()) ? 'assessment' : 'staff';
  const userPoolId = (provider === 'assessment' ? import.meta.env.VITE_ASSESSMENT_USER_POOL_ID : import.meta.env.VITE_COGNITO_USER_POOL_ID) || '';
  const userPoolClientId = (provider === 'assessment' ? import.meta.env.VITE_ASSESSMENT_CLIENT_ID : import.meta.env.VITE_COGNITO_CLIENT_ID) || '';
  if (!/^ap-southeast-1_[A-Za-z0-9]+$/.test(userPoolId) || !/^[a-z0-9]+$/.test(userPoolClientId)) {
    throw new Error('Staff sign-in is not configured. Ask the project operator to check the Cognito build settings.');
  }
  if (provider === 'assessment' && userPoolId === import.meta.env.VITE_COGNITO_USER_POOL_ID) throw new Error('Assessment sign-in requires its separate configured pool.');
  if (configured === userPoolId + ':' + userPoolClientId) return;
  // No identity pool, AWS credentials, client secret, analytics or Amplify hosting.
  Amplify.configure({ Auth: { Cognito: { userPoolId, userPoolClientId } } });
  // Configure first: Amplify.configure otherwise replaces the storage adapter.
  cognitoUserPoolsTokenProvider.setKeyValueStorage({
    async getItem(key) { return temporary.get(key) ?? null; },
    async setItem(key, value) { if (writable) temporary.set(key, value); },
    async removeItem(key) { temporary.delete(key); },
    async clear() { temporary.clear(); },
  });
  configured = userPoolId + ':' + userPoolClientId;
}

async function result(value: Awaited<ReturnType<typeof signIn>>): Promise<SignInStep> {
  const step = value.nextStep;
  if (value.isSignedIn && step.signInStep === 'DONE') {
    if (provider !== 'assessment' && pending !== 'TOTP' && pending !== 'SETUP') throw new Error('This account needs administrator assistance: authenticator verification was not completed.');
    const session = await fetchAuthSession();
    const access = session.tokens?.accessToken;
    // This pinned SDK writes refresh material through its documented custom-storage
    // boundary. Do not reach into private SDK token-provider methods or persistent stores.
    const refresh = [...temporary.entries()].find(([key]) => key.endsWith('.refreshToken'))?.[1];
    if (!access || !refresh || typeof access.payload.exp !== 'number') throw new Error('Sign-in could not be completed. Start again.');
    return { kind: 'DONE', tokens: { access_token: access.toString(), refresh_token: refresh,
      expires_in: Math.max(0, access.payload.exp - Math.floor(Date.now() / 1000)) }, provider };
  }
  if (step.signInStep === 'CONFIRM_SIGN_IN_WITH_TOTP_CODE') return { kind: 'TOTP' };
  if (step.signInStep === 'CONTINUE_SIGN_IN_WITH_TOTP_SETUP') return { kind: 'SETUP',
    secret: step.totpSetupDetails.sharedSecret,
    otpauthUri: step.totpSetupDetails.getSetupUri('Scrooge Global Bank').toString() };
  if (step.signInStep === 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED') {
    if (step.missingAttributes?.length) throw new Error('Your staff profile needs administrator assistance before sign-in.');
    return { kind: 'NEW_PASSWORD' };
  }
  if (step.signInStep === 'RESET_PASSWORD') throw new Error('Reset your password using Help signing in, then start again.');
  throw new Error('This account needs administrator assistance before it can sign in with an authenticator.');
}

async function perform(run: () => ReturnType<typeof signIn>): Promise<SignInStep> {
  if (busy) throw new Error('Wait for the current sign-in request to finish.');
  busy = true; const attempt = generation;
  try {
    const next = await result(await run());
    if (attempt !== generation) throw new Error('This sign-in was cancelled. Start again.');
    pending = next.kind;
    if (next.kind === 'DONE') { pending = null; temporary.clear(); writable = false; }
    return next;
  } catch (error) {
    if (attempt === generation && !['CodeMismatchException', 'EnableSoftwareTokenMFAException', 'InvalidPasswordException', 'PasswordHistoryPolicyViolationException'].includes((error as Error).name)) clearCustomChallenge();
    throw error;
  } finally { clearSavedChallenge(); busy = false; }
}

export async function startCustomSignIn(email: string, password: string) {
  if (busy) throw new Error('Wait for the current sign-in request to finish.');
  clearCustomChallenge(); configure(email); writable = true;
  return perform(() => signIn({ username: email.trim(), password, options: { authFlowType: 'USER_SRP_AUTH' } }));
}

export async function answerCustomChallenge(answer: string) {
  if (!pending || pending === 'DONE') throw new Error('This sign-in expired. Enter your email and password again.');
  return perform(() => confirmSignIn({ challengeResponse: answer }));
}

export function customChallengePending() { return !!pending; }

export async function requestCustomPasswordReset(email: string) {
  clearCustomChallenge(); configure(email);
  if (provider === 'assessment') throw new Error('Contact the project operator to reset this assessment password.');
  try { await resetPassword({ username: email.trim() }); }
  catch (error) {
    if (!['UserNotFoundException', 'InvalidParameterException', 'NotAuthorizedException'].includes((error as Error).name)) throw error;
  }
}

export async function finishCustomPasswordReset(email: string, code: string, password: string) {
  configure();
  await confirmResetPassword({ username: email.trim(), confirmationCode: code, newPassword: password });
}

export function customAuthMessage(error: unknown): string {
  const value = error as Error;
  switch (value.name) {
    case 'NotAuthorizedException': case 'UserNotFoundException': return 'Sign-in was not accepted. Check your details or start again.';
    case 'CodeMismatchException': case 'EnableSoftwareTokenMFAException': return 'That code was not accepted. Enter a current code and try again.';
    case 'ExpiredCodeException': return 'That code expired. Request a new reset code or restart sign-in.';
    case 'TooManyRequestsException': case 'LimitExceededException': case 'TooManyFailedAttemptsException': return 'Too many attempts. Wait a moment before trying again.';
    case 'InvalidPasswordException': case 'PasswordHistoryPolicyViolationException': return 'Choose a new password that meets the staff password policy and has not been used before.';
    case 'UserNotConfirmedException': case 'PasswordResetRequiredException': return 'Your account needs password recovery or administrator assistance.';
    case 'NetworkError': return 'The connection was interrupted. Start sign-in again before retrying.';
    default: return value.message?.startsWith('Staff sign-in is not configured') || value.message?.startsWith('Your staff profile') || value.message?.startsWith('This sign-in') || value.message?.startsWith('This account') || value.message?.startsWith('Reset your password')
      ? value.message : 'Sign-in could not be completed. Check your connection and start again.';
  }
}
