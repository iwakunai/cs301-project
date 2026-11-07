import { AppUser, UserRole } from '../types';
import type { ApiError } from '../api/types';
export interface AuthSession {
  user: AppUser;
  expiresAt: number;
  idleExpiresAt?: number;
  absoluteExpiresAt?: number;
  serverTime?: number;
  authenticatedAt?: number;
  capabilities?: { demoTools?: boolean; emailIntake?: { enabled: boolean; address?: string } };
  environment?: { syntheticDataOnly?: boolean };
}
export interface LoginChallenge {
  nextStep: 'TOTP' | 'SETUP';
  expiresAt: number;
  serverTime: number;
  maskedEmail: string;
  methods: Array<'TOTP' | 'RECOVERY_CODE'>;
}
export interface SecuritySession {
  id: string;
  createdAt: number;
  expiresAt: number;
  idleExpiresAt: number;
  current: boolean;
}
export interface AuthContextType {
  sessionError: ApiError | null;
  retrySession: () => void;
  session: AuthSession | null;
  currentUser: AppUser | null;
  role: UserRole | null;
  isLoading: boolean;
  signIn: (email: string, password: string, totp: string) => Promise<void>;
  acceptSession: (value: AuthSession, navigate?: boolean) => void;
  refreshSession: () => Promise<AuthSession>;
  staySignedIn: () => Promise<void>;
  idleWarning: boolean;
  signOut: () => Promise<void>;
  isSessionExpired: boolean;
}
