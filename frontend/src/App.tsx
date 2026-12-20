import { useEffect, useMemo, useState } from 'react';
import { PmisApiClient, getApiBaseUrl } from './api/client';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LoginView, type LoginMode } from './components/LoginView';
import { LandingView } from './components/LandingView';
import { StudentRegistrationView } from './components/StudentRegistrationView';
import { CompanyRegistrationView } from './components/CompanyRegistrationView';
import { OverviewView } from './components/OverviewView';
import { CreateRunView } from './components/CreateRunView';
import { ResultsView } from './components/ResultsView';
import { ValidationAndExplanationsView } from './components/ValidationAndExplanationsView';
import { StudentWorkspace } from './components/StudentWorkspace';
import { CompanyWorkspace } from './components/CompanyWorkspace';
import { ModelInfoView } from './components/ModelInfoView';
import { AuditLogsView } from './components/AuditLogsView';
import { BrandMarkIcon } from './components/ui/Icons';
import type { UserRole } from './types/api';

export type DashboardTab =
  | 'overview'
  | 'create'
  | 'results'
  | 'validation'
  | 'student-workspace'
  | 'company-workspace'
  | 'model-info'
  | 'audit-logs';

export type PublicPage = 'login' | 'landing' | 'student-reg' | 'company-reg';

interface DashboardShellProps {
  apiClient?: PmisApiClient;
  initialPublicPage?: PublicPage;
}

function getAllowedTabsForRole(role: UserRole): DashboardTab[] {
  switch (role) {
    case 'APPLICANT':
      return ['student-workspace', 'validation'];
    case 'EMPLOYER':
      return ['overview', 'results', 'company-workspace'];
    case 'SYSTEM_AUDITOR':
      return ['overview', 'results', 'validation', 'model-info', 'audit-logs'];
    case 'SCHEME_ADMIN':
      return ['overview', 'create', 'results', 'validation', 'model-info', 'audit-logs'];
  }
}

function getDefaultTabForRole(role: UserRole): DashboardTab {
  return role === 'APPLICANT' ? 'student-workspace' : 'overview';
}

