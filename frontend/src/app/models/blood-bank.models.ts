/**
 * Blood-bank API models.
 *
 * Date/time values are ISO-8601 strings in JSON. Nullable database columns
 * are required on read responses (but can contain null) and are generally
 * optional on create/update payloads.
 */
export type ISODateTimeString = string;

export enum BloodGroup {
  A = 'A',
  B = 'B',
  AB = 'AB',
  O = 'O',
}

export enum RhFactor {
  POS = 'POS',
  NEG = 'NEG',
}

export enum DonorStatus {
  ACTIVE = 'ACTIVE',
  TEMP_DEFERRED = 'TEMP_DEFERRED',
  PERM_DEFERRED = 'PERM_DEFERRED',
  INACTIVE = 'INACTIVE',
}

export enum DonationType {
  WHOLE_BLOOD = 'WHOLE_BLOOD',
  PLATELETS_APHERESIS = 'PLATELETS_APHERESIS',
  PLASMA_APHERESIS = 'PLASMA_APHERESIS',
  DOUBLE_RED_CELLS = 'DOUBLE_RED_CELLS',
}

export enum DonationStatus {
  STARTED = 'STARTED',
  COMPLETED = 'COMPLETED',
  ABORTED = 'ABORTED',
  DISCARDED = 'DISCARDED',
}

export enum UnitStatus {
  QUARANTINE = 'QUARANTINE',
  AVAILABLE = 'AVAILABLE',
  RESERVED = 'RESERVED',
  ISSUED = 'ISSUED',
  TRANSFUSED = 'TRANSFUSED',
  EXPIRED = 'EXPIRED',
  DISCARDED = 'DISCARDED',
  RETURNED = 'RETURNED',
}

export enum UrgencyLevel {
  ROUTINE = 'ROUTINE',
  URGENT = 'URGENT',
  EMERGENCY = 'EMERGENCY',
}

/** Generic helpers for the API's generated create and PATCH schemas. */
export type CreatePayload<
  Model,
  Required extends keyof Model,
  Omitted extends keyof Model,
> = Pick<Model, Required> & Partial<Omit<Model, Required | Omitted>>;

export type UpdatePayload<Model, Immutable extends keyof Model> = Partial<
  Omit<Model, Immutable>
>;

export interface BloodBank {
  id: number;
  name: string;
  location_description: string | null;
  business_branch_id: number | null;
  equipment_type: string | null;
  min_temp_c: number;
  max_temp_c: number;
  capacity_units: number;
  is_active: boolean;
  is_deleted: boolean | null;
}

export type CreateBloodBank = CreatePayload<
  BloodBank,
  'name' | 'min_temp_c' | 'max_temp_c' | 'capacity_units',
  'id' | 'is_deleted'
>;
export type UpdateBloodBank = UpdatePayload<BloodBank, 'id' | 'is_deleted'>;

export interface TemperatureLog {
  log_id: number;
  location_id: number | null;
  recorded_at: ISODateTimeString;
  temperature_c: number;
  is_excursion: boolean;
  recorded_by: number;
}

export type CreateTemperatureLog = CreatePayload<
  TemperatureLog,
  'recorded_at' | 'temperature_c' | 'is_excursion' | 'recorded_by',
  'log_id'
>;
export type UpdateTemperatureLog = UpdatePayload<TemperatureLog, 'log_id'>;

/**
 * The backend currently types this column as DonationStatus, despite also
 * declaring DonorStatus. BloodDonor.status therefore uses DonationStatus.
 */
export interface BloodDonor {
  id: number;
  client_id: number | null;
  blood_group: BloodGroup;
  rh_factor: RhFactor;
  status: DonationStatus;
  verified_bg_rh: string | null;
  is_deleted: boolean | null;
}

export type CreateBloodDonor = CreatePayload<
  BloodDonor,
  'blood_group' | 'rh_factor' | 'status',
  'id' | 'is_deleted'
>;
export type UpdateBloodDonor = UpdatePayload<BloodDonor, 'id' | 'is_deleted'>;

export interface BloodRequest {
  id: number;
  client_id: number | null;
  blood_group: BloodGroup;
  rh_factor: RhFactor;
  requested_by: number | null;
  urgency_level: UrgencyLevel;
  status: DonationStatus;
  clinical_indication: string | null;
  requested_at: ISODateTimeString;
  needed_by: ISODateTimeString;
  is_deleted: boolean | null;
}

