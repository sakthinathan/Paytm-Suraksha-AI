import { Bell, BookOpen, Bot, FileText, HelpCircle, ShieldCheck, SlidersHorizontal, Sparkles } from 'lucide-react'
import { DemoDisclaimerBanner, StatusBadge } from './ui'

export function AccountSettingsView({
  displayName,
  businessName,
  role,
  email,
  city,
  isLocal,
  onManageConsent,
  onViewProfile,
}: {
  displayName: string
  businessName?: string
  role: 'Merchant' | 'Consumer' | 'Admin'
  email?: string | null
  city?: string | null
  isLocal: boolean
  onManageConsent?: () => void
  onViewProfile?: () => void
}) {
  return (
    <div className="settings-stack">
      <section className="panel-card">
        <div className="panel-head">
          <div>
            <span className="eyebrow">ACCOUNT INFORMATION</span>
            <h3>Your Account Details</h3>
          </div>
          <StatusBadge tone="info">{role}</StatusBadge>
        </div>
        <dl className="settings-dl">
          <div><dt>Display Name</dt><dd>{displayName}</dd></div>
          {businessName ? <div><dt>Business Name</dt><dd>{businessName}</dd></div> : null}
          {email ? <div><dt>Email</dt><dd>{email}</dd></div> : null}
          {city ? <div><dt>City</dt><dd>{city}</dd></div> : null}
          <div><dt>Portal Role</dt><dd>{role}</dd></div>
        </dl>
        {onViewProfile ? (
          <div>
            <button type="button" className="btn-secondary btn-sm" onClick={onViewProfile}>
              View / edit profile
            </button>
          </div>
        ) : null}
      </section>

      <section className="panel-card">
        <div className="panel-head">
          <div>
            <span className="eyebrow">SECURITY &amp; SESSION</span>
            <h3>Authentication Method</h3>
          </div>
          <StatusBadge tone={isLocal ? 'warning' : 'success'}>
            {isLocal ? 'Local development identity' : 'Supabase Auth'}
          </StatusBadge>
        </div>
        <p className="muted">
          Sessions are authenticated via {isLocal ? 'explicitly enabled local development mode' : 'Supabase Auth with automatic token refresh'}.
          Access tokens and internal secrets are never displayed in account settings.
        </p>
        {onManageConsent ? (
          <div>
            <button type="button" className="outline-button" onClick={onManageConsent}>
              <ShieldCheck size={16} /> Open Consent preferences
            </button>
          </div>
        ) : null}
      </section>

      <section className="panel-card">
        <div className="panel-head">
          <div>
            <span className="eyebrow">PREFERENCES</span>
            <h3>Display &amp; Notification Preferences</h3>
          </div>
          <StatusBadge tone="neutral">Planned</StatusBadge>
        </div>
        <div className="planned-prefs-grid">
          <div className="planned-pref-item">
            <SlidersHorizontal size={16} aria-hidden="true" />
            <div>
              <strong>Display preferences (theme &amp; language persistence)</strong>
              <p className="muted">Unavailable in this hackathon prototype — persistent user-level theme settings are planned.</p>
            </div>
          </div>
          <div className="planned-pref-item">
            <Bell size={16} aria-hidden="true" />
            <div>
              <strong>Email &amp; SMS notification delivery</strong>
              <p className="muted">Unavailable — no live email/SMS notification channel is connected in this prototype.</p>
            </div>
          </div>
        </div>
      </section>

      <DemoDisclaimerBanner />
    </div>
  )
}

