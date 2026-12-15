export type Merchant = {
  id: string
  auth_user_id: string | null
  owner_name: string
  business_name: string
  business_type: string
  phone: string
  email: string | null
  preferred_language: string
  city: string | null
  state: string | null
  status: string
  created_at: string
  updated_at: string
}

export type MerchantCreate = Pick<Merchant, 'owner_name' | 'business_name' | 'business_type' | 'phone' | 'email' | 'preferred_language' | 'city' | 'state'>
export type MerchantUpdate = Partial<MerchantCreate>

export type ConsentType = 'payment_event_processing' | 'restocking_detection' | 'invoice_processing' | 'insurance_offer_notifications'
export type ConsentRecord = {
  id: string
  merchant_id: string
  consent_type: ConsentType
  purpose: string
  status: 'granted' | 'revoked'
  consent_text_version: string
  granted_at: string
  revoked_at: string | null
  created_at: string
}
export type CurrentConsent = {
  consent_type: ConsentType
  purpose: string
  status: 'not_granted' | 'granted' | 'revoked'
  current_record: ConsentRecord | null
}