export type CreateBloodRequest = CreatePayload<
  BloodRequest,
  | 'blood_group'
  | 'rh_factor'
  | 'urgency_level'
  | 'status'
  | 'requested_at'
  | 'needed_by',
  'id' | 'is_deleted'
>;
export type UpdateBloodRequest = UpdatePayload<
  BloodRequest,
  'id' | 'is_deleted'
>;

export interface BloodRequestItem {
  item_id: number;
  request_id: number | null;
  component_type_id: number | null;
  abo_group: BloodGroup;
  rh_factor: RhFactor;
  quantity: number;
  require_irradiated: boolean;
  require_leukoreduced: boolean;
  require_cmv_negative: boolean;
}

export type CreateBloodRequestItem = CreatePayload<
  BloodRequestItem,
  | 'abo_group'
  | 'rh_factor'
  | 'quantity'
  | 'require_irradiated'
  | 'require_leukoreduced'
  | 'require_cmv_negative',
  'item_id'
>;
export type UpdateBloodRequestItem = UpdatePayload<
  BloodRequestItem,
  'item_id'
>;

export interface BloodDonation {
  id: number;
  appointment_id: number | null;
  donation_type: DonationType;
  status: DonationStatus;
  collected_at: ISODateTimeString;
  volume_ml: number;
  drive_id: number | null;
  collected_by: number;
  bag_lot_number: string;
  adverse_reaction: boolean | null;
  reaction_notes: string | null;
  is_deleted: boolean | null;
}

export type CreateBloodDonation = CreatePayload<
  BloodDonation,
  'donation_type' | 'status' | 'collected_at' | 'volume_ml' | 'bag_lot_number',
  'id' | 'is_deleted' | 'collected_by'
>;
export type UpdateBloodDonation = UpdatePayload<
  BloodDonation,
  'id' | 'is_deleted' | 'collected_by'
>;

export interface BloodUnit {
  id: number;
  blood_group: BloodGroup;
  rh_factor: RhFactor;
  volume_ml: number;
  status: UnitStatus;
  collected_at: ISODateTimeString;
  expires_at: ISODateTimeString;
  donation_id: number | null;
  component_type_id: number | null;
  bank_id: number | null;
  is_deleted: boolean | null;
}

export type CreateBloodUnit = CreatePayload<
  BloodUnit,
  | 'blood_group'
  | 'rh_factor'
  | 'volume_ml'
  | 'status'
  | 'collected_at'
  | 'expires_at',
  'id' | 'is_deleted'
>;
export type UpdateBloodUnit = UpdatePayload<BloodUnit, 'id' | 'is_deleted'>;

export interface BloodComponentType {
  component_type_id: number;
  code: string;
  name: string;
  shelf_life_days: number;
  storage_temp_min_c: number;
  storage_temp_max_c: number;
  default_volume_ml: number;
}

export type CreateBloodComponentType = CreatePayload<
  BloodComponentType,
  | 'code'
  | 'name'
  | 'shelf_life_days'
  | 'storage_temp_min_c'
  | 'storage_temp_max_c'
  | 'default_volume_ml',
  'component_type_id'
>;
export type UpdateBloodComponentType = UpdatePayload<
  BloodComponentType,
  'component_type_id'
>;

export interface BloodCrossmatch {
  id: number;
  request_id: number | null;
  donor_id: number | null;
  recipient_id: number | null;
  unit_id: number | null;
  performed_at: ISODateTimeString;
  method: string;
  note: string | null;
  is_compatible: boolean;
  performed_by: number | null;
  blood_unit: BloodUnit | null;
  performed_by_user: {
    id: number;
    username: string;
    person_id: number | null;
  } | null;
  is_deleted: boolean | null;
}

export type CreateBloodCrossmatch = CreatePayload<
  BloodCrossmatch,
  'performed_at' | 'method' | 'is_compatible',
  'id' | 'is_deleted' | 'performed_by'
>;
export type UpdateBloodCrossmatch = UpdatePayload<
  BloodCrossmatch,
  'id' | 'is_deleted' | 'performed_by'
>;

export interface DonorScreening {
  id: number;
  donor_id: number | null;
  screening_date: ISODateTimeString;
  appointment_id: number | null;
  screened_by: number | null;
  screened_at: ISODateTimeString;
  is_eligible: boolean;
  ineligible_reason: string | null;
  vitals_checked: boolean;
  test_booking_id: number | null;
  is_deleted: boolean | null;
}