export function HelpSupportView({ role }: { role: 'Merchant' | 'Consumer' | 'Admin' }) {
  return (
    <div className="settings-stack">
      <DemoDisclaimerBanner
        title="INDEPENDENT HACKATHON PROTOTYPE · DATA NOVA"
        message="This help page covers the suraksh(AI) hackathon prototype built by Team DATA NOVA. It is not an official Paytm product and provides no real insurance or payment support channels."
      />

      {role === 'Merchant' ? (
        <section className="panel-card">
          <div className="panel-head">
            <div>
              <span className="eyebrow">MERCHANT PORTAL GUIDE</span>
              <h3>Step-by-Step Demo Workflow</h3>
            </div>
            <BookOpen size={18} aria-hidden="true" />
          </div>
          <div className="help-guide-grid">
            <article className="help-guide-card">
              <h4>1. Consent &amp; Profile</h4>
              <p>Complete your Merchant Profile and grant explicit, purpose-specific consents before running simulations or AI processing. You can revoke any consent anytime.</p>
            </article>
            <article className="help-guide-card">
              <h4>2. Synthetic Payment Events</h4>
              <p>Use the Event Simulator to create demo supplier payments (no real money moves). Events stay scoped to your merchant account.</p>
            </article>
            <article className="help-guide-card">
              <h4>3. Restocking Detection</h4>
              <p>Deterministic rules evaluate payment category, amount thresholds, and rolling limits to identify potential restocking signals.</p>
            </article>
            <article className="help-guide-card">
              <h4>4. Upload &amp; Review Invoices</h4>
              <p>Upload synthetic PDF/JPEG/PNG invoices to private storage, run AI extraction, inspect every extracted field, correct if needed, and explicitly confirm.</p>
            </article>
            <article className="help-guide-card">
              <h4>5. Illustrative Quote Previews</h4>
              <p>Select an illustrative product and confirmed invoice to run deterministic eligibility and Decimal quote math. All previews are non-binding.</p>
            </article>
            <article className="help-guide-card">
              <h4>6. Merchant AI Assistant</h4>
              <p>Ask questions about your invoices, restocking signals, quote terms, and consents. Answers use only your authorized merchant context.</p>
            </article>
          </div>
        </section>
      ) : null}

      {role === 'Consumer' ? (
        <section className="panel-card">
          <div className="panel-head">
            <div>
              <span className="eyebrow">CONSUMER PORTAL · PHASE 2</span>
              <h3>Educational &amp; Demo Experience</h3>
            </div>
            <Bot size={18} aria-hidden="true" />
          </div>
          <p className="muted">
            The Consumer Portal is a Phase 2 educational placeholder for individuals and families exploring protection terminology,
            consent controls, and the Consumer AI Assistant. No personal, health, life, or accident insurance products are offered.
          </p>
        </section>
      ) : null}

      {role === 'Admin' ? (
        <section className="panel-card">
          <div className="panel-head">
            <div>
              <span className="eyebrow">ADMIN OPERATIONS</span>
              <h3>Privacy-Safe Monitoring</h3>
            </div>
            <ShieldCheck size={18} aria-hidden="true" />
          </div>
          <p className="muted">
            Admins monitor aggregated metrics, AI provider health, invoice extraction statuses (without full invoice contents or PII),
            and append-only audit logs. API keys and secrets are never exposed.
          </p>
        </section>
      ) : null}

      <section className="panel-card">
        <div className="panel-head">
          <div>
            <span className="eyebrow">DISCLOSURES</span>
            <h3>Understanding DEMO / SIMULATED / NON-BINDING</h3>
          </div>
          <Sparkles size={18} aria-hidden="true" />
        </div>
        <ul className="help-list">
          <li><strong>DEMO:</strong> Synthetic merchant events, sample invoices, and illustrative products are for hackathon demonstration only.</li>
          <li><strong>SIMULATED:</strong> Simulated policy records do not represent issued insurance policies or active coverage.</li>
          <li><strong>NON-BINDING:</strong> Indicative quote previews are deterministic estimates, not insurer-approved offers or contracts.</li>
        </ul>
      </section>

      <section className="panel-card">
        <div className="panel-head">
          <div>
            <span className="eyebrow">TROUBLESHOOTING</span>
            <h3>Common Questions</h3>
          </div>
          <HelpCircle size={18} aria-hidden="true" />
        </div>
        <div className="help-guide-grid">
          <article className="help-guide-card">
            <h4><FileText size={15} /> Login &amp; Session</h4>
            <p>If your session expires, sign in again via Supabase Auth. Switching browser tabs does not sign you out.</p>
          </article>
          <article className="help-guide-card">
            <h4><HelpCircle size={15} /> API Connectivity</h4>
            <p>On free-tier cloud hosting, the first API request after idle may take 30–60 seconds while the backend wakes up. Click Retry if a request times out.</p>
          </article>
          <article className="help-guide-card">
            <h4><FileText size={15} /> Invoice Uploads</h4>
            <p>Ensure the file is a valid PDF, JPEG, or PNG under the 10 MB / 10-page limit and that invoice processing consent is granted.</p>
          </article>
        </div>
      </section>
    </div>
  )
}
