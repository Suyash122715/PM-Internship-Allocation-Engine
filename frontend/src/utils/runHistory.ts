const RUN_HISTORY_KEY = 'pmis_tracked_run_ids';
const MAX_TRACKED_RUNS = 25;

export function getTrackedRunIds(): string[] {
  try {
    const raw = window.localStorage.getItem(RUN_HISTORY_KEY);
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

export function addTrackedRunId(runId: string): string[] {
  const trimmed = runId.trim();
  if (!trimmed) return getTrackedRunIds();
  const existing = getTrackedRunIds().filter((id) => id !== trimmed);
  const next = [trimmed, ...existing].slice(0, MAX_TRACKED_RUNS);
  try {
    window.localStorage.setItem(RUN_HISTORY_KEY, JSON.stringify(next));
  } catch {
    // Ignore
  }
  return next;
}

export function clearTrackedRunIds(): void {
  try {
    window.localStorage.removeItem(RUN_HISTORY_KEY);
  } catch {
    // Ignore
  }
}
