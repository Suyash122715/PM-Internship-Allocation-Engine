import { describe, expect, it } from 'vitest';
import { ApiClientError, PmisApiClient } from '../api/client';
import type { AuthSession } from '../types/api';
import { buildSyntheticDemoSubmitPayload } from '../utils/syntheticDemo';

const nodeEnv = (
  globalThis as { process?: { env?: Record<string, string | undefined> } }
).process?.env;
const LIVE_URL = nodeEnv?.PMIS_LIVE_API_URL;

describe.runIf(Boolean(LIVE_URL))('Frontend <-> Live FastAPI Backend Integration', () => {
  const client = new PmisApiClient({ baseUrl: LIVE_URL });
  const adminSession: AuthSession = {
    method: 'api_key',
    role: 'SCHEME_ADMIN',
    userId: 'admin-service',
    credential: nodeEnv?.PMIS_TEST_API_KEY || 'test-admin-key',
  };

  it('verifies /health, /ready, 401 rejection, 202 submission + idempotency, and run status against live FastAPI', async () => {
    const health = await client.getHealth();
    expect(health.status).toBe('HEALTHY');
    expect(health.database_connected).toBe(true);

    const ready = await client.getReadiness();
    expect(ready.ready).toBe(true);
    expect(ready.components.database.schema_ok).toBe(true);

    const invalidSession: AuthSession = {
      method: 'api_key',
      role: 'SCHEME_ADMIN',
      userId: 'bad',
      credential: 'invalid-secret-xyz',
    };
    await expect(client.getRunStatus('nonexistent-id', invalidSession)).rejects.toThrow(ApiClientError);

    const idemKey = `live-fe-test-${Date.now()}`;
    const payload = buildSyntheticDemoSubmitPayload();
    const sub1 = await client.submitAllocationRun(payload, adminSession, idemKey);
    expect(sub1.run_id).toBeTruthy();
    expect(sub1.status).toBe('PENDING');

    // Duplicate submission with same Idempotency-Key returns same run_id
    const sub2 = await client.submitAllocationRun(payload, adminSession, idemKey);
    expect(sub2.run_id).toBe(sub1.run_id);

    const status = await client.getRunStatus(sub1.run_id, adminSession);
    expect(status.run_id).toBe(sub1.run_id);
  });
});