export type CreateDonorScreening = CreatePayload<
  DonorScreening,
  | 'screening_date'
  | 'screened_at'
  | 'is_eligible'
  | 'vitals_checked',
  'id' | 'is_deleted'
>;
export type UpdateDonorScreening = UpdatePayload<
  DonorScreening,
  'id' | 'is_deleted'
>;

export interface BloodIssue {
  issue_id: number;
  request_id: number | null;
  issued_by: number | null;
  issued_at: ISODateTimeString;
  received_by: string | null;
  transport_temp_c: number | null;
  notes: string | null;
  items: BloodIssueItem[];
}

export type CreateBloodIssue = CreatePayload<
  BloodIssue,
  'issued_at' | 'items',
  'issue_id' | 'issued_by'
>;
export type UpdateBloodIssue = UpdatePayload<
  BloodIssue,
  'issue_id' | 'issued_by'
>;

export interface BloodIssueItem {
  issue_item_id: number;
  issue_id: number | null;
  unit_id: number | null;
  returned_at: ISODateTimeString | null;
  return_reason: string | null;
}

export type CreateBloodIssueItem = CreatePayload<
  BloodIssueItem,
  never,
  'issue_item_id'
>;
export type UpdateBloodIssueItem = UpdatePayload<
  BloodIssueItem,
  'issue_item_id'
>;

export interface BloodTransfusion {
  transfusion_id: number;
  issue_item_id: number | null;
  patient_id: number | null;
  started_at: ISODateTimeString;
  ended_at: ISODateTimeString;
  administered_by: number | null;
  outcome_notes: string | null;
}

export type CreateBloodTransfusion = CreatePayload<
  BloodTransfusion,
  'started_at' | 'ended_at',
  'transfusion_id'
>;
export type UpdateBloodTransfusion = UpdatePayload<
  BloodTransfusion,
  'transfusion_id'
>;

export interface BloodTransfusionReaction {
  reaction_id: number;
  transfusion_id: number | null;
  reaction_type: string;
  severity: string;
  reported_at: ISODateTimeString;
  reported_by: number | null;
  description: string | null;
  investigation_notes: string | null;
  is_closed: boolean;
}

export type CreateBloodTransfusionReaction = CreatePayload<
  BloodTransfusionReaction,
  'reaction_type' | 'severity' | 'reported_at',
  'reaction_id'
>;
export type UpdateBloodTransfusionReaction = UpdatePayload<
  BloodTransfusionReaction,
  'reaction_id'
>;

export interface BloodStockTransfer {
  transfer_id: number;
  from_facility_id: number | null;
  to_facility_id: number | null;
  initiated_by: number | null;
  initiated_at: ISODateTimeString;
  status: string;
  received_at: ISODateTimeString | null;
  received_by: number | null;
}

export type CreateBloodStockTransfer = CreatePayload<
  BloodStockTransfer,
  'initiated_at' | 'status',
  'transfer_id'
>;
export type UpdateBloodStockTransfer = UpdatePayload<
  BloodStockTransfer,
  'transfer_id'
>;

export interface BloodStockTransferItem {
  id: number;
  transfer_id: number;
  unit_id: number;
}

export type CreateBloodStockTransferItem = CreatePayload<
  BloodStockTransferItem,
  'transfer_id' | 'unit_id',
  'id'
>;
export type UpdateBloodStockTransferItem = Record<string, never>;

export interface BloodBankAuditLog {
  audit_id: number;
  staff_id: number | null;
  action: string;
  table_name: string;
  record_id: number;
  old_values: string | null;
  new_values: string | null;
  ip_address: string | null;
  user_agent: string | null;
  created_at: ISODateTimeString;
}

/** Query parameters shared by every list endpoint. */
export interface BloodBankListParams {
  skip?: number;
  limit?: number;
}

/** Resource names used by the /api/blood-bank endpoints. */
export type BloodBankResource =
  | 'banks'
  | 'temperature-logs'
  | 'donors'
  | 'requests'
  | 'request-items'
  | 'donations'
  | 'units'
  | 'component-types'
  | 'crossmatches'
  | 'donor-screenings'
  | 'issues'
  | 'issue-items'
  | 'transfusions'
  | 'transfusion-reactions'
  | 'stock-transfers'
  | 'stock-transfer-items'
  | 'audit-logs';
