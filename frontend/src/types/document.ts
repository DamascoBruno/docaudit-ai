export interface ValidationIssue {
  code: string;
  field: string;
  severity: "error" | "warning";
  message: string;
}

export interface LineItem {
  description: string;
  quantity: number;
  unit_price: number;
  total_price: number;
}

export interface Extraction {
  id: string;
  supplier_name: string | null;
  supplier_cnpj: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  due_date: string | null;
  currency: string;
  subtotal: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  line_items: LineItem[];
  field_confidences: Record<string, number>;
  overall_confidence: number;
  validation_issues: ValidationIssue[];
  provider_used: string;
  updated_at: string;
}

export interface AuditLog {
  id: string;
  actor: string;
  action: string;
  changes: Record<string, unknown>;
  notes: string | null;
  created_at: string;
}

export interface UsageMetric {
  provider: string;
  model_name: string;
  latency_ms: number;
  prompt_tokens: int;
  completion_tokens: int;
  estimated_cost_usd: number;
  created_at: string;
}

type int = number;

export interface DocumentSummary {
  id: string;
  client_name?: string | null;
  filename: string;
  content_type: string;
  file_size: number;
  status:
    | "PENDING"
    | "PROCESSING"
    | "AUTO_APPROVED"
    | "NEEDS_REVIEW"
    | "APPROVED"
    | "REJECTED"
    | "FAILED";
  error_message: string | null;
  created_at: string;
  updated_at: string;
  supplier_name: string | null;
  total_amount: number | null;
  overall_confidence: number | null;
  issues_count: number;
  provider_used: string | null;
}

export interface DocumentDetail {
  id: string;
  filename: string;
  content_type: string;
  file_size: number;
  status: DocumentSummary["status"];
  error_message: string | null;
  created_at: string;
  updated_at: string;
  extraction: Extraction | null;
  audit_logs: AuditLog[];
  usage_metrics: UsageMetric[];
}

export interface DashboardMetrics {
  total_documents: number;
  auto_approved: number;
  needs_review: number;
  approved_by_human: number;
  rejected: number;
  processing_or_pending: number;
  failed: number;
  auto_approval_rate: number;
  avg_latency_ms: number;
  total_estimated_cost_usd: number;
  total_audited_amount?: number;
  at_risk_amount?: number;
  estimated_minutes_saved?: number;
  active_ai_provider: string;
  active_model: string;
  is_ephemeral_storage?: boolean;
  top_validation_issues: { code: string; count: number }[];
}

export interface OverviewResponse {
  metrics: DashboardMetrics;
  documents: DocumentSummary[];
  clients?: string[];
}

export interface BatchUploadError {
  filename: string;
  detail: string;
}

export interface BatchUploadResponse {
  uploaded: DocumentSummary[];
  errors: BatchUploadError[];
}

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  organization_id: string;
  organization_name: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

export interface AuthMeResponse {
  auth_required: boolean;
  user: AuthUser | null;
}
