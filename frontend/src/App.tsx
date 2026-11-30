import { useMemo, useState } from 'react';
import { PmisApiClient, getApiBaseUrl } from './api/client';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LoginView } from './components/LoginView';
import { OverviewView } from './components/OverviewView';
import { CreateRunView } from './components/CreateRunView';
import { ResultsView } from './components/ResultsView';
import { ValidationAndExplanationsView } from './components/ValidationAndExplanationsView';

export type DashboardTab = 'overview' | 'create' | 'results' | 'validation';

interface DashboardShellProps {
  apiClient?: PmisApiClient;
}

export function DashboardShell({ apiClient: injectedClient }: DashboardShellProps) {
  const { session, signOut, markSessionExpired } = useAuth();
  const [activeTab, setActiveTab] = useState<DashboardTab>('overview');
  const [selectedRunId, setSelectedRunId] = useState('');

  const apiClient = useMemo(
    () =>
      injectedClient ??
      new PmisApiClient({
        onUnauthorized: () => markSessionExpired(),
      }),
    [injectedClient, markSessionExpired],
  );

  if (!session) {
    return <LoginView apiClient={apiClient} />;
  }

  const handleSelectRun = (runId: string, tab: 'results' | 'validation' = 'results') => {
    setSelectedRunId(runId);
    setActiveTab(tab);
  };

  return (
    <div className="app-layout">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="topbar">
        <div className="topbar-brand">
          <strong>PMIS Allocation Console</strong>
          <span className="muted">API: {getApiBaseUrl() || 'same-origin / proxy'}</span>
        </div>
        <div className="topbar-user">
          <span className="badge badge-info">{session.role}</span>
          <span className="muted">
            {session.userId}
            {session.organizationId ? ` (${session.organizationId})` : ''}
          </span>
          <button type="button" className="btn btn-small btn-secondary" onClick={signOut}>
            Sign Out
          </button>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Dashboard Navigation">
        <button
          type="button"
          className={`nav-tab ${activeTab === 'overview' ? 'active' : ''}`}
          aria-current={activeTab === 'overview' ? 'page' : undefined}
          onClick={() => setActiveTab('overview')}
        >
          Overview
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === 'create' ? 'active' : ''}`}
          aria-current={activeTab === 'create' ? 'page' : undefined}
          onClick={() => setActiveTab('create')}
        >
          Create Allocation Run
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === 'results' ? 'active' : ''}`}
          aria-current={activeTab === 'results' ? 'page' : undefined}
          onClick={() => setActiveTab('results')}
        >
          Allocation Results
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === 'validation' ? 'active' : ''}`}
          aria-current={activeTab === 'validation' ? 'page' : undefined}
          onClick={() => setActiveTab('validation')}
        >
          Validation &amp; Explanations
        </button>
      </nav>

      <main id="main-content" className="main-content">
        {activeTab === 'overview' && (
          <OverviewView apiClient={apiClient} onSelectRun={handleSelectRun} />
        )}
        {activeTab === 'create' && (
          <CreateRunView apiClient={apiClient} onNavigateRun={handleSelectRun} />
        )}
        {activeTab === 'results' && (
          <ResultsView apiClient={apiClient} initialRunId={selectedRunId} />
        )}
        {activeTab === 'validation' && (
          <ValidationAndExplanationsView apiClient={apiClient} initialRunId={selectedRunId} />
        )}
      </main>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <DashboardShell />
    </AuthProvider>
  );
}
