import type { AuthSession } from '../types/api';

const RUN_HISTORY_PREFIX = 'pmis_tracked_run_ids';
const LEGACY_RUN_HISTORY_KEY = 'pmis_tracked_run_ids';
const MAX_TRACKED_RUNS = 25;

export type RunHistoryScope = Pick<AuthSession, 'role' | 'userId' | 'organizationId'> | null | undefined;

export function buildRunHistoryKey(scope: RunHistoryScope): string | null {
  if (!scope || !scope.role || !scope.userId) {
    return null;
  }
  const orgPart = scope.organizationId ? `:${scope.organizationId}` : '';
  return `${RUN_HISTORY_PREFIX}:${scope.role}:${scope.userId}${orgPart}`;
}

export function getTrackedRunIds(scope: RunHistoryScope): string[] {
  const key = buildRunHistoryKey(scope);
  if (!key) return [];
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return parsed.filter((item): item is string => typeof item === 'string' && item.trim().length > 0);
    }
  } catch {
    // Ignore storage errors
  }
  return [];
}

export function addTrackedRunId(runId: string, scope: RunHistoryScope): string[] {
  const key = buildRunHistoryKey(scope);
  if (!key) return [];
  const trimmed = runId.trim();
  if (!trimmed) return getTrackedRunIds(scope);
  const existing = getTrackedRunIds(scope).filter((id) => id !== trimmed);
  const next = [trimmed, ...existing].slice(0, MAX_TRACKED_RUNS);
  try {
    window.sessionStorage.setItem(key, JSON.stringify(next));
  } catch {
    // Ignore
  }
  return next;
}

export function clearTrackedRunIds(scope?: RunHistoryScope): void {
  try {
    window.localStorage.removeItem(LEGACY_RUN_HISTORY_KEY);
    if (scope) {
      const key = buildRunHistoryKey(scope);
      if (key) {
        window.sessionStorage.removeItem(key);
      }
      return;
    }
    const keysToRemove: string[] = [];
    for (let i = 0; i < window.sessionStorage.length; i += 1) {
      const k = window.sessionStorage.key(i);
      if (k && k.startsWith(RUN_HISTORY_PREFIX)) {
        keysToRemove.push(k);
      }
    }
    for (const k of keysToRemove) {
      window.sessionStorage.removeItem(k);
    }
  } catch {
    // Ignore
  }
}
