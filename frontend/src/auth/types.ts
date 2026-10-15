import { AppUser, UserRole } from '../types';
import type { ApiError } from '../api/types';
export interface AuthSession { user: AppUser; expiresAt: number; }
export interface AuthContextType {
  sessionError: ApiError | null;
  retrySession: () => void;
  session: AuthSession | null;
  currentUser: AppUser | null;
  role: UserRole | null;
  isLoading: boolean;
  signIn: (email: string, password: string, totp: string) => Promise<void>;
  signOut: () => Promise<void>;
  isSessionExpired: boolean;
}
