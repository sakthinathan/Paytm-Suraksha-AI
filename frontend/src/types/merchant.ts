export type Merchant = {
  id: string
  display_name: string
  phone: string
  business_name: string
  preferred_language: string
  status: string
  created_at: string
}

export type MerchantCreate = Pick<Merchant, 'display_name' | 'phone' | 'business_name' | 'preferred_language'>
