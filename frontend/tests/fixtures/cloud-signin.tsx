/** Actual sign-in UI + actual SRP SDK, with page-memory provider/API responses only.
 * Synthetic JWTs are deliberately unsigned; never usable against Cognito or the CRM.
 * Every unrecognized request is blocked. This file is excluded from production builds.
 */
import React from 'react';
import { createRoot } from 'react-dom/client';
import { AuthProvider, useAuth } from '../../src/auth/AuthContext';
import { CognitoSignInPage } from '../../src/auth/CognitoSignInPage';
import '../../src/index.css';
import '../../src/design-system.css';

const scenario = new URLSearchParams(location.search).get('scenario') || '';
// Remove only this fixture's old synthetic SDK keys left by a deliberately failed test.
for (const key of Object.keys(localStorage)) if (key.startsWith('CognitoIdentityServiceProvider.syntheticclient.')) localStorage.removeItem(key);
const role = new URLSearchParams(location.search).get('role') || 'AGENT';
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/x-amz-json-1.1' } });
const failure = (name: string, status = 400) => json({ __type: name, message: 'Synthetic provider response.' }, status);
const challenge = (name: string) => json({ ChallengeName: name, Session: 'synthetic-session-not-a-real-credential', ChallengeParameters: {
  USER_ID_FOR_SRP: 'staff@example.test', requiredAttributes: '[]', userAttributes: '{"email":"staff@example.test"}', MFAS_CAN_SETUP: '["SOFTWARE_TOKEN_MFA"]',
} });
function tokens() {
  const now = Math.floor(Date.now()/1000);
  const jwt = (type: string) => `${btoa(JSON.stringify({ alg: 'RS256', kid: 'synthetic' }))}.${btoa(JSON.stringify({ sub: 'synthetic-staff', token_use: type,
    iss: 'https://cognito-idp.ap-southeast-1.amazonaws.com/ap-southeast-1_SYNTHETIC', client_id: 'syntheticclient', username: 'staff@example.test', scope: 'aws.cognito.signin.user.admin', iat: now, auth_time: now, exp: now+900 }))}.synthetic`;
  return json({ AuthenticationResult: { AccessToken: jwt('access'), IdToken: jwt('id'), RefreshToken: 'synthetic-refresh-only', ExpiresIn: 900, TokenType: 'Bearer' } });
}
window.fetch = async (input, options) => {
  const url = input instanceof Request ? input.url : String(input);
  const headers = new Headers(input instanceof Request ? input.headers : options?.headers);
  const raw = input instanceof Request ? await input.clone().text() : String(options?.body || '{}');
  const body = JSON.parse(raw || '{}');
  if (url === 'https://cognito-idp.ap-southeast-1.amazonaws.com/' || url === 'https://cognito-idp.ap-southeast-1.amazonaws.com') {
    const operation = headers.get('x-amz-target')?.split('.').at(-1);
    if (operation === 'InitiateAuth') {
      if (body.AuthFlow === 'REFRESH_TOKEN_AUTH') return scenario === 'refresh-failure' ? failure('NotAuthorizedException') : tokens();
      if (body.AuthFlow !== 'USER_SRP_AUTH' || !body.AuthParameters?.SRP_A || body.AuthParameters?.PASSWORD) throw new Error('Fixture requires the real SDK SRP flow.');
      if (scenario === 'wrong-password') return failure('NotAuthorizedException');
      return json({ ChallengeName: 'PASSWORD_VERIFIER', Session: 'synthetic-srp-session', ChallengeParameters: {
        USER_ID_FOR_SRP: 'staff@example.test', SALT: 'c0ffee', SRP_B: '2', SECRET_BLOCK: btoa('synthetic-secret-block'),
      } });
    }
    if (operation === 'AssociateSoftwareToken') return json({ SecretCode: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567', Session: 'synthetic-setup-session' });
    if (operation === 'VerifySoftwareToken') return body.UserCode === '000000' ? failure('CodeMismatchException') : json({ Status: 'SUCCESS', Session: 'synthetic-verified-setup-session' });
    if (operation === 'RespondToAuthChallenge') {
      if (body.ChallengeName === 'PASSWORD_VERIFIER') {
        if (!body.ChallengeResponses?.PASSWORD_CLAIM_SIGNATURE) throw new Error('Fixture requires the SDK SRP proof.');
        if (scenario === 'no-mfa') return tokens();
        return challenge(scenario === 'setup' ? 'MFA_SETUP' : scenario === 'new-password' ? 'NEW_PASSWORD_REQUIRED' : 'SOFTWARE_TOKEN_MFA');
      }
      if (body.ChallengeName === 'NEW_PASSWORD_REQUIRED') return challenge('SOFTWARE_TOKEN_MFA');
      if (scenario === 'expired') return failure('NotAuthorizedException');
      if (body.ChallengeResponses?.SOFTWARE_TOKEN_MFA_CODE === '000000') return failure('CodeMismatchException');
      return tokens();
    }
    if (operation === 'ForgotPassword') return json({ CodeDeliveryDetails: { DeliveryMedium: 'EMAIL', Destination: 's***@example.test' } });
    if (operation === 'ConfirmForgotPassword') return body.ConfirmationCode === '000000' ? failure('CodeMismatchException') : json({});
    if (operation === 'RevokeToken') return json({});
    throw new Error('Fixture blocked an unexpected Cognito operation.');
  }
  if (url.startsWith('/api/v1/auth/')) {
    if (url.endsWith('/session')) return scenario === 'disabled' ? json({ detail: { code: 'STAFF_INACTIVE', message: 'Synthetic inactive staff.' } }, 403)
      : json({ user: { id: 'synthetic-staff', name: 'Synthetic staff', email: 'staff@example.test', role, status: 'ACTIVE' }, serverTime: Date.now(), authenticatedAt: Date.now(), expiresAt: Date.now()+900000, idleExpiresAt: Date.now()+900000, absoluteExpiresAt: Date.now()+3600000 });
    if (url.endsWith('/logout')) return json({});
  }
  throw new Error('Fixture blocked an unexpected destination.');
};
function Preview() {
  const { session } = useAuth();
  return session ? <main style={{ padding: 32 }}><h1>Synthetic {session.user.role} workspace</h1><p>Authentication completed through the real UI and SDK with isolated synthetic responses. No AWS request was sent.</p></main> : <CognitoSignInPage />;
}
createRoot(document.getElementById('root')!).render(<AuthProvider><Preview /></AuthProvider>);
