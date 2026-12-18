import json
import os
from collections import Counter
from typing import Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.models.document import (
    AuditLog,
    Document,
    DocumentStatus,
    LLMUsageMetric,
)
from app.schemas.document import (
    DashboardMetricsOut,
    DocumentDetailOut,
    DocumentSummaryOut,
    ExtractedInvoiceSchema,
    FieldConfidencesSchema,
    LineItemSchema,
    ReviewDecisionIn,
)
from app.services.processor import process_document_pipeline
from app.services.storage import get_storage_service
from app.services.validator import validate_extraction

router = APIRouter(prefix="/api", tags=["documents"])

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/svg+xml",
    "text/plain",
    "text/html",
}


async def _dispatch_processing(document_id: str, background_tasks: BackgroundTasks) -> None:
    settings = get_settings()
    if settings.queue_backend == "redis":
        from app.worker.tasks import enqueue_document_redis

        await enqueue_document_redis(document_id)
    elif os.environ.get("VERCEL") == "1":
        # In serverless environments, execute inline before the lambda freezes
        await process_document_pipeline(document_id)
    else:
        background_tasks.add_task(process_document_pipeline, document_id)


def _render_demo_invoice_svg(scenario: Literal["valid", "divergent"]) -> tuple[str, bytes]:
    """Generates a realistic visual Brazilian invoice (SVG) with embedded metadata for demo mode."""
    if scenario == "valid":
        meta = {
            "supplier_name": "TechBridge Solucoes em Software S.A.",
            "supplier_cnpj": "11.222.333/0001-81",
            "invoice_number": "NF-2026-0915",
            "issue_date": "2026-12-12",
            "due_date": "2026-12-28",
            "currency": "BRL",
            "subtotal": 4500.0,
            "tax_amount": 450.0,
            "total_amount": 4950.0,
            "line_items": [
                {
                    "description": "Licenca Plataforma Observabilidade Enterprise",
                    "quantity": 1,
                    "unit_price": 3000.0,
                    "total_price": 3000.0,
                },
                {
                    "description": "Suporte Tecnico Dedicado 24x7",
                    "quantity": 1,
                    "unit_price": 1500.0,
                    "total_price": 1500.0,
                },
            ],
            "field_confidences": {
                "supplier_name": 0.98,
                "supplier_cnpj": 0.97,
                "invoice_number": 0.99,
                "issue_date": 0.97,
                "due_date": 0.96,
                "total_amount": 0.99,
            },
        }
        filename = "NF-2026-0915-TechBridge-Valida.svg"
        badge_color = "#10b981"
        badge_text = "DOCUMENTO FISCAL ELETRONICO"
    else:
        meta = {
            "supplier_name": "NuvemSul Infraestrutura Ltda",
            "supplier_cnpj": "11.222.333/0001-99",
            "invoice_number": "NF-2026-0842",
            "issue_date": "2026-12-10",
            "due_date": "2026-12-05",
            "currency": "BRL",
            "subtotal": 3200.0,
            "tax_amount": 320.0,
            "total_amount": 3990.0,
            "line_items": [
                {
                    "description": "Cluster Kubernetes Gerenciado (Mensal)",
                    "quantity": 1,
                    "unit_price": 2400.0,
                    "total_price": 2400.0,
                },
                {
                    "description": "Banco PostgreSQL Alta Disponibilidade",
                    "quantity": 1,
                    "unit_price": 800.0,
                    "total_price": 800.0,
                },
            ],
            "field_confidences": {
                "supplier_name": 0.96,
                "supplier_cnpj": 0.68,
                "invoice_number": 0.95,
                "issue_date": 0.94,
                "due_date": 0.89,
                "total_amount": 0.72,
            },
        }
        filename = "NF-2026-0842-NuvemSul-Divergencia.svg"
        badge_color = "#f59e0b"
        badge_text = "FATURA COM DIVERGENCIA DE AUDITORIA"

    items_svg = ""
    y = 330
    for item in meta["line_items"]:
        items_svg += (
            f'<text x="50" y="{y}" font-size="14" fill="#1e293b">{item["description"]}</text>'
            f'<text x="480" y="{y}" font-size="14" fill="#334155" text-anchor="end">{item["quantity"]:.0f}</text>'
            f'<text x="640" y="{y}" font-size="14" fill="#0f172a" text-anchor="end">R$ {item["total_price"]:,.2f}</text>'
            f'<line x1="50" y1="{y + 14}" x2="650" y2="{y + 14}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        y += 42

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- DOCAUDIT_META:{json.dumps(meta)} -->
<svg xmlns="http://www.w3.org/2000/svg" width="700" height="620" viewBox="0 0 700 620">
  <rect width="700" height="620" fill="#ffffff"/>
  <rect x="0" y="0" width="700" height="110" fill="#0f172a"/>
  <text x="50" y="52" font-family="Arial, sans-serif" font-size="24" font-weight="bold" fill="#ffffff">NOTA FISCAL DE SERVICOS</text>
  <text x="50" y="80" font-family="Arial, sans-serif" font-size="13" fill="#94a3b8">{badge_text}</text>
  <rect x="500" y="34" width="150" height="34" rx="6" fill="{badge_color}"/>
  <text x="575" y="56" font-family="Arial, sans-serif" font-size="14" font-weight="bold" fill="#ffffff" text-anchor="middle">{meta["invoice_number"]}</text>

  <text x="50" y="150" font-family="Arial, sans-serif" font-size="12" fill="#64748b">FORNECEDOR</text>
  <text x="50" y="174" font-family="Arial, sans-serif" font-size="18" font-weight="bold" fill="#0f172a">{meta["supplier_name"]}</text>
  <text x="50" y="198" font-family="Arial, sans-serif" font-size="14" fill="#334155">CNPJ: {meta["supplier_cnpj"]}</text>

  <text x="430" y="150" font-family="Arial, sans-serif" font-size="12" fill="#64748b">EMISSAO</text>
  <text x="430" y="172" font-family="Arial, sans-serif" font-size="15" font-weight="bold" fill="#0f172a">{meta["issue_date"]}</text>
  <text x="550" y="150" font-family="Arial, sans-serif" font-size="12" fill="#64748b">VENCIMENTO</text>
  <text x="550" y="172" font-family="Arial, sans-serif" font-size="15" font-weight="bold" fill="#0f172a">{meta["due_date"]}</text>

  <rect x="40" y="255" width="620" height="36" rx="4" fill="#f1f5f9"/>
  <text x="50" y="278" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#475569">DESCRICAO DO SERVICO</text>
  <text x="480" y="278" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#475569" text-anchor="end">QTD</text>
  <text x="640" y="278" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#475569" text-anchor="end">TOTAL</text>

  <g font-family="Arial, sans-serif">{items_svg}</g>

  <rect x="380" y="455" width="280" height="120" rx="8" fill="#f8fafc" stroke="#cbd5e1"/>
  <text x="400" y="485" font-family="Arial, sans-serif" font-size="14" fill="#475569">Subtotal:</text>
  <text x="640" y="485" font-family="Arial, sans-serif" font-size="14" fill="#0f172a" text-anchor="end">R$ {meta["subtotal"]:,.2f}</text>
  <text x="400" y="512" font-family="Arial, sans-serif" font-size="14" fill="#475569">Impostos (ISS/PIS):</text>
  <text x="640" y="512" font-family="Arial, sans-serif" font-size="14" fill="#0f172a" text-anchor="end">R$ {meta["tax_amount"]:,.2f}</text>
  <line x1="400" y1="526" x2="640" y2="526" stroke="#cbd5e1"/>
  <text x="400" y="554" font-family="Arial, sans-serif" font-size="16" font-weight="bold" fill="#0f172a">TOTAL DECLARADO:</text>
  <text x="640" y="554" font-family="Arial, sans-serif" font-size="18" font-weight="bold" fill="#0f172a" text-anchor="end">R$ {meta["total_amount"]:,.2f}</text>
</svg>
"""
    return filename, svg.encode("utf-8")


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "ai_provider": settings.effective_ai_provider,
        "model": settings.gemini_model if settings.effective_ai_provider == "gemini" else "docaudit-mock-v1",
        "queue_backend": settings.queue_backend,
        "storage_backend": settings.storage_backend,
    }


@router.post("/documents/upload", response_model=DocumentSummaryOut, status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> DocumentSummaryOut:
    content_type = file.content_type or "application/octet-stream"
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de arquivo nao suportado ({content_type}). Use PDF, PNG, JPG, WEBP ou SVG.",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Arquivo vazio.")
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Arquivo excede o limite de 15 MB.")

    doc_id = str(uuid4())
    safe_name = (file.filename or "documento.pdf").replace("/", "_").replace("\\", "_")
    storage_key = f"uploads/{doc_id}/{safe_name}"

    storage = get_storage_service()
    storage.save(storage_key, data, content_type)

    doc = Document(
        id=doc_id,
        filename=safe_name,
        content_type=content_type,
        file_size=len(data),
        storage_key=storage_key,
        file_data=data if os.environ.get("VERCEL") == "1" else None,
        status=DocumentStatus.PENDING.value,
    )
    db.add(doc)
    db.add(
        AuditLog(
            document_id=doc.id,
            actor="user:upload",
            action="DOCUMENT_UPLOADED",
            changes={"filename": safe_name, "size_bytes": len(data)},
            notes="Documento recebido e enviado para a fila de extracao.",
        )
    )
    await db.commit()
    await db.refresh(doc)

    await _dispatch_processing(doc.id, background_tasks)

    return DocumentSummaryOut(
        id=doc.id,
        filename=doc.filename,
        content_type=doc.content_type,
        file_size=doc.file_size,
        status=doc.status,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.post("/documents/demo", response_model=DocumentSummaryOut, status_code=201)
async def create_demo_document(
    background_tasks: BackgroundTasks,
    scenario: Literal["valid", "divergent"] = Query("divergent"),
    db: AsyncSession = Depends(get_db),
) -> DocumentSummaryOut:
    """Creates a realistic Brazilian invoice sample to showcase the pipeline in 1 click."""
    filename, data = _render_demo_invoice_svg(scenario)
    doc_id = str(uuid4())
    storage_key = f"uploads/{doc_id}/{filename}"

    storage = get_storage_service()
    storage.save(storage_key, data, "image/svg+xml")

    doc = Document(
        id=doc_id,
        filename=filename,
        content_type="image/svg+xml",
        file_size=len(data),
        storage_key=storage_key,
        file_data=data if os.environ.get("VERCEL") == "1" else None,
        status=DocumentStatus.PENDING.value,
    )
    db.add(doc)
    db.add(
        AuditLog(
            document_id=doc.id,
            actor="user:demo",
            action="DEMO_CREATED",
            changes={"scenario": scenario, "filename": filename},
            notes="Documento de demonstracao gerado para teste do pipeline.",
        )
    )
    await db.commit()
    await db.refresh(doc)

    await _dispatch_processing(doc.id, background_tasks)

    return DocumentSummaryOut(
        id=doc.id,
        filename=doc.filename,
        content_type=doc.content_type,
        file_size=doc.file_size,
        status=doc.status,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("/documents", response_model=list[DocumentSummaryOut])
async def list_documents(
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentSummaryOut]:
    stmt = (
        select(Document)
        .options(selectinload(Document.extraction))
        .order_by(desc(Document.created_at))
    )
    if status:
        stmt = stmt.where(Document.status == status)

    rows = (await db.scalars(stmt)).all()
    return [
        DocumentSummaryOut(
            id=d.id,
            filename=d.filename,
            content_type=d.content_type,
            file_size=d.file_size,
            status=d.status,
            error_message=d.error_message,
            created_at=d.created_at,
            updated_at=d.updated_at,
            supplier_name=d.extraction.supplier_name if d.extraction else None,
            total_amount=d.extraction.total_amount if d.extraction else None,
            overall_confidence=d.extraction.overall_confidence if d.extraction else None,
            issues_count=len(d.extraction.validation_issues) if d.extraction else 0,
            provider_used=d.extraction.provider_used if d.extraction else None,
        )
        for d in rows
    ]


@router.get("/documents/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    stmt = (
        select(Document)
        .where(Document.id == document_id)
        .options(
            selectinload(Document.extraction),
            selectinload(Document.audit_logs),
            selectinload(Document.usage_metrics),
        )
    )
    doc = await db.scalar(stmt)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento nao encontrado.")
    return DocumentDetailOut.model_validate(doc)


@router.get("/documents/{document_id}/file")
async def get_document_file(
    document_id: str,
    db: AsyncSession = Depends(get_db),
) -> Response:
    doc = await db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento nao encontrado.")
    storage = get_storage_service()
    try:
        content = storage.load(doc.storage_key)
    except FileNotFoundError as exc:
        if doc.file_data is not None:
            content = doc.file_data
        else:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(content=content, media_type=doc.content_type)


@router.patch("/documents/{document_id}/review", response_model=DocumentDetailOut)
async def review_document(
    document_id: str,
    payload: ReviewDecisionIn,
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    stmt = (
        select(Document)
        .where(Document.id == document_id)
        .options(
            selectinload(Document.extraction),
            selectinload(Document.audit_logs),
            selectinload(Document.usage_metrics),
        )
    )
    doc = await db.scalar(stmt)
    if not doc or not doc.extraction:
        raise HTTPException(status_code=404, detail="Documento ou extracao nao encontrada.")

    ext = doc.extraction
    editable_fields = [
        "supplier_name",
        "supplier_cnpj",
        "invoice_number",
        "issue_date",
        "due_date",
        "subtotal",
        "tax_amount",
        "total_amount",
    ]
    diff: dict[str, dict] = {}
    for field in editable_fields:
        new_val = getattr(payload, field)
        if new_val is not None:
            old_val = getattr(ext, field)
            if old_val != new_val:
                diff[field] = {"old": old_val, "new": new_val}
                setattr(ext, field, new_val)

    # Re-run deterministic validator after human edits
    recheck_schema = ExtractedInvoiceSchema(
        supplier_name=ext.supplier_name,
        supplier_cnpj=ext.supplier_cnpj,
        invoice_number=ext.invoice_number,
        issue_date=ext.issue_date,
        due_date=ext.due_date,
        currency=ext.currency,
        subtotal=ext.subtotal,
        tax_amount=ext.tax_amount,
        total_amount=ext.total_amount,
        line_items=[LineItemSchema.model_validate(i) for i in (ext.line_items or [])],
        field_confidences=FieldConfidencesSchema.model_validate(ext.field_confidences or {}),
    )
    issues, overall_confidence, _ = validate_extraction(
        recheck_schema,
        confidence_threshold=get_settings().confidence_threshold,
    )
    ext.validation_issues = [i.model_dump() for i in issues]
    ext.overall_confidence = overall_confidence

    doc.status = payload.decision

    db.add(
        AuditLog(
            document_id=doc.id,
            actor=payload.actor,
            action=f"HUMAN_{payload.decision}",
            changes=diff,
            notes=payload.notes or f"Revisao humana concluida com status {payload.decision}.",
        )
    )
    await db.commit()

    # Reload full relations for response (populate_existing refreshes cached collections)
    refreshed = await db.scalar(stmt.execution_options(populate_existing=True))
    return DocumentDetailOut.model_validate(refreshed)


@router.get("/metrics", response_model=DashboardMetricsOut)
async def get_metrics(db: AsyncSession = Depends(get_db)) -> DashboardMetricsOut:
    settings = get_settings()
    docs = (
        await db.scalars(select(Document).options(selectinload(Document.extraction)))
    ).all()
    metrics = (await db.scalars(select(LLMUsageMetric))).all()

    total = len(docs)
    auto_approved = sum(1 for d in docs if d.status == DocumentStatus.AUTO_APPROVED.value)
    needs_review = sum(1 for d in docs if d.status == DocumentStatus.NEEDS_REVIEW.value)
    approved_human = sum(1 for d in docs if d.status == DocumentStatus.APPROVED.value)
    rejected = sum(1 for d in docs if d.status == DocumentStatus.REJECTED.value)
    processing = sum(
        1
        for d in docs
        if d.status in (DocumentStatus.PENDING.value, DocumentStatus.PROCESSING.value)
    )
    failed = sum(1 for d in docs if d.status == DocumentStatus.FAILED.value)

    completed = auto_approved + needs_review + approved_human + rejected
    auto_rate = round((auto_approved / completed) * 100, 1) if completed > 0 else 0.0

    avg_latency = (
        round(sum(m.latency_ms for m in metrics) / len(metrics), 1) if metrics else 0.0
    )
    total_cost = round(sum(m.estimated_cost_usd for m in metrics), 6)

    issue_counter: Counter[str] = Counter()
    for d in docs:
        if d.extraction and d.extraction.validation_issues:
            for issue in d.extraction.validation_issues:
                issue_counter[issue.get("code", "UNKNOWN")] += 1

    top_issues = [{"code": code, "count": count} for code, count in issue_counter.most_common(5)]

    return DashboardMetricsOut(
        total_documents=total,
        auto_approved=auto_approved,
        needs_review=needs_review,
        approved_by_human=approved_human,
        rejected=rejected,
        processing_or_pending=processing,
        failed=failed,
        auto_approval_rate=auto_rate,
        avg_latency_ms=avg_latency,
        total_estimated_cost_usd=total_cost,
        active_ai_provider=settings.effective_ai_provider,
        active_model=(
            settings.gemini_model
            if settings.effective_ai_provider == "gemini"
            else "docaudit-mock-v1"
        ),
        top_validation_issues=top_issues,
    )
