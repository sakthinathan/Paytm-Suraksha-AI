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

const WALKTHROUGH_STEPS = [
  {
    id: 'purchases',
    label: '1. Confirmed Purchases (Simulated)',
    summary: 'Demo Kirana Mart confirmed invoice DEMO-INV-2026-001 (Packaged rice, Sunflower oil, Wheat flour). Subtotal ₹20,540 + CGST/SGST ₹1,027 = ₹21,567.',
    tag: 'SIMULATED DEMO DATA',
  },
  {
    id: 'risks',
    label: '2. Potential Risk Signals',
    summary: 'Suraksha Intelligence Engine flags potential exposures: Fire & electrical damage, Flooding & water damage, Theft & burglary, Stock damage. Not an actuarial score.',
    tag: 'POTENTIAL EXPOSURE',
  },
  {
    id: 'recommendation',
    label: '3. Recommendation Rationale',
    summary: 'Matches Merchant Stock Protection in the demo catalogue; explicitly lists missing info (current physical stock valuation, premises security, existing coverage).',
    tag: 'EXPLAINABLE AI',
  },
  {
    id: 'quote',
    label: '4. Illustrative Quote Preview',
    summary: 'Deterministic Decimal engine calculates an indicative non-binding premium and deductible from catalogue rules. Simulated policy lifecycle only; no real coverage.',
    tag: 'NON-BINDING QUOTE',
  },
]

