from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LineItemSchema(BaseModel):
    description: str = Field(..., description="Descricao do item ou servico")
    quantity: float = Field(1.0, ge=0, description="Quantidade")
    unit_price: float = Field(0.0, ge=0, description="Valor unitario")
    total_price: float = Field(0.0, ge=0, description="Valor total da linha")


class FieldConfidencesSchema(BaseModel):
    supplier_name: float = Field(0.9, ge=0.0, le=1.0)
    supplier_cnpj: float = Field(0.9, ge=0.0, le=1.0)
    invoice_number: float = Field(0.9, ge=0.0, le=1.0)
    issue_date: float = Field(0.9, ge=0.0, le=1.0)
    due_date: float = Field(0.9, ge=0.0, le=1.0)
    total_amount: float = Field(0.9, ge=0.0, le=1.0)


class ExtractedInvoiceSchema(BaseModel):
    """Strict structured output contract enforced on the LLM."""

    is_financial_document: bool = Field(
        True,
        description="True apenas se o arquivo for realmente uma nota fiscal, fatura, boleto ou recibo financeiro. False para fotos aleatórias, memes ou documentos não fiscais.",
    )
    document_type: str = Field(
        "nota_fiscal",
        description="Tipo identificado do documento (ex: nota_fiscal, fatura, recibo, nao_fiscal)",
    )
    supplier_name: str | None = Field(None, description="Razao social ou nome do fornecedor")
    supplier_cnpj: str | None = Field(None, description="CNPJ do fornecedor (ex: 11.222.333/0001-81)")
    invoice_number: str | None = Field(None, description="Numero da nota fiscal ou fatura")
    issue_date: str | None = Field(None, description="Data de emissao no formato YYYY-MM-DD")
    due_date: str | None = Field(None, description="Data de vencimento no formato YYYY-MM-DD")
    currency: str = Field("BRL", description="Moeda (ex: BRL, USD)")
    subtotal: float | None = Field(None, description="Subtotal antes de impostos")
    tax_amount: float | None = Field(0.0, description="Total de impostos")
    total_amount: float | None = Field(None, description="Valor total da nota")
    line_items: list[LineItemSchema] = Field(default_factory=list)
    field_confidences: FieldConfidencesSchema = Field(default_factory=FieldConfidencesSchema)


class ValidationIssueSchema(BaseModel):
    code: str
    field: str
    severity: Literal["error", "warning"]
    message: str


class ExtractionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    supplier_name: str | None
    supplier_cnpj: str | None
    invoice_number: str | None
    issue_date: str | None
    due_date: str | None
    currency: str
    subtotal: float | None
    tax_amount: float | None
    total_amount: float | None
    line_items: list[dict]
    field_confidences: dict[str, float]
    overall_confidence: float
    validation_issues: list[dict]
    provider_used: str
    updated_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor: str
    action: str
    changes: dict
    notes: str | None
    created_at: datetime


class UsageMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: str
    model_name: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    created_at: datetime


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    client_name: str | None = None
    filename: str
    content_type: str
    file_size: int
    status: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    supplier_name: str | None = None
    total_amount: float | None = None
    overall_confidence: float | None = None
    issues_count: int = 0
    provider_used: str | None = None


class DocumentDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    client_name: str | None = None
    filename: str
    content_type: str
    file_size: int
    status: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    extraction: ExtractionOut | None
    audit_logs: list[AuditLogOut]
    usage_metrics: list[UsageMetricOut]


class ReviewDecisionIn(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    actor: str = Field("analista@docaudit.ai", min_length=2, max_length=120)
    notes: str | None = None
    supplier_name: str | None = None
    supplier_cnpj: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    due_date: str | None = None
    subtotal: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None


class DashboardMetricsOut(BaseModel):
    total_documents: int
    auto_approved: int
    needs_review: int
    approved_by_human: int
    rejected: int
    processing_or_pending: int
    failed: int
    auto_approval_rate: float
    avg_latency_ms: float
    total_estimated_cost_usd: float
    total_audited_amount: float = 0.0
    at_risk_amount: float = 0.0
    estimated_minutes_saved: int = 0
    active_ai_provider: str
    active_model: str
    is_ephemeral_storage: bool = False
    top_validation_issues: list[dict]


class OverviewOut(BaseModel):
    metrics: DashboardMetricsOut
    documents: list[DocumentSummaryOut]
    clients: list[str] = Field(default_factory=list)


class BatchUploadErrorOut(BaseModel):
    filename: str
    detail: str


class BatchUploadOut(BaseModel):
    uploaded: list[DocumentSummaryOut]
    errors: list[BatchUploadErrorOut]


class RegisterIn(BaseModel):
    organization_name: str = Field(..., min_length=2, max_length=160)
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class AuthUserOut(BaseModel):
    id: str
    name: str
    email: str
    organization_id: str
    organization_name: str


class AuthTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUserOut


class AuthMeOut(BaseModel):
    auth_required: bool
    user: AuthUserOut | None = None
