export function AuditLogsView() {
  const placeholderAuditEntries = [
    {
      time: 'DEMO-SAMPLE-T1',
      event: 'ALLOCATION_FENCING_SEQ_NEXTVAL',
      token: 'DEMO-#1042',
      operator: 'DEMO_WORKER_01',
      details: 'Illustrative example of fencing token acquisition on allocation_fencing_seq.',
    },
    {
      time: 'DEMO-SAMPLE-T2',
      event: 'SNAPSHOT_IMMUTABILITY_VERIFIED',
      token: 'DEMO-#1042',
      operator: 'SNAPSHOT_VALIDATOR',
      details: 'Illustrative example of SHA-256 snapshot integrity verification prior to execution.',
    },
    {
      time: 'DEMO-SAMPLE-T3',
      event: 'DEFERRED_ACCEPTANCE_COMMITTED',
      token: 'DEMO-#1042',
      operator: 'DA_ENGINE_CORE',
      details: 'Illustrative example of atomic result commit with vertical quota verification.',
    },
    {
      time: 'DEMO-SAMPLE-T4',
      event: 'OUTBOX_RELAY_DISPATCHED',
      token: 'DEMO-#1042',
      operator: 'DURABLE_QUEUE_RELAY',
      details: 'Illustrative example of outbox event relay after atomic commit.',
    },
  ];

  return (
    <div className="panel" style={{ maxWidth: '1000px', margin: '0 auto' }}>
      <div style={{ marginBottom: '1.25rem' }}>
        <span className="badge badge-simulated">DEMO / PLACEHOLDER TELEMETRY • NO LIVE AUDIT LOG API</span>
        <h2 style={{ color: 'var(--navy)', margin: '0.5rem 0 0.25rem' }}>System Audit Logs (Placeholder View)</h2>
        <p className="muted">
          Illustrative telemetry preview for fencing sequence and worker lifecycle events.
        </p>
      </div>

      <div className="alert alert-warning" role="note" style={{ marginBottom: '1.25rem' }}>
        <strong>Backend Contract Gap:</strong> The FastAPI backend does not currently expose a live audit-log query endpoint (e.g. <code>GET /api/v1/audit/logs</code>). Rows below are <strong>DEMO DATA</strong> placeholders. For live run status and validation reports, use <strong>Overview</strong> and <strong>Validation &amp; Explanations</strong>.
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Sample Marker</th>
              <th>Audit Event Type</th>
              <th>Sample Token</th>
              <th>Component</th>
              <th>Illustrative Description</th>
            </tr>
          </thead>
          <tbody>
            {placeholderAuditEntries.map((entry, idx) => (
              <tr key={idx}>
                <td style={{ whiteSpace: 'nowrap', fontSize: '0.8rem' }}><code>{entry.time}</code></td>
                <td>
                  <span className="badge badge-draft">{entry.event}</span>
                </td>
                <td>
                  <code>{entry.token}</code>
                </td>
                <td>
                  <strong>{entry.operator}</strong>
                </td>
                <td style={{ fontSize: '0.85rem' }}>{entry.details}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
