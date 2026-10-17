import React, { createContext, useContext, useState, useEffect } from 'react';
import { AuthSession, AuthContextType } from './types';
import { authApi } from '../api/httpClient';
import type { ApiError } from '../api/types';
const AuthContext = createContext<AuthContextType | undefined>(undefined);
export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSessionExpired, setIsSessionExpired] = useState(false);
  const [sessionError, setSessionError] = useState<ApiError | null>(null);
  const [sessionAttempt, setSessionAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setIsLoading(true); setSessionError(null);
    authApi.session().then(value => { if (active) setSession(value); }).catch((error: ApiError) => { if (active && (!error.status || error.status >= 500)) setSessionError(error); }).finally(() => { if (active) setIsLoading(false); });
    const expire = () => { setSession(null); setIsSessionExpired(true); };
    window.addEventListener('crm-session-expired', expire);
    return () => { active = false; window.removeEventListener('crm-session-expired', expire); };
  }, [sessionAttempt]);
  useEffect(() => {
    if (!session) return;
    const timeout = setTimeout(() => { setSession(null); setIsSessionExpired(true); }, Math.max(0, session.expiresAt - Date.now()));
    return () => clearTimeout(timeout);
  }, [session]);
  const signIn = async (email: string, password: string, totp: string) => {
    const value = await authApi.login(email, password, totp);
    setSession(value); setIsSessionExpired(false);
    window.location.hash = value.user.role === 'AGENT' ? '#dashboard' : '#staff';
  };
  const signOut = async () => {
    await authApi.logout();
    setSession(null); window.location.hash = '#login';
  };
  return <AuthContext.Provider value={{ session, currentUser: session?.user || null, role: session?.user.role || null,
    isLoading, signIn, signOut, isSessionExpired, sessionError, retrySession: () => setSessionAttempt(value => value + 1) }}>{children}</AuthContext.Provider>;
};
export const useAuth = (): AuthContextType => {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used within an AuthProvider');
  return value;
};
