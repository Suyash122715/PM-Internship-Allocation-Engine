import { describe, expect, it } from 'vitest';
import { ApiClientError, PmisApiClient } from '../api/client';
import type { AuthSession } from '../types/api';
import { buildSyntheticDemoSubmitPayload } from '../utils/syntheticDemo';

const nodeEnv = (
  globalThis as { process?: { env?: Record<string, string | undefined> } }
).process?.env;
const LIVE_URL = nodeEnv?.PMIS_LIVE_API_URL;

async function expectHttpStatus(promise: Promise<unknown>, expectedStatus: number) {
  try {
    await promise;
    throw new Error(`Expected HTTP ${expectedStatus} error, but call succeeded.`);
  } catch (err) {
    expect(err).toBeInstanceOf(ApiClientError);
    expect((err as ApiClientError).status).toBe(expectedStatus);
  }
}

describe.runIf(Boolean(LIVE_URL))('Frontend <-> Live FastAPI + Worker Full-Stack Integration', () => {
  const client = new PmisApiClient({ baseUrl: LIVE_URL });
  const adminSession: AuthSession = {
    method: 'api_key',
    role: 'SCHEME_ADMIN',
    userId: 'admin-service',
    credential: nodeEnv?.PMIS_TEST_API_KEY || 'test-admin-key',
  };

  it('executes full-stack workflow, Student/Company CRUD, and role isolation across all 4 roles', async () => {
    // 1. Health & Readiness
    const health = await client.getHealth();
    expect(health.status).toBe('HEALTHY');
    const ready = await client.getReadiness();
    expect(ready.ready).toBe(true);

    // 2. Unauthorized / Forged token rejection (401)
    const invalidSession: AuthSession = {
      method: 'api_key',
      role: 'SCHEME_ADMIN',
      userId: 'bad',
      credential: 'invalid-secret-xyz',
    };
    await expectHttpStatus(client.whoami(invalidSession), 401);

    const unsignedSession: AuthSession = {
      method: 'bearer_jwt',
      role: 'SCHEME_ADMIN',
      userId: 'attacker',
      credential: 'SCHEME_ADMIN:attacker',
    };
    await expectHttpStatus(client.whoami(unsignedSession), 401);

    // 3. Admin logs in via /api/v1/auth/me
    const me = await client.whoami(adminSession);
    expect(me.role).toBe('SCHEME_ADMIN');

    // 4. Admin submits synthetic allocation run with Idempotency-Key + duplicate submission check
    const idemKey = `live-fe-test-${Date.now()}`;
    const payload = buildSyntheticDemoSubmitPayload();
    const sub1 = await client.submitAllocationRun(payload, adminSession, idemKey);
    expect(sub1.run_id).toBeTruthy();
    expect(sub1.status).toBe('PENDING');

    const sub2 = await client.submitAllocationRun(payload, adminSession, idemKey);
    expect(sub2.run_id).toBe(sub1.run_id);

    // 5. Wait for background worker to process the run to COMPLETED
    let finalStatus = 'PENDING';
    for (let i = 0; i < 60; i += 1) {
      const st = await client.getRunStatus(sub1.run_id, adminSession);
      finalStatus = st.status;
      if (finalStatus === 'COMPLETED' || finalStatus === 'FAILED') {
        break;
      }
      await new Promise((r) => setTimeout(r, 500));
    }
    expect(finalStatus).toBe('COMPLETED');

    // 6. Admin retrieves committed results and validation report
    const results = await client.getRunResults(sub1.run_id, adminSession);
    expect(results.matched_candidates).toBe(3);
    expect(results.results.length).toBe(3);

    const val = await client.getRunValidation(sub1.run_id, adminSession);
    expect(val.is_valid).toBe(true);
    expect(val.is_quota_compliant).toBe(true);
    expect(val.statutory_reservation_scope).toMatch(/Horizontal reservations .* deferred/i);

    // 7. Issue scoped JWTs for APPLICANT, EMPLOYER (Tech + Ops), and SYSTEM_AUDITOR
    const issuedApplicant = await client.issueToken(
      { user_id: 'DEMO-SYNTHETIC-CAND-001', role: 'APPLICANT' },
      adminSession,
    );
    const applicantSession: AuthSession = {
      method: 'bearer_jwt',
      role: issuedApplicant.role,
      userId: issuedApplicant.user_id,
      credential: issuedApplicant.access_token,
    };

    const issuedEmployer = await client.issueToken(
      {
        user_id: 'employer-tech-01',
        role: 'EMPLOYER',
        organization_id: 'DEMO-SYNTHETIC-INT-TECH',
      },
      adminSession,
    );
    const employerSession: AuthSession = {
      method: 'bearer_jwt',
      role: issuedEmployer.role,
      userId: issuedEmployer.user_id,
      organizationId: issuedEmployer.organization_id ?? undefined,
      credential: issuedEmployer.access_token,
    };

    const issuedEmployerOps = await client.issueToken(
      {
        user_id: 'employer-ops-01',
        role: 'EMPLOYER',
        organization_id: 'DEMO-SYNTHETIC-INT-OPS',
      },
      adminSession,
    );
    const employerOpsSession: AuthSession = {
      method: 'bearer_jwt',
      role: issuedEmployerOps.role,
      userId: issuedEmployerOps.user_id,
      organizationId: issuedEmployerOps.organization_id ?? undefined,
      credential: issuedEmployerOps.access_token,
    };

    // 8. Live Company CRUD + cross-tenant isolation
    const listingId = `INT-LIVE-${Date.now()}`;
    const createdListing = await client.createCompanyInternship(
      {
        internship_id: listingId,
        organization_name: 'Demo Synthetic Tech Corp',
        title: 'Live E2E Python Trainee',
        description: 'Created during live E2E integration test',
        min_education_tier: 'Graduate_Technical',
        total_openings: 3,
        work_location_district: 'Pune',
        work_location_state: 'Maharashtra',
        is_remote: false,
        required_skills: ['Python', 'SQL'],
        social_category_quotas: { GEN: 2, SC: 1 },
        monthly_stipend_inr: 6000,
        duration_months: 6,
        is_active: true,
      },
      employerSession,
    );
    expect(createdListing.organization_id).toBe('DEMO-SYNTHETIC-INT-TECH');

    const ownList = await client.listCompanyInternships(employerSession);
    expect(ownList.internships.some((i) => i.internship_id === listingId)).toBe(true);

    // Other organization cannot update or list Tech Corp's internship
    const opsList = await client.listCompanyInternships(employerOpsSession);
    expect(opsList.internships.some((i) => i.internship_id === listingId)).toBe(false);
    await expectHttpStatus(
      client.updateCompanyInternship(listingId, { title: 'Tampered' }, employerOpsSession),
      403,
    );

    const updatedListing = await client.updateCompanyInternship(
      listingId,
      { total_openings: 4 },
      employerSession,
    );
    expect(updatedListing.total_openings).toBe(4);

    // 9. Live Student profile, catalog, statutory eligibility, preferences + role isolation
    const savedProfile = await client.upsertStudentProfile(
      {
        full_name: 'Demo Synthetic Student 001',
        age: 22,
        annual_family_income_inr: 250000,
        govt_job_family_member: false,
        prior_nats_naps: false,
        active_govt_skill_training: false,
        highest_education_level: 'Graduate_Technical',
        institution_type: 'Normal',
        degree_name: 'B.Tech Computer Science',
        social_category: 'GEN',
        home_state: 'Maharashtra',
        home_district: 'Pune',
        willing_to_relocate: true,
        primary_skills: ['Python', 'SQL'],
        experience_months: 0,
        gpa_or_percentage: 76.0,
      },
      applicantSession,
    );
    expect(savedProfile.statutory_eligible).toBe(true);

    const catalog = await client.getStudentCatalog(applicantSession, { eligibleOnly: true });
    expect(catalog.profile_complete).toBe(true);
    expect(catalog.internships.some((i) => i.internship_id === listingId && i.is_eligible === true)).toBe(true);

    const eligCheck = await client.checkStudentEligibility(listingId, applicantSession);
    expect(eligCheck.is_eligible).toBe(true);

    const savedPrefs = await client.saveStudentPreferences(
      [{ internship_id: listingId, preference_rank: 1 }],
      applicantSession,
    );
    expect(savedPrefs.preferences.length).toBe(1);
    expect(savedPrefs.preferences[0].internship_id).toBe(listingId);

    // Role separation on portal endpoints
    await expectHttpStatus(client.getStudentProfile(employerSession), 403);
    await expectHttpStatus(client.listCompanyInternships(applicantSession), 403);

    // 10. Allocation outcome & cross-role authorization checks
    const exp = await client.getCandidateExplanation(
      sub1.run_id,
      'DEMO-SYNTHETIC-CAND-001',
      applicantSession,
    );
    expect(exp.is_matched).toBe(true);
    expect(exp.assigned_internship_id).toBe('DEMO-SYNTHETIC-INT-TECH');

    await expectHttpStatus(
      client.getCandidateExplanation(sub1.run_id, 'DEMO-SYNTHETIC-CAND-002', applicantSession),
      403,
    );
    await expectHttpStatus(client.getRunResults(sub1.run_id, applicantSession), 403);
    await expectHttpStatus(client.getRunValidation(sub1.run_id, applicantSession), 403);
    await expectHttpStatus(
      client.submitAllocationRun(payload, applicantSession, `app-forbidden-${Date.now()}`),
      403,
    );

    // Employer gets ONLY its own organization's allocated candidates
    const empResults = await client.getRunResults(sub1.run_id, employerSession);
    expect(empResults.results.length).toBe(2);
    expect(
      empResults.results.every((r) => r.internship_id === 'DEMO-SYNTHETIC-INT-TECH'),
    ).toBe(true);

    await expectHttpStatus(
      client.getRunResults(sub1.run_id, employerSession, {
        internshipId: 'DEMO-SYNTHETIC-INT-OPS',
      }),
      403,
    );
    await expectHttpStatus(
      client.submitAllocationRun(payload, employerSession, `emp-forbidden-${Date.now()}`),
      403,
    );

    // 11. SYSTEM_AUDITOR role & read-only checks
    const issuedAuditor = await client.issueToken(
      { user_id: 'auditor-01', role: 'SYSTEM_AUDITOR' },
      adminSession,
    );
    const auditorSession: AuthSession = {
      method: 'bearer_jwt',
      role: issuedAuditor.role,
      userId: issuedAuditor.user_id,
      credential: issuedAuditor.access_token,
    };

    const audVal = await client.getRunValidation(sub1.run_id, auditorSession);
    expect(audVal.is_valid).toBe(true);
    await expectHttpStatus(
      client.submitAllocationRun(payload, auditorSession, `aud-forbidden-${Date.now()}`),
      403,
    );
    await expectHttpStatus(
      client.issueToken({ user_id: 'x', role: 'SCHEME_ADMIN' }, auditorSession),
      403,
    );

    // 12. Batch 7 Live DB-Backed Allocation Pipeline:
    //     Persisted Company listing (listingId) + Student profile & preference -> AllocationSnapshot -> Worker -> Outcomes & Lock
    const dbSub = await client.submitAllocationRun(
      {
        scenario_id: 'LIVE-DB-BATCH7-2026',
        data_source: 'database',
        dereservation_mode: 'rematch',
        generate_explanations: true,
        validate_matching: true,
        master_seed: 42,
        min_compatibility_cutoff: 0.0,
        objective_weight_compatibility: 0.5,
        objective_weight_diversity: 0.3,
        objective_weight_preference: 0.2,
      },
      adminSession,
      `live-db-batch7-${Date.now()}`,
    );
    expect(dbSub.run_id).toBeTruthy();

    // Student preferences are now locked by the committed DB snapshot (409 PREFERENCES_LOCKED)
    const prefsAfterSnap = await client.getStudentPreferences(applicantSession);
    expect(prefsAfterSnap.locked_by_run_id).toBe(dbSub.run_id);
    await expectHttpStatus(
      client.saveStudentPreferences([{ internship_id: listingId, preference_rank: 1 }], applicantSession),
      409,
    );

    // Poll worker completion on the DB-backed run
    let dbRunStatus = 'PENDING';
    let dbRunErr: string | null = null;
    for (let i = 0; i < 120; i += 1) {
      const st = await client.getRunStatus(dbSub.run_id, adminSession);
      dbRunStatus = st.status;
      dbRunErr = st.error_message;
      if (dbRunStatus === 'COMPLETED' || dbRunStatus === 'FAILED') {
        break;
      }
      await new Promise((r) => setTimeout(r, 500));
    }
    expect({ dbRunStatus, dbRunErr }).toEqual({ dbRunStatus: 'COMPLETED', dbRunErr: null });

    // Student receives real allocation outcome matching the newly created Company listing
    const dbStudentExp = await client.getCandidateExplanation(
      dbSub.run_id,
      'DEMO-SYNTHETIC-CAND-001',
      applicantSession,
    );
    expect(dbStudentExp.is_matched).toBe(true);
    expect(dbStudentExp.assigned_internship_id).toBe(listingId);
    expect(dbStudentExp.assigned_preference_rank).toBe(1);
    expect(dbStudentExp.offer_status).toBe('OFFERED');

    // Batch 8: Accept offer via live API, check idempotency & post-accept decline rejection (409)
    const acceptedOffer = await client.acceptStudentOffer(dbSub.run_id, applicantSession);
    expect(acceptedOffer.status).toBe('ACCEPTED');
    const acceptedDup = await client.acceptStudentOffer(dbSub.run_id, applicantSession);
    expect(acceptedDup.status).toBe('ACCEPTED');
    expect(acceptedDup.version).toBe(acceptedOffer.version);
    await expectHttpStatus(client.declineStudentOffer(dbSub.run_id, applicantSession, 'Too late'), 409);

    // Employer (Tech Corp) sees candidate allocated to listingId with ACCEPTED offer status
    const dbEmpResults = await client.getRunResults(dbSub.run_id, employerSession);
    expect(dbEmpResults.results.length).toBe(1);
    expect(dbEmpResults.results[0].candidate_id).toBe('DEMO-SYNTHETIC-CAND-001');
    expect(dbEmpResults.results[0].internship_id).toBe(listingId);
    expect(dbEmpResults.results[0].compatibility_score).not.toBeNull();
    expect(dbEmpResults.results[0].offer_status).toBe('ACCEPTED');
    expect(dbEmpResults.offer_summary?.ACCEPTED).toBe(1);

    // Unrelated Employer (Ops Ltd) sees 0 results and is blocked with 403 on Tech Corp's listingId
    const dbOpsResults = await client.getRunResults(dbSub.run_id, employerOpsSession);
    expect(dbOpsResults.results.length).toBe(0);
    await expectHttpStatus(
      client.getRunResults(dbSub.run_id, employerOpsSession, { internshipId: listingId }),
      403,
    );
  }, 180000);
});
