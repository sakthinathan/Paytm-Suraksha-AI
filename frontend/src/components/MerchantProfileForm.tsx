import { useState, type FormEvent } from 'react'
import type { Merchant, MerchantCreate, MerchantUpdate } from '../types/merchant'

type Props = { initial?: Merchant | null; onSave: (data: MerchantCreate | MerchantUpdate) => Promise<void> }

export function MerchantProfileForm({ initial, onSave }: Props) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const form = new FormData(event.currentTarget)
    const payload = {
      owner_name: String(form.get('owner_name')),
      business_name: String(form.get('business_name')),
      business_type: String(form.get('business_type')),
      phone: String(form.get('phone')),
      email: String(form.get('email')) || null,
      preferred_language: String(form.get('preferred_language')),
      city: String(form.get('city')) || null,
      state: String(form.get('state')) || null,
    }
    try { await onSave(payload) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not save merchant profile.') }
    finally { setBusy(false) }
  }
  return <form className="profile-form" onSubmit={submit}>
    <div className="form-grid">
      <label>Owner name<input name="owner_name" defaultValue={initial?.owner_name ?? ''} required maxLength={120}/></label>
      <label>Business name<input name="business_name" defaultValue={initial?.business_name ?? ''} required maxLength={160}/></label>
      <label>Business type<select name="business_type" defaultValue={initial?.business_type ?? 'retail'}><option value="retail">Retail</option><option value="grocery">Grocery</option><option value="food_beverage">Food & beverage</option><option value="apparel">Apparel</option><option value="other">Other</option></select></label>
      <label>Phone<input name="phone" defaultValue={initial?.phone ?? ''} inputMode="tel" pattern="\+?\d{10,15}" required/></label>
      <label>Email<input name="email" type="email" defaultValue={initial?.email ?? ''} maxLength={254}/></label>
      <label>Preferred language<select name="preferred_language" defaultValue={initial?.preferred_language ?? 'en'}><option value="en">English</option><option value="hi">हिन्दी</option><option value="ta">தமிழ்</option><option value="te">తెలుగు</option><option value="kn">ಕನ್ನಡ</option><option value="bn">বাংলা</option></select></label>
      <label>City<input name="city" defaultValue={initial?.city ?? ''} maxLength={120}/></label>
      <label>State<input name="state" defaultValue={initial?.state ?? ''} maxLength={120}/></label>
    </div>
    {error && <p className="error-message" role="alert">{error}</p>}
    <button className="primary-button profile-save" disabled={busy}>{busy ? 'Saving…' : initial ? 'Save profile' : 'Create merchant profile'}</button>
  </form>
}
