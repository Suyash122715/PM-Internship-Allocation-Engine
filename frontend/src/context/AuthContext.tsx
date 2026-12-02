import React, { createContext, useCallback, useContext, useMemo, useState } from 'react';
import type { AuthSession } from '../types/api';
import { clearTrackedRunIds } from '../utils/runHistory';

const SESSION_STORAGE_KEY = 'pmis_admin_session';

interface AuthContextValue {
  session: AuthSession | null;
  sessionExpiredMessage: string | null;
  signIn: (nextSession: AuthSession) => void;
  signOut: () => void;
  markSessionExpired: (message?: string) => void;
  clearExpiredMessage: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function loadStoredSession(): AuthSession | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    if (parsed && parsed.role && parsed.credential && parsed.method) {
      return parsed;
    }
  } catch {
    // Ignore storage read/parse errors
  }
  return null;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(() => loadStoredSession());
  const [sessionExpiredMessage, setSessionExpiredMessage] = useState<string | null>(null);

  const signIn = useCallback((nextSession: AuthSession) => {
    setSession((prev) => {
      if (
        !prev ||
        prev.userId !== nextSession.userId ||
        prev.role !== nextSession.role ||
        prev.organizationId !== nextSession.organizationId
      ) {
        clearTrackedRunIds();
      }
      return nextSession;
    });
    setSessionExpiredMessage(null);
    try {
      window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(nextSession));
    } catch {
      // Ignore storage quota errors
    }
  }, []);

  const signOut = useCallback(() => {
    clearTrackedRunIds();
    setSession(null);
    setSessionExpiredMessage(null);
    try {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
    } catch {
      // Ignore
    }
  }, []);

  const markSessionExpired = useCallback((message?: string) => {
    clearTrackedRunIds();
    setSession(null);
    setSessionExpiredMessage(
      message || 'Your session credentials were rejected or expired (HTTP 401). Please sign in again.',
    );
    try {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
    } catch {
      // Ignore
    }
  }, []);

  const clearExpiredMessage = useCallback(() => {
    setSessionExpiredMessage(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      sessionExpiredMessage,
      signIn,
      signOut,
      markSessionExpired,
      clearExpiredMessage,
    }),
    [session, sessionExpiredMessage, signIn, signOut, markSessionExpired, clearExpiredMessage],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
