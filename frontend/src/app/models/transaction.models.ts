/** Transaction API models. API dates are serialized as ISO-8601 strings. */
export type ISODateString = string;
export type ISODateTimeString = string;

export type TransactionStatus = 'All' | 'Open' | 'Closed';
export type PaymentMethod = 'PoS' | 'BankTransfer' | 'Paystack' | 'Cash';

export interface TransactionUser {
  id: number;
  username: string;
  person_id?: number | null;
  person?: {
    id: number;
    first_name?: string | null;
    last_name?: string | null;
  } | null;
}

export interface TransactionPayment {
  id?: number | null;
  user_id?: number | null;
  payment_date?: ISODateString | null;
  payment_time?: ISODateTimeString | null;
  amount: number;
  transaction_id?: number | null;
  payment_method: PaymentMethod;
}

export interface TransactionSalesPriceCode {
  id?: number | null;
  selling_price?: number | null;
  buying_price?: number | null;
}

export interface TransactionSalesPackage {
  id?: number | null;
  product_id?: number | null;
  package_container?: string | null;
  sales_price_code_id?: number | null;
  sales_price_code?: TransactionSalesPriceCode | null;
}

export interface TransactionProduct {
  id?: number | null;
  manufacturer?: string | null;
  brand_name?: string | null;
  product_name: string;
  product_desc?: string | null;
}

export interface TransactionSale {
  id: number;
  package_id?: number | null;
  transaction_id?: number | null;
  sale_service_id?: number | null;
  per_package_sales_code_id?: number | null;
  quantity?: number | null;
  product_id?: number | null;
  package?: TransactionSalesPackage | null;
  product?: TransactionProduct | null;
}

export interface TransactionServiceItem {
  service_id?: number;
  service_type?: string;
  service_name?: string;
  price?: number;
  price_code?: number;
  ext_turn_around_time?: number;
  [key: string]: unknown;
}

export interface TransactionSalesServices {
  id?: number;
  client_id?: number;
  transaction_id?: number;
  referral_id?: number | null;
  booking_status?: string | null;
  lab_booking_completion?: number;
  sales: TransactionSale[];
  lab_services?: TransactionServiceItem[];
  consultation_services?: TransactionServiceItem[];
  dispensary_services?: TransactionServiceItem[];
  enrollment?: TransactionServiceItem[];
}

export interface TransactionReferral {
  id?: number | null;
  transaction_id: number;
  referral_id: number;
  status?: string | null;
  referral?: {
    id: number;
    person_id?: number;
  } | null;
}

export interface TransactionPackage {
  id?: number | null;
  transaction_id: number;
  package_id: number;
  package?: Record<string, unknown> | null;
}

export interface Transaction {
  id: number;
  transaction_date?: ISODateString | null;
  transaction_time?: ISODateTimeString | null;
  discount: number;
  referral_id?: number | null;
  transaction_status?: TransactionStatus | null;
  user_id: number;
  user: TransactionUser;
  payment: TransactionPayment[];
  sales_services: TransactionSalesServices | null;
  referred_transaction?: TransactionReferral | null;
  package_transactions: TransactionPackage[];
}

export interface TransactionListResponse {
  data: Transaction[];
  total: number;
}

export interface TransactionResponse {
  data: Transaction | Record<string, never>;
  error: boolean;
  msg: string;
}

export interface CreateTransaction {
  discount: number;
  branch_id: number;
  referral_id?: number | null;
  user_id: number;
}
