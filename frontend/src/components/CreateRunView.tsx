import React, { useEffect, useRef, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  AllocationRunStatusResponse,
  AllocationRunSubmissionResponse,
  AllocationRunSubmitRequest,
} from '../types/api';
import { addTrackedRunId } from '../utils/runHistory';
import { buildSyntheticDemoSubmitPayload } from '../utils/syntheticDemo';
import { SlidersIcon } from './ui/Icons';
import { Modal, PageHeader } from './ui/Primitives';

interface CreateRunViewProps {
  apiClient: PmisApiClient;
  onNavigateRun: (runId: string, tab: 'results' | 'validation') => void;
}

function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `pmis-ui-${crypto.randomUUID()}`;
  }
  return `pmis-ui-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function CreateRunView({ apiClient, onNavigateRun }: CreateRunViewProps) {
  const { session } = useAuth();
  const [scenarioId, setScenarioId] = useState('SCEN-NATIONAL-2026');
  const [dataSource, setDataSource] = useState<'auto' | 'database' | 'payload'>('auto');
  const [dereservationMode, setDereservationMode] = useState<'rematch'>('rematch');
  const [enableCaseBDereservation, setEnableCaseBDereservation] = useState(true);
  const [enforceHorizontalReservations, setEnforceHorizontalReservations] = useState(false);
  const [weightCompat, setWeightCompat] = useState('0.5');
  const [weightDiv, setWeightDiv] = useState('0.3');
  const [weightPref, setWeightPref] = useState('0.2');
  const [minCutoff, setMinCutoff] = useState('0.0');
  const [masterSeed, setMasterSeed] = useState('42');
  const [generateExplanations, setGenerateExplanations] = useState(true);
  const [validateMatching, setValidateMatching] = useState(true);
  const [replacementMode, setReplacementMode] = useState<'DISABLED' | 'CONSTRAINED_QUOTA_REFILL'>('DISABLED');
  const [replacementCutoffAt, setReplacementCutoffAt] = useState('');

  const [marketJson, setMarketJson] = useState('');
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => generateIdempotencyKey());
  const [validationError, setValidationError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const [submission, setSubmission] = useState<AllocationRunSubmissionResponse | null>(null);
  const [liveStatus, setLiveStatus] = useState<AllocationRunStatusResponse | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const isAdmin = session?.role === 'SCHEME_ADMIN';

  useEffect(() => {
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearInterval(pollTimerRef.current);
      }
    };
  }, []);

  const startPolling = (runId: string) => {
    if (!session) return;
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
    }

    const pollOnce = async () => {
      try {
        const status = await apiClient.getRunStatus(runId, session);
        setLiveStatus(status);
        setPollError(null);
        if (status.status === 'COMPLETED' || status.status === 'FAILED') {
          if (pollTimerRef.current !== null) {
            window.clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          }
        }
      } catch (err) {
        setPollError(
          err instanceof ApiClientError
            ? `Status poll warning (${err.code}): ${err.message}`
            : 'Unable to refresh run status from backend.',
        );
      }
    };

    void pollOnce();
    pollTimerRef.current = window.setInterval(() => {
      void pollOnce();
    }, 2000);
  };

  const handleLoadSyntheticDemo = () => {
    const demo = buildSyntheticDemoSubmitPayload();
    setDataSource('payload');
    setScenarioId(demo.scenario_id);
    setDereservationMode(demo.dereservation_mode);
    setEnableCaseBDereservation(demo.enable_case_b_dereservation ?? true);
    setWeightCompat(String(demo.objective_weight_compatibility));
    setWeightDiv(String(demo.objective_weight_diversity));
    setWeightPref(String(demo.objective_weight_preference));
    setMinCutoff(String(demo.min_compatibility_cutoff));
    setMasterSeed(String(demo.master_seed ?? 42));
    setGenerateExplanations(demo.generate_explanations);
    setValidateMatching(demo.validate_matching);
    setMarketJson(
      JSON.stringify(
        {
          candidates: demo.candidates,
          internships: demo.internships,
          preferences: demo.preferences,
        },
        null,
        2,
      ),
    );
    setValidationError(null);
  };

  const validateAndBuildPayload = (): AllocationRunSubmitRequest | null => {
    const trimmedScenario = scenarioId.trim();
    if (!trimmedScenario) {
      setValidationError('Scenario ID is required.');
      return null;
    }

    const wc = Number(weightCompat);
    const wd = Number(weightDiv);
    const wp = Number(weightPref);
    if ([wc, wd, wp].some((n) => Number.isNaN(n) || n < 0 || n > 1)) {
      setValidationError('Objective weights must be numbers between 0.0 and 1.0.');
      return null;
    }
    const sum = wc + wd + wp;
    if (Math.abs(sum - 1.0) > 1e-4) {
      setValidationError(`Objective weights must sum to 1.0 ± 0.0001 (current sum: ${sum.toFixed(4)}).`);
      return null;
    }

    const cutoff = Number(minCutoff);
    if (Number.isNaN(cutoff) || cutoff < 0 || cutoff > 100) {
      setValidationError('Minimum compatibility cutoff must be between 0.0 and 100.0.');
      return null;
    }

    const seed = masterSeed.trim() === '' ? null : Number(masterSeed);
    if (seed !== null && (!Number.isInteger(seed) || seed < 0)) {
      setValidationError('Master seed must be a non-negative integer.');
      return null;
    }

    let parsedMarket: {
      candidates?: Array<Record<string, unknown>>;
      internships?: Array<Record<string, unknown>>;
      preferences?: Array<Record<string, unknown>>;
    } = {};

    if (dataSource !== 'database' && marketJson.trim().length > 0) {
      try {
        const obj = JSON.parse(marketJson);
        if (typeof obj !== 'object' || obj === null || Array.isArray(obj)) {
          setValidationError('Market payload JSON must be an object with candidates, internships, and preferences arrays.');
          return null;
        }
        parsedMarket = obj;
      } catch (e) {
        setValidationError(`Invalid JSON in market payload: ${e instanceof Error ? e.message : 'parse error'}`);
        return null;
      }
    }

    let parsedCutoffIso: string | null = null;
    if (replacementMode === 'CONSTRAINED_QUOTA_REFILL') {
      if (!replacementCutoffAt.trim()) {
        setValidationError('POL-C-03 requires an explicit future replacement cutoff timestamp when Case C is enabled.');
        return null;
      }
      const parsed = new Date(replacementCutoffAt);
      if (Number.isNaN(parsed.getTime()) || parsed.getTime() <= Date.now()) {
        setValidationError('Replacement cutoff timestamp must be a valid future date/time.');
        return null;
      }
      parsedCutoffIso = parsed.toISOString();
    }

    setValidationError(null);
    return {
      scenario_id: trimmedScenario,
      data_source: dataSource,
      dereservation_mode: dereservationMode,
      enable_case_b_dereservation: enableCaseBDereservation,
      enforce_horizontal_reservations: enforceHorizontalReservations,
      generate_explanations: generateExplanations,
      validate_matching: validateMatching,
      master_seed: seed,
      min_compatibility_cutoff: cutoff,
      objective_weight_compatibility: wc,
      objective_weight_diversity: wd,
      objective_weight_preference: wp,
      ...(replacementMode === 'CONSTRAINED_QUOTA_REFILL'
        ? {
            replacement_mode: replacementMode,
            max_replacement_waves: 2,
            replacement_ttl_hours: 72,
            replacement_cutoff_at: parsedCutoffIso,
          }
        : {}),
      candidates: dataSource === 'database' ? null : (parsedMarket.candidates ?? null),
      internships: dataSource === 'database' ? null : (parsedMarket.internships ?? null),
      preferences: dataSource === 'database' ? null : (parsedMarket.preferences ?? null),
    };
  };

  const handlePreSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    const payload = validateAndBuildPayload();
    if (payload) {
      setConfirmOpen(true);
    }
  };

  const handleConfirmSubmit = async () => {
    if (!session) return;
    const payload = validateAndBuildPayload();
    if (!payload) {
      setConfirmOpen(false);
      return;
    }

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const res = await apiClient.submitAllocationRun(payload, session, idempotencyKey);
      setSubmission(res);
      setConfirmOpen(false);
      addTrackedRunId(res.run_id, session);
      startPolling(res.run_id);
    } catch (err) {
      setConfirmOpen(false);
      if (err instanceof ApiClientError) {
        setSubmitError(`${err.code}: ${err.message}`);
      } else {
        setSubmitError('Failed to submit allocation run.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStartNewDraft = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    setSubmission(null);
    setLiveStatus(null);
    setPollError(null);
    setSubmitError(null);
    setIdempotencyKey(generateIdempotencyKey());
  };

  if (!isAdmin) {
    return (
      <section className="panel stack">
        <PageHeader title="Create Allocation Run" />
        <div className="alert alert-warning" role="alert">
          Only <strong>SCHEME_ADMIN</strong> principals are authorized to submit new allocation runs
          (current role: <code>{session?.role}</code>).
        </div>
      </section>
    );
  }

  return (
    <div className="stack">
      <PageHeader
        title="Create Allocation Run"
        badge={<span className="badge badge-info">SCHEME_ADMIN</span>}
        subtitle={
          <span>
            Submit an immutable allocation snapshot to the backend queue using{' '}
            <code>POST /api/v1/allocations/runs</code>.
          </span>
        }
        actions={
          <button type="button" className="btn btn-secondary" onClick={handleLoadSyntheticDemo}>
            <SlidersIcon size={15} />
            Load Synthetic Demo Payload
          </button>
        }
      />

      <div className="alert alert-info">
        <span>
          <strong>Synthetic Demo &amp; Engine Policy Notice:</strong> When using the demo preset, all records use{' '}
          <code>DEMO-SYNTHETIC-*</code> identifiers. Objective weight fields satisfy the backend{' '}
          <code>AllocationRunSubmitRequest</code> schema (sum = 1.0); inside the allocation engine, candidate preference rank never alters employer priority (<code>w_pref = 0</code>) to preserve strategy-proof Deferred Acceptance, and horizontal reservations (Women, PwD) remain deferred.
        </span>
      </div>

      {validationError && (
        <div className="alert alert-danger" role="alert">
          {validationError}
        </div>
      )}

      {submitError && (
        <div className="alert alert-danger" role="alert">
          {submitError}
        </div>
      )}

      {submission && (
        <section className="panel panel-highlight" aria-live="polite">
          <div className="section-header">
            <div>
              <h3 style={{ margin: 0 }}>Run Accepted (202 Accepted)</h3>
              <p className="muted">
                Run ID: <code>{submission.run_id}</code> • Idempotency Key:{' '}
                <code>{submission.idempotency_key ?? idempotencyKey}</code>
              </p>
            </div>
            <button type="button" className="btn btn-small btn-secondary" onClick={handleStartNewDraft}>
              Prepare Another Run
            </button>
          </div>

          {pollError && (
            <div className="alert alert-warning" role="alert" style={{ marginTop: '0.75rem' }}>
              {pollError}
            </div>
          )}

          {liveStatus && (
            <div className="status-box" style={{ marginTop: '0.75rem' }}>
              <div>
                <strong>Current Status:</strong>{' '}
                <span className={`badge status-${liveStatus.status.toLowerCase()}`}>
                  {liveStatus.status}
                </span>{' '}
                ({liveStatus.progress_percent}%) • Mode:{' '}
                <code>{liveStatus.dereservation_mode ?? submission.dereservation_mode ?? dereservationMode}</code>{' '}
                (Case B {(liveStatus.enable_case_b_dereservation ?? submission.enable_case_b_dereservation ?? enableCaseBDereservation) ? 'Enabled' : 'Disabled'})
              </div>
              <div className="progress-bar-bg">
                <div className="progress-bar-fill" style={{ width: `${liveStatus.progress_percent}%` }} />
              </div>
              {liveStatus.error_message && (
                <div className="alert alert-danger">{liveStatus.error_message}</div>
              )}
              {liveStatus.status === 'COMPLETED' && (
                <div className="action-cell">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => onNavigateRun(submission.run_id, 'results')}
                  >
                    View Allocation Results
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => onNavigateRun(submission.run_id, 'validation')}
                  >
                    View Validation Report
                  </button>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      <form className="panel form-grid" onSubmit={handlePreSubmit} noValidate>
        <div className="field">
          <label htmlFor="scenario-id">Scenario ID</label>
          <input
            id="scenario-id"
            type="text"
            value={scenarioId}
            onChange={(e) => setScenarioId(e.target.value)}
            required
          />
        </div>

        <div className="field">
          <label htmlFor="data-source">Market Data Source</label>
          <select
            id="data-source"
            value={dataSource}
            onChange={(e) => setDataSource(e.target.value as 'auto' | 'database' | 'payload')}
          >
            <option value="auto">Auto (Payload if JSON provided, else Live DB)</option>
            <option value="database">Persisted Database (Registered Students &amp; Companies)</option>
            <option value="payload">Custom / Synthetic JSON Payload</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="dereservation-mode">De-reservation Mode</label>
          <select
            id="dereservation-mode"
            value={dereservationMode}
            onChange={(e) => setDereservationMode(e.target.value as 'rematch')}
          >
            <option value="rematch">rematch (Round-2 Rematching — Approved Default)</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="weight-compat">Weight: Compatibility</label>
          <input
            id="weight-compat"
            type="number"
            step="0.05"
            min="0"
            max="1"
            value={weightCompat}
            onChange={(e) => setWeightCompat(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="weight-div">Weight: Diversity</label>
          <input
            id="weight-div"
            type="number"
            step="0.05"
            min="0"
            max="1"
            value={weightDiv}
            onChange={(e) => setWeightDiv(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="weight-pref">Weight: Preference</label>
          <input
            id="weight-pref"
            type="number"
            step="0.05"
            min="0"
            max="1"
            value={weightPref}
            onChange={(e) => setWeightPref(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="min-cutoff">Min Compatibility Cutoff (0–100)</label>
          <input
            id="min-cutoff"
            type="number"
            step="0.5"
            min="0"
            max="100"
            value={minCutoff}
            onChange={(e) => setMinCutoff(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="master-seed">Master Seed</label>
          <input
            id="master-seed"
            type="number"
            min="0"
            value={masterSeed}
            onChange={(e) => setMasterSeed(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="replacement-mode">Case C Replacement Mode</label>
          <select
            id="replacement-mode"
            value={replacementMode}
            onChange={(e) => setReplacementMode(e.target.value as 'DISABLED' | 'CONSTRAINED_QUOTA_REFILL')}
          >
            <option value="DISABLED">DISABLED (Default — Offer Lifecycle Only)</option>
            <option value="CONSTRAINED_QUOTA_REFILL">CONSTRAINED_QUOTA_REFILL (Wave Cap: 2 • TTL: 72h)</option>
          </select>
        </div>

        {replacementMode === 'CONSTRAINED_QUOTA_REFILL' && (
          <div className="field">
            <label htmlFor="replacement-cutoff">Replacement Cutoff Timestamp (Required, POL-C-03)</label>
            <input
              id="replacement-cutoff"
              type="datetime-local"
              value={replacementCutoffAt}
              onChange={(e) => setReplacementCutoffAt(e.target.value)}
              required
            />
          </div>
        )}

        <div className="field field-checkboxes">
          <label className="checkbox-option">
            <input
              type="checkbox"
              checked={enableCaseBDereservation}
              onChange={(e) => setEnableCaseBDereservation(e.target.checked)}
            />
            <span>Enable Immediate Case B De-reservation (POL-B-02)</span>
          </label>
          <label className="checkbox-option">
            <input
              type="checkbox"
              checked={enforceHorizontalReservations}
              onChange={(e) => setEnforceHorizontalReservations(e.target.checked)}
            />
            <span>Enforce Horizontal Reservations (Women &amp; PwD — floor rounding)</span>
          </label>
          <label className="checkbox-option">
            <input
              type="checkbox"
              checked={generateExplanations}
              onChange={(e) => setGenerateExplanations(e.target.checked)}
            />
            <span>Generate Candidate Explanations</span>
          </label>
          <label className="checkbox-option">
            <input
              type="checkbox"
              checked={validateMatching}
              onChange={(e) => setValidateMatching(e.target.checked)}
            />
            <span>Run Post-Matching Validation</span>
          </label>
        </div>

        <div className="field field-full">
          <label htmlFor="market-json">
            Optional Market Payload JSON (<code>candidates</code>, <code>internships</code>, <code>preferences</code>)
          </label>
          <textarea
            id="market-json"
            rows={8}
            placeholder='Leave blank to use server defaults or click "Load Synthetic Demo Payload"'
            value={marketJson}
            onChange={(e) => setMarketJson(e.target.value)}
          />
        </div>

        <div className="field field-full form-footer">
          <span className="muted">
            Idempotency-Key: <code>{idempotencyKey}</code>
          </span>
          <button type="submit" className="btn btn-primary" disabled={isSubmitting}>
            {isSubmitting ? 'Submitting...' : 'Submit Allocation Run'}
          </button>
        </div>
      </form>

      <Modal
        open={confirmOpen}
        titleId="confirm-dialog-title"
        title="Confirm Allocation Run Submission"
        onClose={() => setConfirmOpen(false)}
      >
        <p style={{ marginTop: 0 }}>
          You are about to queue an immutable allocation snapshot for scenario{' '}
          <strong>{scenarioId}</strong> using mode <code>{dereservationMode}</code>.
        </p>
        <p className="muted">
          Idempotency-Key <code>{idempotencyKey}</code> prevents duplicate runs if retried.
        </p>
        <div className="modal-actions">
          <button type="button" className="btn btn-secondary" onClick={() => setConfirmOpen(false)}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void handleConfirmSubmit()}
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Submitting...' : 'Confirm & Submit'}
          </button>
        </div>
      </Modal>
    </div>
  );
}
