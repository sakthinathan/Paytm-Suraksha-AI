import { useState } from 'react'
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  FileSearch,
  Lock,
  Menu,
  PackageCheck,
  Shield,
  Sparkles,
  TrendingUp,
  Truck,
  X,
} from 'lucide-react'
import { BrandLockup } from '../components/BrandLockup'
import { DemoDisclaimerBanner, StatusBadge } from '../components/ui'
import { navigate } from '../utils/router'

type Props = {
  isAuthenticated?: boolean
  portalPath?: string
}

const FAQS = [
  {
    q: 'Is suraksh(AI) an official Paytm insurance product?',
    a: 'No. suraksh(AI) is an independent hackathon prototype created by Team DATA NOVA for the Paytm Build for India AI Hackathon. It is not an official Paytm product, does not collect premiums, and does not issue real insurance policies.',
  },
  {
    q: 'How does AI fit into the merchant protection workflow?',
    a: 'Multimodal AI extracts structured line items, taxes, and supplier details from uploaded invoices, and LLM intelligence explains restocking signals and product terms in plain language. Deterministic business rules always control eligibility, quote math, consent checks, and simulated policy state.',
  },
  {
    q: 'Can AI approve an insurance policy or change my premium?',
    a: 'Never. Quote calculations use deterministic Decimal formulas and approved product rules. AI explanations only summarize grounded merchant context and product rules—they cannot bind coverage or override underwriting.',
  },
  {
    q: 'How is my merchant data and consent handled?',
    a: 'Every processing stage requires explicit, purpose-specific consent. Nothing is preselected, and you can grant or revoke consent at any time with an append-only audit trail.',
  },
]

