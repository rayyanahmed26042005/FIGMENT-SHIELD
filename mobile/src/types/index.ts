import type {NavigatorScreenParams} from '@react-navigation/native';

// Decision Outcomes
export type Decision = 'ALLOW' | 'CHALLENGE' | 'BLOCK';

// Device Information
export interface DeviceInfo {
  device_id: string;
  device_model: string;
  os: string;
  app_version: string;
}

// Network Information
export interface NetworkInfo {
  ip_hash: string;
  network_type: string;
  carrier: string;
}

// Location Information
export interface LocationInfo {
  city: string;
  state: string;
  lat: number | null;
  lon: number | null;
}

// Pre-confirmation Interaction Telemetry (Backend Schema)
export interface InteractionInfo {
  confirmation_dwell_time_ms: number;
  amount_entry_duration_ms: number;
  largest_pause_during_amount_entry_ms: number;
  amount_edit_count: number;
  recipient_change_count: number;
  back_navigation_count: number;
  retry_attempt_count: number;
  warning_dismissed: boolean;
  recipient_verified_before_payment: boolean;
}

// Full Transaction Request (matches Backend TransactionRequest schema)
export interface TransactionRequest {
  transaction_id: string;
  user_id: string;
  sender_vpa: string;
  receiver_vpa: string;
  merchant_name: string;
  merchant_category: string;
  amount: number;
  currency: string;
  payment_mode: string;
  timestamp: string;
  bank: string;
  device: DeviceInfo;
  network: NetworkInfo;
  location: LocationInfo;
  interaction: InteractionInfo;
  receiver_in_contacts: boolean | null;
  receiver_phone: string | null;
  message: string;
}

// 4 Agent Scores
export interface AgentScores {
  pattern: number;
  behavior: number;
  network: number;
  biometric: number;
}

// Explainability Reason Detail
export interface ReasonDetail {
  agent: string;
  reason: string;
}

// Agent Contribution breakdown
export interface AgentContribution {
  raw_score: number;
  weight: number;
  contribution: number;
}

// Weighted Contributions
export interface WeightedContributions {
  agents: Record<string, AgentContribution>;
  weighted_subtotal: number;
  rule_bonus: number;
  final_risk_score: number;
}

// Risk Explanation
export interface RiskExplanation {
  summary: string;
  decision: Decision;
  risk_score: number;
  primary_driver: string | null;
  top_reasons: ReasonDetail[];
  agent_breakdown: Record<string, AgentContribution>;
  weighted_subtotal: number;
  rule_bonus: number;
  rules_triggered: string[];
  contact_context: Record<string, unknown>;
  recommended_action: string;
}

// Full Backend Fraud Analysis Response
export interface FraudAnalysisResponse {
  transaction_id: string;
  decision: Decision;
  risk_score: number;
  latency_ms: number;
  agent_scores: AgentScores;
  reasons: ReasonDetail[];
  rule_bonus: number;
  rules_triggered: string[];
  weighted_contributions?: WeightedContributions | null;
  explanation?: RiskExplanation | null;
  model_version: string;
}

// Backend Health Response
export interface HealthResponse {
  status: string;
  mongodb: string;
  redis: string;
  neo4j: string;
  version: string;
  behavior_model_version: string;
}

// Parsed UPI URI data
export interface ParsedUpiData {
  pa: string;
  pn: string;
  am: string;
  tn: string;
  mc: string;
  tr: string;
}

// Installed UPI Application Info
export interface UpiApp {
  packageName: string;
  name: string;
  activity: string;
}

// Payment Sources
export type PaymentSource = 'qr_scan' | 'payment_link' | 'manual_upi' | 'deep_link';

// Active Payment Session
export interface PaymentSession {
  receiverVpa: string;
  receiverName: string;
  merchantName: string;
  amount: number;
  note: string;
  source: PaymentSource;
  qrSource?: string | null;
  linkDomain?: string | null;
  /** Original hosted gateway URL. It is opened only after FIGMENT decides. */
  paymentUrl?: string | null;
}

// Additional Behavioral Telemetry captured by Behavior Agent
export interface BehaviourTelemetry {
  totalTypingDurationMs: number;
  backspaceCount: number;
  correctionCount: number;
  focusChangeCount: number;
  reviewDurationMs: number;
  idlePausesMs: number[];
  receiverEditCount: number;
  noteEditCount: number;
  screenRevisitCount: number;
  pasteCount: number;
  keystrokes: {key: string; timestamp: number}[];
}

// Transaction Record stored locally in MMKV
export interface TransactionRecord {
  transaction_id: string;
  receiver_vpa: string;
  merchant_name: string;
  amount: number;
  decision: Decision;
  risk_score: number;
  timestamp: string;
  reasons: ReasonDetail[];
  agent_scores: AgentScores;
  message?: string;
  payment_source?: PaymentSource;
}

// Navigation Param Lists
export type TabParamList = {
  Home: undefined;
  Scan: undefined;
  Activity: undefined;
  Profile: undefined;
};

export type RootStackParamList = {
  MainTabs: NavigatorScreenParams<TabParamList>;
  PayManual: {prefillVpa?: string; prefillName?: string; prefillAmount?: number} | undefined;
  PaymentLink: {prefillUrl?: string} | undefined;
  PaymentReview: {
    session: PaymentSession;
    telemetryData?: InteractionInfo;
    preloadedAnalysis?: FraudAnalysisResponse;
  };
  Decision: {
    decision: Decision;
    response: FraudAnalysisResponse;
    session: PaymentSession;
  };
  TransactionDetail: {
    transaction: TransactionRecord;
  };
  Developer: undefined;
};
