import type { AllocationRunSubmitRequest } from '../types/api';

/**
 * Generates a clearly labeled 100% synthetic allocation run payload for local/CI demos.
 * Uses 'DEMO-SYNTHETIC-*' identifiers so demo records cannot be mistaken for official PMIS data.
 */
export function buildSyntheticDemoSubmitPayload(): AllocationRunSubmitRequest {
  return {
    scenario_id: 'DEMO-SYNTHETIC-SCEN-2026',
    dereservation_mode: 'rematch',
    generate_explanations: true,
    validate_matching: true,
    master_seed: 42,
    min_compatibility_cutoff: 0.0,
    objective_weight_compatibility: 0.5,
    objective_weight_diversity: 0.3,
    objective_weight_preference: 0.2,
    candidates: [
      {
        candidate_id: 'DEMO-SYNTHETIC-CAND-001',
        highest_education_level: 'GRADUATE_TECHNICAL',
        social_category: 'GEN',
        primary_skills: ['Python', 'SQL', 'Data Analysis'],
        annual_family_income_inr: 250000.0,
        govt_job_family_member: false,
      },
      {
        candidate_id: 'DEMO-SYNTHETIC-CAND-002',
        highest_education_level: 'GRADUATE_TECHNICAL',
        social_category: 'SC',
        primary_skills: ['Python', 'Machine Learning'],
        annual_family_income_inr: 180000.0,
        govt_job_family_member: false,
      },
      {
        candidate_id: 'DEMO-SYNTHETIC-CAND-003',
        highest_education_level: 'GRADUATE_GENERAL',
        social_category: 'OBC_NCL',
        primary_skills: ['Communication', 'Excel'],
        annual_family_income_inr: 220000.0,
        govt_job_family_member: false,
      },
    ],
    internships: [
      {
        internship_id: 'DEMO-SYNTHETIC-INT-TECH',
        organization_name: 'Demo Synthetic Tech Corp',
        min_education_tier: 'GRADUATE_TECHNICAL',
        total_openings: 2,
        required_skills: ['Python', 'SQL'],
        social_category_quotas: { GEN: 1, SC: 1 },
      },
      {
        internship_id: 'DEMO-SYNTHETIC-INT-OPS',
        organization_name: 'Demo Synthetic Operations Ltd',
        min_education_tier: 'GRADUATE_GENERAL',
        total_openings: 1,
        required_skills: ['Excel', 'Communication'],
        social_category_quotas: { GEN: 1 },
      },
    ],
    preferences: [
      {
        candidate_id: 'DEMO-SYNTHETIC-CAND-001',
        internship_id: 'DEMO-SYNTHETIC-INT-TECH',
        preference_rank: 1,
      },
      {
        candidate_id: 'DEMO-SYNTHETIC-CAND-002',
        internship_id: 'DEMO-SYNTHETIC-INT-TECH',
        preference_rank: 1,
      },
      {
        candidate_id: 'DEMO-SYNTHETIC-CAND-003',
        internship_id: 'DEMO-SYNTHETIC-INT-OPS',
        preference_rank: 1,
      },
    ],
  };
}