export function LandingPage({ isAuthenticated = false, portalPath = '/merchant' }: Props) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [openFaq, setOpenFaq] = useState<number | null>(0)

  function go(path: string) {
    setMobileMenuOpen(false)
    navigate(path)
  }

  return (
    <div className="landing-page" id="home">
      <header className="landing-header">
        <div className="landing-container landing-header-inner">
          <a
            href="/"
            className="landing-brand-link"
            onClick={e => {
              e.preventDefault()
              go('/')
            }}
          >
            <BrandLockup tone="light" />
          </a>

          <nav className="landing-nav" aria-label="Primary navigation">
            <a href="#home">Home</a>
            <a href="#how-it-works">How it works</a>
            <a href="#ai-capabilities">AI capabilities</a>
            <a href="#protection-solutions">Protection solutions</a>
            <a href="#about">About</a>
          </nav>

          <div className="landing-header-actions">
            {isAuthenticated ? (
              <button type="button" className="btn-primary" onClick={() => go(portalPath)}>
                Open Portal <ArrowRight size={16} />
              </button>
            ) : (
              <>
                <button type="button" className="btn-ghost" onClick={() => go('/login')}>
                  Sign In
                </button>
                <button type="button" className="btn-primary" onClick={() => go('/register')}>
                  Get Started <ArrowRight size={16} />
                </button>
              </>
            )}
            <button
              type="button"
              className="btn-icon landing-mobile-toggle"
              aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
              onClick={() => setMobileMenuOpen(v => !v)}
            >
              {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
            </button>
          </div>
        </div>

        {mobileMenuOpen ? (
          <div className="landing-mobile-drawer">
            <a href="#home" onClick={() => setMobileMenuOpen(false)}>Home</a>
            <a href="#how-it-works" onClick={() => setMobileMenuOpen(false)}>How it works</a>
            <a href="#ai-capabilities" onClick={() => setMobileMenuOpen(false)}>AI capabilities</a>
            <a href="#protection-solutions" onClick={() => setMobileMenuOpen(false)}>Protection solutions</a>
            <a href="#about" onClick={() => setMobileMenuOpen(false)}>About</a>
            <div className="landing-mobile-cta">
              {isAuthenticated ? (
                <button type="button" className="btn-primary" onClick={() => go(portalPath)}>
                  Open Portal
                </button>
              ) : (
                <>
                  <button type="button" className="btn-secondary" onClick={() => go('/login')}>
                    Sign In
                  </button>
                  <button type="button" className="btn-primary" onClick={() => go('/register')}>
                    Get Started
                  </button>
                </>
              )}
            </div>
          </div>
        ) : null}
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-container landing-hero-grid">
            <div className="landing-hero-copy">
              <div className="landing-pill-row">
                <StatusBadge tone="info">AI-FIRST FINTECH PROTOTYPE</StatusBadge>
                <StatusBadge tone="warning">DEMO / NON-BINDING</StatusBadge>
              </div>
              <h1>Intelligent protection for every merchant.</h1>
              <p className="landing-hero-lead">
                Understand your business better with AI-powered invoice intelligence, restocking insights and simpler
                protection experiences.
              </p>
              <div className="landing-hero-actions">
                <button type="button" className="btn-primary btn-lg" onClick={() => go(isAuthenticated ? portalPath : '/register')}>
                  {isAuthenticated ? 'Go to Dashboard' : 'Get Started'} <ArrowRight size={18} />
                </button>
                <a href="#how-it-works" className="btn-secondary btn-lg">
                  Explore how it works
                </a>
              </div>
              <p className="landing-hero-note">
                Built by Team DATA NOVA for the Paytm Build for India AI Hackathon. Deterministic rules govern all
                eligibility, quotes, and consent checks.
              </p>
            </div>

            <div className="landing-hero-visual" aria-label="Illustrative merchant dashboard preview">
              <div className="hero-preview-header">
                <div>
                  <span className="eyebrow">ILLUSTRATIVE WORKSPACE PREVIEW</span>
                  <strong>Merchant Intelligence Snapshot</strong>
                </div>
                <StatusBadge tone="info">AI + Deterministic</StatusBadge>
              </div>
              <div className="hero-preview-metrics">
                <div className="hero-metric-box">
                  <small>Restocking Signal</small>
                  <strong>Supplier Batch Detected</strong>
                  <span>Consent-gated · Rule matched</span>
                </div>
                <div className="hero-metric-box">
                  <small>Invoice AI</small>
                  <strong>Line Items Extracted</strong>
                  <span>Human confirmation required</span>
                </div>
              </div>
              <div className="hero-preview-card">
                <div className="hero-preview-row">
                  <Sparkles size={16} />
                  <span>AI Explanation</span>
                  <StatusBadge tone="success">Grounded</StatusBadge>
                </div>
                <p>
                  &ldquo;Confirmed invoice covers wholesale electronics restocking. Merchant Stock Protection may be
                  relevant for inventory in store; indicative preview only.&rdquo;
                </p>
                <div className="hero-preview-footer">
                  <span>INDICATIVE / NON-BINDING PREVIEW</span>
                  <span>No real coverage</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="landing-disclaimer-strip">
          <div className="landing-container">
            <DemoDisclaimerBanner
              title="HACKATHON PROTOTYPE · NO REAL INSURANCE OR PAYMENTS"
              message="suraksh(AI) is an independent prototype by Team DATA NOVA, not an official Paytm application. All insurance products, quotes, and simulated policies shown are illustrative and non-binding."
            />
          </div>
        </section>

        <section className="landing-section" id="how-it-works">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">HOW IT WORKS</span>
              <h2>Five transparent stages from merchant activity to explainable protection</h2>
              <p>Every stage respects explicit merchant consent and separates AI understanding from deterministic rules.</p>
            </div>
            <div className="landing-steps-grid">
              {[
                { step: '01', title: 'Merchant activity & invoices', desc: 'Consented payment events and uploaded supplier invoices establish real business context.' },
                { step: '02', title: 'AI-powered document understanding', desc: 'Multimodal AI extracts supplier details, invoice numbers, line items, taxes, and flags missing fields.' },
                { step: '03', title: 'Merchant restocking intelligence', desc: 'Deterministic rules detect restocking signals while LLMs explain purchasing patterns clearly.' },
                { step: '04', title: 'Explainable protection options', desc: 'Review illustrative Merchant Stock or Goods-in-Transit options with clear exclusions.' },
                { step: '05', title: 'Indicative quote preview', desc: 'Deterministic Decimal math calculates non-binding indicative premiums and simulated lifecycle history.' },
              ].map(item => (
                <article className="landing-step-card" key={item.step}>
                  <span className="landing-step-num">{item.step}</span>
                  <h3>{item.title}</h3>
                  <p>{item.desc}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-alt" id="ai-capabilities">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">AI CAPABILITIES</span>
              <h2>Genuine multimodal and LLM intelligence where it matters</h2>
              <p>AI is essential to understanding documents and explaining protection—never for fabricating quotes or bypassing consent.</p>
            </div>
            <div className="landing-cards-grid">
              <article className="landing-feature-card">
                <div className="landing-icon-box"><FileSearch size={20} /></div>
                <h3>Multimodal invoice intelligence</h3>
                <p>Reads PDF, JPEG, and PNG invoices to extract structured line items, taxes, and totals, reconciling values with Decimal precision before human confirmation.</p>
              </article>
              <article className="landing-feature-card">
                <div className="landing-icon-box"><TrendingUp size={20} /></div>
                <h3>LLM-powered merchant insights</h3>
                <p>Interprets consented payment events and confirmed invoices to summarize restocking patterns, highlight missing context, and suggest practical next steps.</p>
              </article>
              <article className="landing-feature-card">
                <div className="landing-icon-box"><Sparkles size={20} /></div>
                <h3>Context-aware protection explanations</h3>
                <p>Explains why an illustrative product fits, what is covered, what is excluded, and why eligibility passed or failed based strictly on verified records.</p>
              </article>
              <article className="landing-feature-card">
                <div className="landing-icon-box"><Bot size={20} /></div>
                <h3>AI merchant assistant</h3>
                <p>Answers merchant questions about invoices, restocking signals, quote breakdowns, consent, and insurance terminology using only authorized merchant data.</p>
              </article>
            </div>
          </div>
        </section>

        <section className="landing-section" id="protection-solutions">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">PROTECTION SOLUTIONS</span>
              <h2>Illustrative merchant protection categories</h2>
              <p>These are synthetic demo catalogue concepts designed to showcase explainable protection workflows—not active insurance offers.</p>
            </div>
            <div className="landing-products-grid">
              <article className="landing-product-card">
                <div className="landing-product-top">
                  <div className="landing-icon-box"><PackageCheck size={20} /></div>
                  <StatusBadge tone="warning">ILLUSTRATIVE DEMO PRODUCT</StatusBadge>
                </div>
                <h3>Merchant Stock Protection</h3>
                <p>Designed around newly restocked retail inventory backed by supplier payments and confirmed purchase invoices.</p>
                <ul className="landing-list">
                  <li><CheckCircle2 size={16} /> Explains stock coverage scope and sum-insured basis</li>
                  <li><CheckCircle2 size={16} /> Highlights exclusions such as unconfirmed or expired stock</li>
                  <li><CheckCircle2 size={16} /> Indicative, non-binding deterministic quote preview</li>
                </ul>
              </article>
              <article className="landing-product-card">
                <div className="landing-product-top">
                  <div className="landing-icon-box"><Truck size={20} /></div>
                  <StatusBadge tone="warning">ILLUSTRATIVE DEMO PRODUCT</StatusBadge>
                </div>
                <h3>Goods-in-Transit Protection</h3>
                <p>Focused on wholesale shipments moving from suppliers to the merchant&apos;s store following restocking orders.</p>
                <ul className="landing-list">
                  <li><CheckCircle2 size={16} /> Grounded in invoice value and shipment context</li>
                  <li><CheckCircle2 size={16} /> Clear transit exclusions and documentation requirements</li>
                  <li><CheckCircle2 size={16} /> Simulated policy lifecycle tracking for demo review</li>
                </ul>
              </article>
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-alt" id="privacy-consent">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">PRIVACY &amp; CONSENT</span>
              <h2>Merchant-first data governance built into every API call</h2>
            </div>
            <div className="landing-cards-grid">
              {[
                { title: 'Merchant control over consent', desc: 'Nothing is preselected. Merchants explicitly opt into each processing purpose.' },
                { title: 'Purpose-specific permissions', desc: 'Separate toggles for payment events, restocking detection, invoice AI, and offer notifications.' },
                { title: 'Data transparency', desc: 'Clear separation between AI-extracted values, merchant-confirmed records, and deterministic quotes.' },
                { title: 'Instant revocation', desc: 'Revoke any consent at any time with an append-only audit log and immediate backend enforcement.' },
              ].map(item => (
                <article className="landing-feature-card" key={item.title}>
                  <div className="landing-icon-box"><Lock size={20} /></div>
                  <h3>{item.title}</h3>
                  <p>{item.desc}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section" id="faq">
          <div className="landing-container landing-faq-wrap">
            <div className="landing-section-head">
              <span className="eyebrow">FAQ</span>
              <h2>Common questions about suraksh(AI)</h2>
            </div>
            <div className="landing-faq-list">
              {FAQS.map((item, idx) => {
                const open = openFaq === idx
                return (
                  <div className="landing-faq-item" key={item.q}>
                    <button
                      type="button"
                      className="landing-faq-btn"
                      aria-expanded={open}
                      onClick={() => setOpenFaq(open ? null : idx)}
                    >
                      <span>{item.q}</span>
                      <ChevronDown size={18} className={open ? 'rotated' : ''} />
                    </button>
                    {open ? <p className="landing-faq-answer">{item.a}</p> : null}
                  </div>
                )
              })}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-alt" id="about">
          <div className="landing-container landing-about-grid">
            <div>
              <span className="eyebrow">ABOUT SURAKSH(AI)</span>
              <h2>Built by Team DATA NOVA</h2>
              <p>
                suraksh(AI) was engineered for the Paytm Build for India AI Hackathon to demonstrate how Indian SMBs can
                move from manual paperwork to explainable, consent-first protection insights.
              </p>
              <p className="muted">
                Portals include a full Merchant Portal, a separate Phase 2 Consumer Portal architecture, and an internal
                Admin Operational Dashboard—backed by FastAPI, PostgreSQL/SQLite, Supabase Auth, and OpenAI multimodal models.
              </p>
            </div>
            <div className="landing-about-card">
              <Shield size={24} />
              <h3>Ready to explore the prototype?</h3>
              <p>Sign in or create an account to walk through the complete merchant intelligence and simulated protection journey.</p>
              <div className="landing-hero-actions">
                <button type="button" className="btn-primary" onClick={() => go('/register')}>
                  Get Started
                </button>
                <button type="button" className="btn-secondary" onClick={() => go('/login')}>
                  Sign In
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-container landing-footer-inner">
          <div>
            <BrandLockup tone="light" />
            <p className="muted">
              HACKATHON PROTOTYPE · DATA NOVA · Not an official Paytm application or licensed insurer. All quotes are
              INDICATIVE / NON-BINDING and all policies are DEMO / SIMULATED / NO REAL COVERAGE.
            </p>
          </div>
          <div className="landing-footer-links">
            <a href="#how-it-works">How it works</a>
            <a href="#ai-capabilities">AI capabilities</a>
            <a href="#protection-solutions">Solutions</a>
            <a href="#privacy-consent">Privacy</a>
            <a href="https://github.com/sakthinathan/Paytm-Suraksha-AI" target="_blank" rel="noreferrer">
              GitHub Repository
            </a>
          </div>
        </div>
      </footer>
    </div>
  )
}