export function LandingPage({ isAuthenticated = false, portalPath = '/merchant' }: Props) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [openFaq, setOpenFaq] = useState<number | null>(0)
  const [walkStep, setWalkStep] = useState(0)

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
              <h1>Protection that understands your business.</h1>
              <p className="landing-hero-lead">
                AI-powered merchant intelligence that transforms everyday business activity into understandable
                insurance recommendations.
              </p>
              <div className="landing-hero-actions">
                <button type="button" className="btn-primary btn-lg" onClick={() => go(isAuthenticated ? portalPath : '/register')}>
                  {isAuthenticated ? 'Enter Merchant Portal' : 'Explore Merchant Protection'} <ArrowRight size={18} />
                </button>
                <a href="#how-it-works" className="btn-secondary btn-lg">
                  See How It Works
                </a>
              </div>
              <p className="landing-hero-note">
                HACKATHON PROTOTYPE · Built by Team DATA NOVA for the Paytm Build for India AI Hackathon.
                Not an official Paytm product; all quotes and policies are simulated.
              </p>
            </div>

            <div className="landing-hero-visual" aria-label="Illustrative merchant dashboard preview">
              <div className="hero-preview-header">
                <div>
                  <span className="eyebrow">SIMULATED MERCHANT INTELLIGENCE PREVIEW</span>
                  <strong>Demo Kirana Mart · Protection Overview</strong>
                </div>
                <StatusBadge tone="info">AI + Deterministic</StatusBadge>
              </div>
              <div className="hero-preview-metrics">
                <div className="hero-metric-box">
                  <small>Invoice Intelligence</small>
                  <strong>₹20,540 + ₹1,027 GST</strong>
                  <span>Grand total ₹21,567 · Confirmed</span>
                </div>
                <div className="hero-metric-box">
                  <small>Potential Risk Signals</small>
                  <strong>Stock &amp; Fire Exposure</strong>
                  <span>Historical purchases ≠ current stock</span>
                </div>
              </div>
              <div className="hero-preview-card">
                <div className="hero-preview-row">
                  <Sparkles size={16} />
                  <span>Suraksha Intelligence Engine</span>
                  <StatusBadge tone="success">Catalogue Matched</StatusBadge>
                </div>
                <p>
                  &ldquo;Confirmed purchases include packaged groceries and cooking oil. Merchant Stock Protection may
                  be relevant—confirm current stock value and premises details before previewing a quote.&rdquo;
                </p>
                <div className="hero-preview-footer">
                  <span>DEMO ONLY · NON-BINDING PREVIEW</span>
                  <span>No active coverage</span>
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

        <section className="landing-section" id="problem">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">THE REAL-WORLD PROBLEM</span>
              <h2>Why small merchants struggle with business insurance discovery</h2>
              <p>Small retailers manage daily stock and supplier payments without clear guidance on protection.</p>
            </div>
            <div className="landing-cards-grid">
              {[
                { title: 'Insurance is difficult to understand', desc: 'Policy wording, deductibles, and exclusions are often dense and hard to compare.' },
                { title: 'Unclear which risks matter', desc: 'Kirana and retail owners may not know how fire, water damage, burglary, or spoilage apply to their shop.' },
                { title: 'Disconnected from business activity', desc: 'Supplier invoices and restocking cycles rarely connect to protection discovery.' },
                { title: 'Hidden exclusions & eligibility gaps', desc: 'Merchants discover missing information or exclusions too late without guided explanation.' },
              ].map(item => (
                <article className="landing-feature-card" key={item.title}>
                  <h3>{item.title}</h3>
                  <p>{item.desc}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-alt" id="how-it-works">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">HOW SURAKSHA AI WORKS</span>
              <h2>Seven transparent steps from invoice upload to informed merchant decision</h2>
              <p>Every stage respects explicit merchant consent and separates AI understanding from deterministic rules.</p>
            </div>
            <div className="landing-steps-grid">
              {[
                { step: '01', title: 'Merchant uploads invoice', desc: 'Private upload (PDF, JPEG, or PNG) with explicit v2-multi-ai consent.' },
                { step: '02', title: 'AI extracts & reconciles', desc: 'OpenAI primary + Gemini fallback extract line items, taxes, and Decimal totals.' },
                { step: '03', title: 'Merchant reviews & confirms', desc: 'Extracted values remain suggestions until the merchant edits and confirms them.' },
                { step: '04', title: 'Intelligence identifies exposures', desc: 'Suraksha Intelligence Engine links confirmed purchases to potential business risks.' },
                { step: '05', title: 'AI explains protection options', desc: 'Multilingual Copilot & RAG cite authorized demo catalogue terms and missing info.' },
                { step: '06', title: 'Deterministic quote preview', desc: 'Backend rules calculate non-binding indicative premiums and What-If scenarios.' },
                { step: '07', title: 'Informed merchant decision', desc: 'Explore or dismiss options with full auditability and zero forced purchase.' },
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

        <section className="landing-section" id="ai-capabilities">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">INTELLIGENCE CAPABILITIES</span>
              <h2>Working AI &amp; deterministic capabilities built into suraksh(AI)</h2>
              <p>Every capability below links directly to an implemented feature in the application.</p>
            </div>
            <div className="landing-cards-grid">
              {[
                { icon: <FileSearch size={20} />, title: 'AI Invoice Intelligence', desc: 'Multimodal extraction with OpenAI + Gemini fallback, Decimal subtotal/GST reconciliation, and mandatory human review.' },
                { icon: <TrendingUp size={20} />, title: 'Merchant Protection Intelligence Engine', desc: 'Normalizes confirmed purchases, payment signals, and restocking insights without confusing purchases with current stock.' },
                { icon: <Shield size={20} />, title: 'Explainable Risk Graph', desc: 'Visualizes evidence → business activity → potential exposure → insurance category → matching demo product.' },
                { icon: <PackageCheck size={20} />, title: 'Moment-of-Need Recommendations', desc: 'Surfaces relevant protection categories with rationale, exclusions, and missing merchant inputs.' },
                { icon: <Bot size={20} />, title: 'Multilingual Merchant Copilot', desc: 'Supports English, Tamil, Hindi, Kannada, Malayalam, and Telugu using plain, everyday language.' },
                { icon: <Sparkles size={20} />, title: 'What-If Insurance Simulator', desc: 'Calculates illustrative deductible and loss outcomes against actual demo catalogue rules, or states limitations clearly.' },
                { icon: <Lock size={20} />, title: 'Insurance Document Intelligence (RAG)', desc: 'Retrieves authorized demo catalogue & guide sections with explicit citations and abstains when unsupported.' },
              ].map(cap => (
                <article className="landing-feature-card" key={cap.title}>
                  <div className="landing-icon-box">{cap.icon}</div>
                  <h3>{cap.title}</h3>
                  <p>{cap.desc}</p>
                  <button type="button" className="text-button grant-button" onClick={() => go(isAuthenticated ? portalPath : '/login')}>
                    Open in portal →
                  </button>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-alt" id="walkthrough">
          <div className="landing-container">
            <div className="landing-section-head">
              <span className="eyebrow">INTERACTIVE PRODUCT WALKTHROUGH · SIMULATED DATA</span>
              <h2>Sample journey: Demo Kirana Mart</h2>
              <p>Step through how synthetic confirmed purchases become grounded, non-binding protection insights.</p>
            </div>
            <div className="landing-faq-wrap">
              <div className="prompt-chips" role="tablist" aria-label="Walkthrough steps">
                {WALKTHROUGH_STEPS.map((st, idx) => (
                  <button
                    key={st.id}
                    type="button"
                    role="tab"
                    aria-selected={walkStep === idx}
                    className={`prompt-chip ${walkStep === idx ? 'active' : ''}`}
                    onClick={() => setWalkStep(idx)}
                  >
                    {st.label}
                  </button>
                ))}
              </div>
              <article className="landing-feature-card" style={{ marginTop: 12 }}>
                <StatusBadge tone="warning">{WALKTHROUGH_STEPS[walkStep].tag}</StatusBadge>
                <h3 style={{ marginTop: 8 }}>{WALKTHROUGH_STEPS[walkStep].label}</h3>
                <p>{WALKTHROUGH_STEPS[walkStep].summary}</p>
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
              <h3>Help merchants understand protection before they need it.</h3>
              <p>Sign in or create an account to explore the complete Merchant Protection Intelligence prototype.</p>
              <div className="landing-hero-actions">
                <button type="button" className="btn-primary" onClick={() => go(isAuthenticated ? portalPath : '/register')}>
                  Enter Merchant Portal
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
