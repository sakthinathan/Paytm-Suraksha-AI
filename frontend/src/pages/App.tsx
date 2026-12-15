import { useState } from 'react'
import { ArrowDownLeft, ArrowUpRight, Bell, ChevronDown, CircleHelp, Clock3, Coins, ShieldCheck, Sparkles, Store, WalletCards } from 'lucide-react'
import { createMerchant } from '../services/api'
import type { Merchant } from '../types/merchant'

export default function App() {
  const [merchant, setMerchant] = useState<Merchant | null>(() => {
    const saved = localStorage.getItem('suraksha-merchant')
    return saved ? JSON.parse(saved) as Merchant : null
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function onboard(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true); setError('')
    const form = new FormData(event.currentTarget)
    try {
      const created = await createMerchant({
        display_name: String(form.get('name')), phone: String(form.get('phone')),
        business_name: String(form.get('business')), preferred_language: 'en',
      })
      localStorage.setItem('suraksha-merchant', JSON.stringify(created))
      setMerchant(created)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not create demo profile. Is the API running?')
    } finally { setBusy(false) }
  }

  if (!merchant) return <main className="welcome-shell">
    <div className="welcome-card">
      <Brand />
      <div className="welcome-copy"><span className="eyebrow">MADE FOR YOUR EVERYDAY</span><h1>A little more<br/><em>peace of mind.</em></h1><p>See how timely stock protection could fit into your business journey.</p></div>
      <form className="onboard-form" onSubmit={onboard}>
        <label>Your name<input name="name" placeholder="e.g. Asha Rao" required maxLength={120}/></label>
        <label>Business name<input name="business" placeholder="e.g. Asha Stores" required maxLength={160}/></label>
        <label>Mobile number<input name="phone" inputMode="tel" placeholder="10-digit mobile number" required pattern="\+?\d{10,15}"/></label>
        {error && <p className="error-message" role="alert">{error}</p>}
        <button className="primary-button" disabled={busy}>{busy ? 'Creating profile…' : 'Continue to dashboard'} <ArrowUpRight size={18}/></button>
        <p className="privacy-note"><ShieldCheck size={15}/> Your information stays within this demo.</p>
      </form>
      <DemoNote/>
    </div>
  </main>

  return <div className="app-shell">
    <aside className="sidebar"><Brand/><div className="sidebar-label">WORKSPACE</div><button className="nav-item active"><span className="nav-icon"><Store size={18}/></span> Overview</button><button className="nav-item" disabled><span className="nav-icon"><WalletCards size={18}/></span> My protection <span className="soon">SOON</span></button><button className="nav-item" disabled><span className="nav-icon"><Clock3 size={18}/></span> Activity <span className="soon">SOON</span></button><div className="sidebar-bottom"><button className="nav-item" disabled><CircleHelp size={18}/> Help & support</button><div className="profile-mini"><div className="avatar">{merchant.display_name.slice(0,1)}</div><div><b>{merchant.display_name}</b><span>{merchant.business_name}</span></div><ChevronDown size={16}/></div></div></aside>
    <main className="main-area"><header className="topbar"><div><span className="crumb">Workspace</span><span className="crumb-slash">/</span><b>Overview</b></div><div className="topbar-right"><span className="demo-pill"><span/> Prototype mode</span><button className="icon-button" aria-label="Notifications"><Bell size={18}/><i/></button><div className="avatar small">{merchant.display_name.slice(0,1)}</div></div></header>
      <section className="dashboard-content"><div className="greeting-row"><div><p className="date-label">TUESDAY, 15 DECEMBER 2026</p><h1>Good morning, {merchant.display_name.split(' ')[0]} <span>✳</span></h1><p className="subtitle">Here’s what’s happening with your business today.</p></div><button className="outline-button" onClick={() => {localStorage.removeItem('suraksha-merchant');setMerchant(null)}}>Switch demo profile</button></div>
        <div className="hero-card"><div className="hero-orb orb-one"/><div className="hero-orb orb-two"/><div className="hero-copy"><span className="hero-tag"><Sparkles size={14}/> A SAFER WAY TO RESTOCK</span><h2>Protection that meets<br/>you <em>in the moment.</em></h2><p>When a purchase event is detected, discover a relevant stock protection offer. You stay in control at every step.</p><button className="hero-button" disabled>Explore how it works <ArrowUpRight size={17}/></button></div><div className="hero-art"><div className="art-circle"><div className="shield-art"><ShieldCheck size={42}/></div><span className="art-spark spark-a">✦</span><span className="art-spark spark-b">✧</span><div className="art-card"><span>STOCK COVER</span><b>Ready when you are</b><div className="art-line"/></div></div></div></div>
        <div className="section-heading"><div><h2>Your business at a glance</h2><p>Simple insights to help you stay prepared.</p></div><span className="updated-label"><span/> DEMO DATA</span></div>
        <div className="stats-grid"><article className="stat-card"><div className="stat-top"><span>Business balance</span><span className="stat-icon mint"><WalletCards size={17}/></span></div><strong>₹ 24,850<span className="masked">.00</span></strong><div className="stat-foot"><span className="trend"><ArrowUpRight size={14}/> 8.2%</span> <span>vs. last month</span></div></article><article className="stat-card"><div className="stat-top"><span>Money in</span><span className="stat-icon blue"><ArrowDownLeft size={17}/></span></div><strong>₹ 18,420</strong><div className="stat-foot"><span className="trend"><ArrowUpRight size={14}/> 12.4%</span> <span>this month</span></div></article><article className="stat-card"><div className="stat-top"><span>Money out</span><span className="stat-icon peach"><ArrowUpRight size={17}/></span></div><strong>₹ 8,240</strong><div className="stat-foot"><span className="neutral">On track</span> <span>this month</span></div></article><article className="stat-card"><div className="stat-top"><span>Protection status</span><span className="stat-icon lilac"><ShieldCheck size={17}/></span></div><strong className="unprotected">Not enrolled</strong><div className="stat-foot"><span>Explore an offer when eligible</span></div></article></div>
        <div className="lower-grid"><section className="panel events-panel"><div className="panel-heading"><div><h3>Recent activity</h3><p>Your latest business transactions</p></div><button className="text-link" disabled>View all <ArrowUpRight size={14}/></button></div><div className="activity-row"><span className="event-icon received"><ArrowDownLeft size={17}/></span><div className="activity-desc"><b>Payment received</b><span>Today, 10:42 AM · UPI</span></div><strong className="amount-in">+ ₹ 2,450</strong></div><div className="activity-row"><span className="event-icon sent"><ArrowUpRight size={17}/></span><div className="activity-desc"><b>Supplier payment</b><span>Yesterday, 4:18 PM · UPI</span></div><strong>− ₹ 3,200</strong></div><div className="activity-row"><span className="event-icon received"><ArrowDownLeft size={17}/></span><div className="activity-desc"><b>Payment received</b><span>Yesterday, 11:06 AM · UPI</span></div><strong className="amount-in">+ ₹ 1,180</strong></div><div className="simulated-label">Illustrative sample activity · not connected to payment systems</div></section><section className="panel insight-panel"><div className="insight-top"><span className="insight-icon"><Sparkles size={18}/></span><span className="insight-label">A QUICK NOTE</span></div><h3>Small steps, stronger<br/>foundations.</h3><p>Keep your purchase invoices handy. They can help you understand a relevant protection option when one becomes available.</p><div className="insight-bottom"><span><Coins size={16}/> Built around your business rhythm</span><span className="insight-dots">● ● ●</span></div></section></div>
        <footer className="page-footer"><span>© 2026 Data Nova · Hackathon prototype</span><span>Demo experience · No real insurance or payments</span></footer>
      </section>
    </main>
  </div>
}

function Brand() { return <div className="brand"><div className="brand-mark"><ShieldCheck size={20}/></div><div><b>suraksha<span>ai</span></b><small>BY DATA NOVA</small></div></div> }
function DemoNote() { return <div className="demo-note"><span className="demo-dot"/><span><b>Hackathon prototype</b><br/>Not an official Paytm product. No real insurance is offered.</span></div> }
