import { useState } from 'react';
import {
  ArrowRightIcon,
  BrandMarkIcon,
  BuildingIcon,
  CloseIcon,
  CpuIcon,
  FileAuditIcon,
  GraduationCapIcon,
  LockIcon,
  MenuIcon,
  NetworkNodeIcon,
  ShieldCheckIcon,
} from './ui/Icons';

interface LandingViewProps {
  onNavigateLogin: () => void;
  onNavigateStudentRegister: () => void;
  onNavigateCompanyRegister: () => void;
}

export function LandingView({
  onNavigateLogin,
  onNavigateStudentRegister,
  onNavigateCompanyRegister,
}: LandingViewProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <div className="landing-shell">
      <div className="landing-bg-grid" aria-hidden="true" />

      {/* Top Navigation */}
      <header className="landing-nav">
        <div className="landing-nav-inner">
          <button
            type="button"
            className="landing-logo"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          >
            <BrandMarkIcon size={32} />
            <span>
              PMIS Engine
              <span className="landing-logo-sub">SIH25033 Allocation Platform</span>
            </span>
          </button>

          <nav className="landing-nav-links" aria-label="Landing Navigation">
            <a href="#platform">Platform</a>
            <a href="#how-it-works">How It Works</a>
            <a href="#for-students">For Students</a>
            <a href="#for-organizations">For Organizations</a>
          </nav>

          <div className="landing-nav-actions">
            <button type="button" className="btn btn-small hero-secondary-dark" onClick={onNavigateLogin}>
              Sign In
            </button>
            <button type="button" className="btn btn-small btn-violet" onClick={onNavigateStudentRegister}>
              Get Started <ArrowRightIcon size={14} />
            </button>
          </div>

          <button
            type="button"
            className="landing-mobile-toggle"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((prev) => !prev)}
          >
            {mobileMenuOpen ? <CloseIcon size={20} /> : <MenuIcon size={20} />}
          </button>
        </div>

        {mobileMenuOpen && (
          <div className="landing-mobile-drawer">
            <a href="#platform" onClick={() => setMobileMenuOpen(false)}>Platform</a>
            <a href="#how-it-works" onClick={() => setMobileMenuOpen(false)}>How It Works</a>
            <a href="#for-students" onClick={() => setMobileMenuOpen(false)}>For Students</a>
            <a href="#for-organizations" onClick={() => setMobileMenuOpen(false)}>For Organizations</a>
            <div style={{ display: 'flex', gap: '0.65rem', marginTop: '0.5rem', flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-small hero-secondary-dark" onClick={onNavigateLogin}>
                Sign In
              </button>
              <button type="button" className="btn btn-small btn-violet" onClick={onNavigateStudentRegister}>
                Get Started
              </button>
            </div>
          </div>
        )}
      </header>

      <main>
        {/* Hero Section */}
        <section className="landing-container landing-hero" aria-labelledby="hero-headline">
          <div>
            <div className="hero-eyebrow">
              <NetworkNodeIcon size={15} />
              <span>AI-Assisted, Deterministic Internship Allocation Engine</span>
            </div>

            <h1 id="hero-headline" className="hero-title">
              Connecting India&apos;s Talent
              <br />
              <span className="hero-title-gradient">to Its Next Opportunity.</span>
            </h1>

            <p className="hero-subtitle">
              An intelligent internship allocation platform connecting students and organizations
              through transparent, data-driven matching — uniting statutory eligibility rules,
              vertical quota preservation, and strategy-proof Deferred Acceptance.
            </p>

            <div className="hero-ctas">
              <button type="button" className="btn btn-lg btn-violet" onClick={onNavigateStudentRegister}>
                Explore Opportunities <ArrowRightIcon size={16} />
              </button>
              <button
                type="button"
                className="btn btn-lg hero-secondary-dark"
                onClick={onNavigateCompanyRegister}
              >
                Register as an Organization
              </button>
            </div>

            <div className="hero-trust-strip">
              <span className="hero-trust-item">
                <ShieldCheckIcon size={15} />
                Deterministic Statutory Checks
              </span>
              <span className="hero-trust-item">
                <CpuIcon size={15} />
                EXP-09 Advisory Scoring
              </span>
              <span className="hero-trust-item">
                <FileAuditIcon size={15} />
                Auditable Run Snapshots
              </span>
            </div>
          </div>

          {/* Interactive-style SVG Pipeline & Matching Network Illustration */}
          <div className="hero-visual-card" aria-label="Allocation Architecture Preview">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
              <span style={{ fontSize: '0.78rem', fontWeight: 700, letterSpacing: '0.06em', color: '#a5b4fc', textTransform: 'uppercase' }}>
                Allocation Pipeline Architecture
              </span>
              <span style={{ fontSize: '0.74rem', padding: '0.2rem 0.55rem', borderRadius: 999, background: 'rgba(21, 155, 114, 0.2)', color: '#6ee7b7', fontWeight: 600 }}>
                Quota-Preserving
              </span>
            </div>

            <svg
              viewBox="0 0 440 270"
              width="100%"
              role="img"
              aria-label="Illustration of candidates connecting through eligibility, EXP-09 scoring, and quota-aware deferred acceptance to partner organizations"
            >
              <defs>
                <linearGradient id="pmis-edge-grad" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#4263EB" />
                  <stop offset="100%" stopColor="#7857F5" />
                </linearGradient>
                <linearGradient id="pmis-node-bg" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#1d2b53" />
                  <stop offset="100%" stopColor="#121b35" />
                </linearGradient>
              </defs>

              {/* Connecting Curves */}
              <path d="M96 54 C155 54, 155 135, 200 135" stroke="url(#pmis-edge-grad)" strokeWidth="2" fill="none" opacity="0.7" />
              <path d="M96 135 C150 135, 150 135, 200 135" stroke="#5c7cfa" strokeWidth="2" fill="none" opacity="0.85" />
              <path d="M96 216 C155 216, 155 135, 200 135" stroke="url(#pmis-edge-grad)" strokeWidth="2" fill="none" opacity="0.7" />

              <path d="M240 135 C295 135, 295 66, 344 66" stroke="url(#pmis-edge-grad)" strokeWidth="2.2" fill="none" opacity="0.85" />
              <path d="M240 135 C295 135, 295 135, 344 135" stroke="#38d9a9" strokeWidth="2.2" fill="none" opacity="0.9" />
              <path d="M240 135 C295 135, 295 204, 344 204" stroke="#b197fc" strokeWidth="2" fill="none" opacity="0.7" />

              {/* Left Column: Candidate Nodes */}
              {[
                { y: 34, label: 'Candidate A', sub: 'Eligible • Rank 1..5' },
                { y: 115, label: 'Candidate B', sub: 'OBC_NCL • Rank 1..5' },
                { y: 196, label: 'Candidate C', sub: 'SC / EWS • Rank 1..5' },
              ].map((item) => (
                <g key={item.label}>
                  <rect x="12" y={item.y} width="98" height="40" rx="9" fill="url(#pmis-node-bg)" stroke="rgba(148,163,184,0.3)" />
                  <text x="22" y={item.y + 17} fill="#ffffff" fontSize="10.5" fontWeight="700">{item.label}</text>
                  <text x="22" y={item.y + 30} fill="#94a3b8" fontSize="8.5">{item.sub}</text>
                </g>
              ))}

              {/* Center Engine Core */}
              <circle cx="220" cy="135" r="44" fill="rgba(66,99,235,0.16)" className="network-pulse-ring" />
              <circle cx="220" cy="135" r="34" fill="#172347" stroke="#5c7cfa" strokeWidth="2" />
              <text x="220" y="131" textAnchor="middle" fill="#ffffff" fontSize="10" fontWeight="800">PMIS CORE</text>
              <text x="220" y="144" textAnchor="middle" fill="#a5b4fc" fontSize="8">DA + Quotas</text>

              {/* Right Column: Organization Compartments */}
              {[
                { y: 46, label: 'Partner Org 01', sub: 'GEN / Open Merit', color: '#60a5fa' },
                { y: 115, label: 'Partner Org 02', sub: 'Quota Seat Matched', color: '#34d399' },
                { y: 184, label: 'Partner Org 03', sub: 'Auditable Offer Wave', color: '#c084fc' },
              ].map((item) => (
                <g key={item.label}>
                  <rect x="330" y={item.y} width="98" height="40" rx="9" fill="url(#pmis-node-bg)" stroke={item.color} strokeOpacity="0.55" />
                  <text x="340" y={item.y + 17} fill="#ffffff" fontSize="10.5" fontWeight="700">{item.label}</text>
                  <text x="340" y={item.y + 30} fill="#cbd5e1" fontSize="8.5">{item.sub}</text>
                </g>
              ))}
            </svg>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
                gap: '0.65rem',
                marginTop: '1rem',
                paddingTop: '1rem',
                borderTop: '1px solid rgba(148, 163, 184, 0.16)',
                fontSize: '0.78rem',
              }}
            >
              <div>
                <div style={{ color: '#94a3b8' }}>Compatibility</div>
                <strong style={{ color: '#ffffff' }}>12 Non-Demographic Features</strong>
              </div>
              <div>
                <div style={{ color: '#94a3b8' }}>Allocation Rule</div>
                <strong style={{ color: '#ffffff' }}>Open Merit First + Category Quotas</strong>
              </div>
              <div>
                <div style={{ color: '#94a3b8' }}>Snapshots</div>
                <strong style={{ color: '#ffffff' }}>SHA-256 Tamper-Evident</strong>
              </div>
            </div>
          </div>
        </section>

        {/* Platform Overview */}
        <section id="platform" className="landing-section landing-section-alt">
          <div className="landing-container">
            <div className="landing-section-head">
              <div className="landing-section-kicker">Platform Overview</div>
              <h2 className="landing-section-title">
                Structured allocation built for scale, accountability, and clarity.
              </h2>
              <p className="landing-section-desc">
                Manual internship screening creates bottlenecks, opaque rejections, and quota accounting
                errors. PMIS separates deterministic eligibility from advisory ML scoring inside an
                auditable workflow.
              </p>
            </div>

            <div className="dark-card-grid">
              <article className="dark-card">
                <div className="dark-card-icon"><ShieldCheckIcon size={20} /></div>
                <h3>Deterministic Eligibility Gate</h3>
                <p>
                  Evaluates statutory rules (age 21–24, family income ceiling, education tier floor,
                  non-government employment, and institution type) before matching begins.
                </p>
              </article>

              <article className="dark-card">
                <div className="dark-card-icon"><CpuIcon size={20} /></div>
                <h3>Advisory EXP-09 Compatibility</h3>
                <p>
                  CatBoost compatibility model scores skill overlap, education margin, role-family
                  fit, experience, and distance using strictly non-demographic features.
                </p>
              </article>

              <article className="dark-card">
                <div className="dark-card-icon"><NetworkNodeIcon size={20} /></div>
                <h3>Quota-Aware Deferred Acceptance</h3>
                <p>
                  Executes open-merit-first matching with vertical category compartments (GEN, OBC_NCL,
                  SC, ST, EWS) and explicit Case B / Case C policies.
                </p>
              </article>

              <article className="dark-card">
                <div className="dark-card-icon"><LockIcon size={20} /></div>
                <h3>Role-Isolated Portal Workflows</h3>
                <p>
                  Dedicated workspaces for Candidates, Partner Organizations (with Admin approval),
                  Scheme Administrators, and System Auditors.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section id="how-it-works" className="landing-section">
          <div className="landing-container">
            <div className="landing-section-head">
              <div className="landing-section-kicker">How It Works</div>
              <h2 className="landing-section-title">Five transparent stages from registration to offer.</h2>
              <p className="landing-section-desc">
                Every stage persists verifiable state in PostgreSQL and keeps snapshot inputs immutable
                during execution.
              </p>
            </div>

            <div className="landing-steps-grid">
              {[
                {
                  step: '1',
                  title: 'Student Registration',
                  body: 'Create a Candidate account with academic details and complete statutory onboarding inside the Student Portal.',
                },
                {
                  step: '2',
                  title: 'Eligibility & Compatibility',
                  body: 'EligibilityEngine verifies statutory eligibility per internship while EXP-09 computes advisory compatibility.',
                },
                {
                  step: '3',
                  title: 'Preference Submission',
                  body: 'Candidates rank up to 5 eligible internship preferences cleanly before snapshot lock.',
                },
                {
                  step: '4',
                  title: 'Intelligent Allocation',
                  body: 'Background workers acquire fenced PostgreSQL leases and execute Gale-Shapley matching with validation.',
                },
                {
                  step: '5',
                  title: 'Offer Management',
                  body: 'Matched candidates review explanations, acceptance deadlines, and atomically accept or decline offers.',
                },
              ].map((item) => (
                <div key={item.step} className="landing-step-card">
                  <div className="landing-step-num">{item.step}</div>
                  <h3 style={{ fontSize: '1rem', margin: '0 0 0.45rem' }}>{item.title}</h3>
                  <p style={{ margin: 0, fontSize: '0.86rem', color: '#94a3b8' }}>{item.body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* AI-Powered Allocation & Transparency */}
        <section className="landing-section landing-section-alt">
          <div className="landing-container">
            <div className="landing-dual-grid">
              <div className="dark-card" style={{ padding: '2rem' }}>
                <div className="landing-section-kicker">AI-Powered Allocation</div>
                <h2 style={{ margin: '0 0 0.75rem', fontSize: '1.5rem' }}>
                  Advisory ML Scoring Meets Strategy-Proof Matching
                </h2>
                <p style={{ color: '#cbd5e1', fontSize: '0.94rem', margin: '0 0 1.25rem' }}>
                  Candidate preference rank never lowers an applicant&apos;s priority score inside an
                  internship&apos;s queue (<code>w_pref = 0</code>). Students can rank their true top
                  choices without strategic penalty.
                </p>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', fontSize: '0.88rem', color: '#94a3b8' }}>
                  <div><strong style={{ color: '#fff' }}>Compatibility Scoring:</strong> Evaluates skills, education margin, role family, and location without using social category, income, or gender.</div>
                  <div><strong style={{ color: '#fff' }}>Preference-Based Matching:</strong> Respects up to 5 ranked candidate preferences and internship seat limits.</div>
                  <div><strong style={{ color: '#fff' }}>Quota-Aware Allocation:</strong> Assigns open merit (GEN) seats before category compartments, supporting approved Case B de-reservation.</div>
                </div>
              </div>

              <div className="dark-card" style={{ padding: '2rem' }}>
                <div className="landing-section-kicker">Transparency &amp; Traceability</div>
                <h2 style={{ margin: '0 0 0.75rem', fontSize: '1.5rem' }}>
                  Traceable Outcomes Without Overstated Claims
                </h2>
                <p style={{ color: '#cbd5e1', fontSize: '0.94rem', margin: '0 0 1.25rem' }}>
                  Every allocation run produces a structured validation audit and candidate-level
                  explanation narrative showing why each ranked preference succeeded or was rejected.
                </p>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', fontSize: '0.88rem', color: '#94a3b8' }}>
                  <div><strong style={{ color: '#fff' }}>Immutable Input Snapshots:</strong> Post-snapshot edits never mutate an in-flight allocation run.</div>
                  <div><strong style={{ color: '#fff' }}>Explicit Policy Scope:</strong> Vertical category quotas (GEN/OBC_NCL/SC/ST/EWS) are enforced; horizontal reservations (Women, PwD) are flagged as deferred.</div>
                  <div><strong style={{ color: '#fff' }}>Role-Scoped Audit Access:</strong> Candidates inspect only their own explanation; organizations view only their own roster.</div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Separate Student & Organization Sections */}
        <section className="landing-section">
          <div className="landing-container">
            <div className="landing-dual-grid">
              <div id="for-students" className="landing-persona-card">
                <div>
                  <div className="dark-card-icon"><GraduationCapIcon size={20} /></div>
                  <h2 style={{ margin: '0 0 0.6rem', fontSize: '1.55rem' }}>For Students</h2>
                  <p style={{ color: '#cbd5e1', margin: '0 0 1rem', fontSize: '0.94rem' }}>
                    Complete onboarding once, check statutory eligibility per listing before applying,
                    submit ranked preferences, and respond to offers with full decision explanations.
                  </p>
                  <ul className="landing-persona-list">
                    <li>Real-time statutory eligibility breakdown per internship.</li>
                    <li>Guided ranked preference builder (1 to 5 choices).</li>
                    <li>Dedicated Offer Management with acceptance deadlines.</li>
                  </ul>
                </div>
                <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-primary" onClick={onNavigateStudentRegister}>
                    Register as Student <ArrowRightIcon size={15} />
                  </button>
                  <button type="button" className="btn hero-secondary-dark" onClick={onNavigateLogin}>
                    Student Sign In
                  </button>
                </div>
              </div>

              <div id="for-organizations" className="landing-persona-card">
                <div>
                  <div className="dark-card-icon"><BuildingIcon size={20} /></div>
                  <h2 style={{ margin: '0 0 0.6rem', fontSize: '1.55rem' }}>For Organizations</h2>
                  <p style={{ color: '#cbd5e1', margin: '0 0 1rem', fontSize: '0.94rem' }}>
                    Register your company, obtain Scheme Administrator approval, publish quota-configured
                    internships, and export your organization&apos;s allocated candidate roster.
                  </p>
                  <ul className="landing-persona-list">
                    <li>Strict tenant isolation scoped to your Organization ID.</li>
                    <li>Vertical quota allocation breakdown per internship opening.</li>
                    <li>Live allocated candidate roster &amp; CSV export.</li>
                  </ul>
                </div>
                <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-violet" onClick={onNavigateCompanyRegister}>
                    Register Organization <ArrowRightIcon size={15} />
                  </button>
                  <button type="button" className="btn hero-secondary-dark" onClick={onNavigateLogin}>
                    Company Sign In
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Final CTA */}
        <section className="landing-section landing-section-alt">
          <div className="landing-container">
            <div className="landing-cta-banner">
              <div>
                <h2 style={{ margin: '0 0 0.4rem', fontSize: '1.65rem' }}>
                  Ready to access the PMIS Allocation Platform?
                </h2>
                <p style={{ margin: 0, color: '#cbd5e1' }}>
                  Register a candidate or organization account, or sign in with your verified credentials.
                </p>
              </div>
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                <button type="button" className="btn btn-lg btn-primary" onClick={onNavigateStudentRegister}>
                  Get Started
                </button>
                <button type="button" className="btn btn-lg hero-secondary-dark" onClick={onNavigateLogin}>
                  Sign In
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div
          className="landing-container"
          style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '1rem' }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <BrandMarkIcon size={24} />
            <span>
              <strong style={{ color: '#f8fafc' }}>PMIS Allocation Engine</strong> · SIH25033
            </span>
          </div>
          <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap' }}>
            <span>Vertical Quota Engine: Deferred Acceptance</span>
            <span>ML Compatibility: Advisory EXP-09</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