export function DashboardShell({
  apiClient: injectedClient,
  initialPublicPage = 'login',
}: DashboardShellProps) {
  const { session, signOut, markSessionExpired } = useAuth();
  const [publicPage, setPublicPage] = useState<PublicPage>(initialPublicPage);
  const [loginMode, setLoginMode] = useState<LoginMode>('api_key');
  const [prefilledEmail, setPrefilledEmail] = useState('');
  const [registrationNotice, setRegistrationNotice] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<DashboardTab>(() =>
    session ? getDefaultTabForRole(session.role) : 'overview',
  );
  const [selectedRunId, setSelectedRunId] = useState('');

  useEffect(() => {
    if (session) {
      const allowed = getAllowedTabsForRole(session.role);
      setActiveTab((prev) => (allowed.includes(prev) ? prev : getDefaultTabForRole(session.role)));
      setLoginMode('api_key');
      setPrefilledEmail('');
      setRegistrationNotice(null);
    } else {
      setSelectedRunId('');
    }
  }, [session?.role, session?.userId]);

  const apiClient = useMemo(
    () =>
      injectedClient ??
      new PmisApiClient({
        onUnauthorized: () => markSessionExpired(),
      }),
    [injectedClient, markSessionExpired],
  );

  if (!session) {
    const navigateToStudentReg = () => {
      setRegistrationNotice(null);
      setPublicPage('student-reg');
    };
    const navigateToCompanyReg = () => {
      setRegistrationNotice(null);
      setPublicPage('company-reg');
    };
    const handleRegistrationSuccess = (email: string, notice: string) => {
      setLoginMode('email_password');
      setPrefilledEmail(email);
      setRegistrationNotice(notice);
      setPublicPage('login');
    };

    if (publicPage === 'landing') {
      return (
        <LandingView
          onNavigateLogin={() => setPublicPage('login')}
          onNavigateStudentRegister={navigateToStudentReg}
          onNavigateCompanyRegister={navigateToCompanyReg}
        />
      );
    }
    if (publicPage === 'student-reg') {
      return (
        <StudentRegistrationView
          apiClient={apiClient}
          onNavigateLogin={() => setPublicPage('login')}
          onNavigateHome={() => setPublicPage('landing')}
          onRegistrationSuccess={handleRegistrationSuccess}
        />
      );
    }
    if (publicPage === 'company-reg') {
      return (
        <CompanyRegistrationView
          apiClient={apiClient}
          onNavigateLogin={() => setPublicPage('login')}
          onNavigateHome={() => setPublicPage('landing')}
          onRegistrationSuccess={handleRegistrationSuccess}
        />
      );
    }
    return (
      <LoginView
        apiClient={apiClient}
        initialMode={loginMode}
        initialEmail={prefilledEmail}
        registrationNotice={registrationNotice}
        onNavigateLanding={() => setPublicPage('landing')}
        onNavigateStudentRegister={navigateToStudentReg}
        onNavigateCompanyRegister={navigateToCompanyReg}
      />
    );
  }

  const allowedTabs = getAllowedTabsForRole(session.role);
  const effectiveTab = allowedTabs.includes(activeTab)
    ? activeTab
    : getDefaultTabForRole(session.role);

  const handleSelectRun = (runId: string, tab: 'results' | 'validation' = 'results') => {
    setSelectedRunId(runId);
    if (allowedTabs.includes(tab)) {
      setActiveTab(tab);
    }
  };

  return (
    <div className="app-layout">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <header className="topbar">
        <div className="topbar-brand">
          <BrandMarkIcon size={28} />
          <strong>PMIS Allocation Console</strong>
          <span className="topbar-api-chip">
            API: {getApiBaseUrl() || 'same-origin / proxy'}
          </span>
        </div>
        <div className="topbar-user">
          <span className="badge badge-info">{session.role}</span>
          <span className="muted">
            {session.userId}
            {session.organizationId ? ` (${session.organizationId})` : ''}
          </span>
          <button type="button" className="btn btn-small topbar-signout" onClick={signOut}>
            Sign Out
          </button>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Dashboard Navigation">
        {allowedTabs.includes('overview') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'overview' ? 'active' : ''}`}
            aria-current={effectiveTab === 'overview' ? 'page' : undefined}
            onClick={() => setActiveTab('overview')}
          >
            Overview
          </button>
        )}
        {allowedTabs.includes('create') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'create' ? 'active' : ''}`}
            aria-current={effectiveTab === 'create' ? 'page' : undefined}
            onClick={() => setActiveTab('create')}
          >
            Create Allocation Run
          </button>
        )}
        {allowedTabs.includes('results') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'results' ? 'active' : ''}`}
            aria-current={effectiveTab === 'results' ? 'page' : undefined}
            onClick={() => setActiveTab('results')}
          >
            Allocation Results
          </button>
        )}
        {allowedTabs.includes('student-workspace') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'student-workspace' ? 'active' : ''}`}
            aria-current={effectiveTab === 'student-workspace' ? 'page' : undefined}
            onClick={() => setActiveTab('student-workspace')}
          >
            Student Portal
          </button>
        )}
        {allowedTabs.includes('company-workspace') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'company-workspace' ? 'active' : ''}`}
            aria-current={effectiveTab === 'company-workspace' ? 'page' : undefined}
            onClick={() => setActiveTab('company-workspace')}
          >
            Company Portal
          </button>
        )}
        {allowedTabs.includes('validation') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'validation' ? 'active' : ''}`}
            aria-current={effectiveTab === 'validation' ? 'page' : undefined}
            onClick={() => setActiveTab('validation')}
          >
            Validation &amp; Explanations
          </button>
        )}
        {allowedTabs.includes('model-info') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'model-info' ? 'active' : ''}`}
            aria-current={effectiveTab === 'model-info' ? 'page' : undefined}
            onClick={() => setActiveTab('model-info')}
          >
            Model Info &amp; SHAP
          </button>
        )}
        {allowedTabs.includes('audit-logs') && (
          <button
            type="button"
            className={`nav-tab ${effectiveTab === 'audit-logs' ? 'active' : ''}`}
            aria-current={effectiveTab === 'audit-logs' ? 'page' : undefined}
            onClick={() => setActiveTab('audit-logs')}
          >
            System Audit Logs
          </button>
        )}
      </nav>

      <main id="main-content" className="main-content">
        {effectiveTab === 'overview' && allowedTabs.includes('overview') && (
          <OverviewView apiClient={apiClient} onSelectRun={handleSelectRun} />
        )}
        {effectiveTab === 'create' && allowedTabs.includes('create') && (
          <CreateRunView apiClient={apiClient} onNavigateRun={handleSelectRun} />
        )}
        {effectiveTab === 'results' && allowedTabs.includes('results') && (
          <ResultsView apiClient={apiClient} initialRunId={selectedRunId} />
        )}
        {effectiveTab === 'validation' && allowedTabs.includes('validation') && (
          <ValidationAndExplanationsView apiClient={apiClient} initialRunId={selectedRunId} />
        )}
        {effectiveTab === 'student-workspace' && allowedTabs.includes('student-workspace') && (
          <StudentWorkspace apiClient={apiClient} />
        )}
        {effectiveTab === 'company-workspace' && allowedTabs.includes('company-workspace') && (
          <CompanyWorkspace apiClient={apiClient} />
        )}
        {effectiveTab === 'model-info' && allowedTabs.includes('model-info') && (
          <ModelInfoView />
        )}
        {effectiveTab === 'audit-logs' && allowedTabs.includes('audit-logs') && (
          <AuditLogsView />
        )}
      </main>
    </div>
  );
}

export default function App({ initialPublicPage = 'login' }: { initialPublicPage?: PublicPage } = {}) {
  return (
    <AuthProvider>
      <DashboardShell initialPublicPage={initialPublicPage} />
    </AuthProvider>
  );
}
