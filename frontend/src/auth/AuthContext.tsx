import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { AuthSession, AuthContextType } from './types';
import { authApi } from '../api/httpClient';
import type { ApiError } from '../api/types';
import * as cognito from './cognito';
const AuthContext = createContext<AuthContextType | undefined>(undefined);
export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSessionExpired, setIsSessionExpired] = useState(false);
  const [sessionError, setSessionError] = useState<ApiError | null>(null);
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [idleWarning, setIdleWarning] = useState(false);
  const clock = useRef({ server: Date.now(), monotonic: performance.now() });
  const channel = useRef<BroadcastChannel | null>(null);
  const lastHeartbeat = useRef(performance.now());
  const lifecycle = useRef(0);
  const acceptSession = useCallback((value: AuthSession, navigate = false) => {
    clock.current = { server: value.serverTime ?? Date.now(), monotonic: performance.now() };
    setSession(value); setIsSessionExpired(false); setSessionError(null); setIdleWarning(false);
    if (navigate) { lifecycle.current++; channel.current?.postMessage('session-changed'); window.location.hash = value.user.role === 'AGENT' ? '#dashboard' : '#staff'; }
  }, []);
  const expire = useCallback((broadcast = true) => {
    lifecycle.current++;
    if (cognito.cognitoMode) cognito.clearTokens();
    setSession(null); setIdleWarning(false); setIsSessionExpired(true);
    if (broadcast) channel.current?.postMessage('signed-out');
  }, []);
  const refreshSession = useCallback(async () => {
    const epoch = lifecycle.current;
    try { const value = await authApi.session(); if (epoch === lifecycle.current) acceptSession(value); return value; }
    catch (error) { if (epoch === lifecycle.current && [401, 403].includes((error as ApiError).status)) expire(); throw error; }
  }, [acceptSession, expire]);
  useEffect(() => {
    const connection = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('crm-auth-lifecycle') : null;
    channel.current = connection;
    if (connection) connection.onmessage = event => { if (event.data === 'signed-out' || event.data === 'session-changed') expire(false); };
    const onExpired = () => expire();
    // Cognito: recent sign-in required (staff changes). Confirm first: the managed login replaces this page.
    const onReauth = () => {
      if (window.confirm('For security, sign in again to confirm this change. Unsaved input on this page will be lost. Continue?')) {
        void cognito.login({ prompt: 'login', returnHash: window.location.hash });
      }
    };
    window.addEventListener('crm-session-expired', onExpired);
    window.addEventListener('crm-reauth-required', onReauth);
    return () => { connection?.close(); window.removeEventListener('crm-session-expired', onExpired); window.removeEventListener('crm-reauth-required', onReauth); };
  }, [expire]);
  useEffect(() => {
    let active = true;
    const epoch = lifecycle.current;
    setIsLoading(true); setSessionError(null);
    // Cognito: the callback page signs in; without a refresh token there is nothing to resume.
    if (cognito.cognitoMode && (cognito.isCallback() || (!cognito.currentAccessToken() && !cognito.hasRefreshToken()))) {
      setIsLoading(false);
      return () => { active = false; };
    }
    authApi.session().then(value => { if (active && epoch === lifecycle.current) acceptSession(value); }).catch((error: ApiError) => {
      if (active && (!error.status || error.status >= 500)) setSessionError(error);
    }).finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [sessionAttempt, acceptSession]);
  const staySignedIn = useCallback(async () => {
    const epoch = lifecycle.current;
    try { const value = await authApi.activity(); if (epoch === lifecycle.current) acceptSession(value); }
    catch (error) { if (epoch === lifecycle.current && [401, 403].includes((error as ApiError).status)) expire(); throw error; }
  }, [acceptSession, expire]);
  useEffect(() => {
    if (!session) return;
    let activityPending = false;
    const tick = () => {
      const now = clock.current.server + performance.now() - clock.current.monotonic;
      const idle = session.idleExpiresAt ?? session.expiresAt;
      const absolute = session.absoluteExpiresAt ?? session.expiresAt;
      if (now >= Math.min(idle, absolute)) { expire(); return; }
      setIdleWarning(Math.min(idle, absolute) - now <= 120000);
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    const heartbeat = (event: Event) => {
      if (!event.isTrusted || document.visibilityState !== 'visible' || activityPending || performance.now() - lastHeartbeat.current < 60000) return;
      activityPending = true; lastHeartbeat.current = performance.now();
      staySignedIn().catch(() => { /* The next read or expiry timer still enforces the session deadline. */ }).finally(() => { activityPending = false; });
    };
    const check = () => { if (document.visibilityState === 'visible') refreshSession().catch(() => {}); };
    const poll = window.setInterval(check, 60000);
    document.addEventListener('visibilitychange', check);
    window.addEventListener('focus', check);
    const events = ['pointerdown', 'keydown', 'touchstart'];
    events.forEach(event => window.addEventListener(event, heartbeat, { passive: true }));
    return () => { clearInterval(timer); clearInterval(poll); document.removeEventListener('visibilitychange', check); window.removeEventListener('focus', check); events.forEach(event => window.removeEventListener(event, heartbeat)); };
  }, [session, expire, refreshSession, staySignedIn]);
  const signIn = async (email: string, password: string, totp: string) => acceptSession(await authApi.login(email, password, totp), true);
  const signOut = async () => {
    if (cognito.cognitoMode) {
      // Revoke the CRM session row, then the refresh token, then end the managed-login session.
      try { await authApi.logout(); } catch { /* the Cognito logout below still ends the sign-in */ }
      lifecycle.current++; channel.current?.postMessage('signed-out');
      await cognito.logout(); // revokes the refresh token before clearing it, then leaves the page
      return;
    }
    await authApi.logout(); expire(); setIsSessionExpired(false); window.location.hash = '#login';
  };
  return <AuthContext.Provider value={{ session, currentUser: session?.user || null, role: session?.user.role || null,
    isLoading, signIn, signOut, acceptSession, refreshSession, staySignedIn, idleWarning, isSessionExpired, sessionError, retrySession: () => setSessionAttempt(value => value + 1) }}>{children}</AuthContext.Provider>;
};
export const useAuth = (): AuthContextType => {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used within an AuthProvider');
  return value;
};
