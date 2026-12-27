import csv
import io
import json
import os
from collections import Counter
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_db, get_db_status
from app.core.security import (
    create_access_token,
    get_optional_user,
    get_tenant_org_id,
    hash_password,
    verify_password,
)
from app.models.document import (
    AuditLog,
    Document,
    DocumentStatus,
    LLMUsageMetric,
    Organization,
    User,
)
from app.schemas.document import (
    AuthMeOut,
    AuthTokenOut,
    AuthUserOut,
    BatchUploadErrorOut,
    BatchUploadOut,
    DashboardMetricsOut,
    DocumentDetailOut,
    DocumentSummaryOut,
    ExtractedInvoiceSchema,
    FieldConfidencesSchema,
    LineItemSchema,
    LoginIn,
    OverviewOut,
    RegisterIn,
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
}

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}

EXTENSION_TO_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _detect_valid_file_mime(filename: str, data: bytes) -> str | None:
    """Validates both file extension and binary magic bytes."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None

    detected_mime: str | None = None
    if data.startswith(b"%PDF-"):
        detected_mime = "application/pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        detected_mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        detected_mime = "image/jpeg"
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        detected_mime = "image/webp"

    if detected_mime != EXTENSION_TO_MIME[ext]:
        return None
    return detected_mime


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
            "is_financial_document": True,
            "document_type": "nota_fiscal",
            "supplier_name": "TechBridge Soluções em Software S.A.",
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
                    "description": "Licença Plataforma Observabilidade Enterprise",
                    "quantity": 1,
                    "unit_price": 3000.0,
                    "total_price": 3000.0,
                },
                {
                    "description": "Suporte Técnico Dedicado 24x7",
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
        badge_color = "#166534"
        badge_text = "DOCUMENTO FISCAL ELETRÔNICO"
    else:
        meta = {
            "is_financial_document": True,
            "document_type": "nota_fiscal",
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
        badge_color = "#92400e"
        badge_text = "FATURA COM DIVERGÊNCIA DE AUDITORIA"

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
  <rect x="0" y="0" width="700" height="110" fill="#111111"/>
  <text x="50" y="52" font-family="Arial, sans-serif" font-size="24" font-weight="bold" fill="#ffffff">NOTA FISCAL DE SERVIÇOS</text>
  <text x="50" y="80" font-family="Arial, sans-serif" font-size="13" fill="#a3a39e">{badge_text}</text>
  <rect x="500" y="34" width="150" height="34" rx="4" fill="{badge_color}"/>
  <text x="575" y="56" font-family="Arial, sans-serif" font-size="14" font-weight="bold" fill="#ffffff" text-anchor="middle">{meta["invoice_number"]}</text>

  <text x="50" y="150" font-family="Arial, sans-serif" font-size="12" fill="#64748b">FORNECEDOR</text>
  <text x="50" y="174" font-family="Arial, sans-serif" font-size="18" font-weight="bold" fill="#0f172a">{meta["supplier_name"]}</text>
  <text x="50" y="198" font-family="Arial, sans-serif" font-size="14" fill="#334155">CNPJ: {meta["supplier_cnpj"]}</text>

  <text x="430" y="150" font-family="Arial, sans-serif" font-size="12" fill="#64748b">EMISSÃO</text>
  <text x="430" y="172" font-family="Arial, sans-serif" font-size="15" font-weight="bold" fill="#0f172a">{meta["issue_date"]}</text>
  <text x="550" y="150" font-family="Arial, sans-serif" font-size="12" fill="#64748b">VENCIMENTO</text>
  <text x="550" y="172" font-family="Arial, sans-serif" font-size="15" font-weight="bold" fill="#0f172a">{meta["due_date"]}</text>

  <rect x="40" y="255" width="620" height="36" rx="4" fill="#f1f5f9"/>
  <text x="50" y="278" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#475569">DESCRIÇÃO DO SERVIÇO</text>
  <text x="480" y="278" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#475569" text-anchor="end">QTD</text>
  <text x="640" y="278" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#475569" text-anchor="end">TOTAL</text>

  <g font-family="Arial, sans-serif">{items_svg}</g>

  <rect x="380" y="455" width="280" height="120" rx="4" fill="#f8fafc" stroke="#cbd5e1"/>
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


def _build_summary(d: Document, include_extraction: bool = True) -> DocumentSummaryOut:
    ext = d.extraction if include_extraction else None
    return DocumentSummaryOut(
        id=d.id,
        client_name=d.client_name,
        filename=d.filename,
        content_type=d.content_type,
        file_size=d.file_size,
        status=d.status,
        error_message=d.error_message,
        created_at=d.created_at,
        updated_at=d.updated_at,
        supplier_name=ext.supplier_name if ext else None,
        total_amount=ext.total_amount if ext else None,
        overall_confidence=ext.overall_confidence if ext else None,
        issues_count=len(ext.validation_issues) if ext else 0,
        provider_used=ext.provider_used if ext else None,
    )


def _compute_metrics(docs: list[Document], metrics: list[LLMUsageMetric]) -> DashboardMetricsOut:
    settings = get_settings()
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

    total_audited_amount = round(
        sum(
            d.extraction.total_amount
            for d in docs
            if d.extraction
            and d.extraction.total_amount is not None
            and d.status not in (DocumentStatus.FAILED.value, DocumentStatus.REJECTED.value)
        ),
        2,
    )
    at_risk_amount = round(
        sum(
            d.extraction.total_amount
            for d in docs
            if d.extraction
            and d.extraction.total_amount is not None
            and (
                d.status == DocumentStatus.NEEDS_REVIEW.value
                or (
                    d.status == DocumentStatus.REJECTED.value
                    and bool(d.extraction.validation_issues)
                )
            )
        ),
        2,
    )
    estimated_minutes_saved = completed * 4

    issue_counter: Counter[str] = Counter()
    for d in docs:
        if d.extraction and d.extraction.validation_issues:
            for issue in d.extraction.validation_issues:
                issue_counter[issue.get("code", "UNKNOWN")] += 1

    top_issues = [{"code": code, "count": count} for code, count in issue_counter.most_common(5)]

    is_ephemeral = os.environ.get("VERCEL") == "1" and settings.database_url.startswith("sqlite")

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
        total_audited_amount=total_audited_amount,
        at_risk_amount=at_risk_amount,
        estimated_minutes_saved=estimated_minutes_saved,
        active_ai_provider=settings.effective_ai_provider,
        active_model=(
            settings.gemini_model
            if settings.effective_ai_provider == "gemini"
            else "docaudit-mock-v1"
        ),
        is_ephemeral_storage=is_ephemeral,
        top_validation_issues=top_issues,
    )


def _org_filter(org_id: str | None):
    return Document.organization_id == org_id if org_id is not None else Document.organization_id.is_(None)


def _user_out(user: User, org_name: str) -> AuthUserOut:
    return AuthUserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        organization_id=user.organization_id,
        organization_name=org_name,
    )


@router.post("/auth/register", response_model=AuthTokenOut, status_code=201)
async def register(
    payload: RegisterIn,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenOut:
    email_norm = payload.email.strip().lower()
    if "@" not in email_norm or "." not in email_norm.split("@")[-1]:
        raise HTTPException(status_code=400, detail="E-mail inválido.")

    existing = await db.scalar(select(User).where(User.email == email_norm))
    if existing:
        raise HTTPException(status_code=409, detail="Já existe uma conta com este e-mail.")

    org = Organization(name=payload.organization_name.strip())
    db.add(org)
    await db.flush()

    user = User(
        organization_id=org.id,
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id, org.id, user.email)
    return AuthTokenOut(access_token=token, user=_user_out(user, org.name))


@router.post("/auth/login", response_model=AuthTokenOut)
async def login(
    payload: LoginIn,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenOut:
    email_norm = payload.email.strip().lower()
    user = await db.scalar(
        select(User).where(User.email == email_norm).options(selectinload(User.organization))
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="E-mail ou senha incorretos.")

    org_name = user.organization.name if user.organization else "Organização"
    token = create_access_token(user.id, user.organization_id, user.email)
    return AuthTokenOut(access_token=token, user=_user_out(user, org_name))


@router.get("/auth/me", response_model=AuthMeOut)
async def auth_me(
    user: User | None = Depends(get_optional_user),
) -> AuthMeOut:
    settings = get_settings()
    if user is None:
        return AuthMeOut(auth_required=settings.auth_required, user=None)
    org_name = user.organization.name if user.organization else "Organização"
    return AuthMeOut(auth_required=settings.auth_required, user=_user_out(user, org_name))


DEMO_ACCOUNT_EMAIL = "demo@docaudit.ai"


@router.post("/auth/demo", response_model=AuthTokenOut)
async def login_demo(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenOut:
    """Instant 1-click sandbox session for recruiters and evaluators, pre-seeded with sample invoices."""
    user = await db.scalar(
        select(User)
        .where(User.email == DEMO_ACCOUNT_EMAIL)
        .options(selectinload(User.organization))
    )
    if user is None:
        org = Organization(name="Demo Contabilidade BPO")
        db.add(org)
        await db.flush()
        user = User(
            organization_id=org.id,
            name="Visitante Demo",
            email=DEMO_ACCOUNT_EMAIL,
            password_hash=hash_password(f"demo-{uuid4().hex}"),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        org_name = org.name
    else:
        org_name = user.organization.name if user.organization else "Demo Contabilidade BPO"

    # Seed 2 sample invoices if the demo workspace is empty
    existing_doc = await db.scalar(
        select(Document.id).where(Document.organization_id == user.organization_id).limit(1)
    )
    if existing_doc is None:
        storage = get_storage_service()
        seeded_ids: list[str] = []
        for scenario in ("divergent", "valid"):
            filename, data = _render_demo_invoice_svg(scenario)  # type: ignore[arg-type]
            doc_id = str(uuid4())
            storage_key = f"uploads/{doc_id}/{filename}"
            storage.save(storage_key, data, "image/svg+xml")
            doc = Document(
                id=doc_id,
                organization_id=user.organization_id,
                client_name="Carteira Demo",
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
                    notes="Documento de demonstração gerado automaticamente para o ambiente sandbox.",
                )
            )
            seeded_ids.append(doc.id)
        await db.commit()
        for doc_id in seeded_ids:
            await _dispatch_processing(doc_id, background_tasks)

    token = create_access_token(user.id, user.organization_id, user.email)
    return AuthTokenOut(access_token=token, user=_user_out(user, org_name))


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    db_ok, db_err = get_db_status()
    payload: dict = {
        "status": "ok",
        "ai_provider": settings.effective_ai_provider,
        "model": settings.gemini_model if settings.effective_ai_provider == "gemini" else "docaudit-mock-v1",
        "queue_backend": settings.queue_backend,
        "storage_backend": settings.storage_backend,
        "db_initialized": db_ok,
        "db_backend": "postgres" if "postgres" in settings.database_url else "sqlite",
    }
    if db_err is not None:
        payload["db_error"] = db_err
    return payload


@router.get("/overview", response_model=OverviewOut)
async def get_overview(
    status: str | None = Query(None),
    client_name: str | None = Query(None),
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> OverviewOut:
    docs = list(
        (
            await db.scalars(
                select(Document)
                .where(_org_filter(org_id))
                .options(selectinload(Document.extraction))
                .order_by(desc(Document.created_at))
            )
        ).all()
    )
    clients = sorted({d.client_name.strip() for d in docs if d.client_name and d.client_name.strip()})
    client_filtered_docs = (
        [d for d in docs if (d.client_name or "").strip() == client_name.strip()]
        if client_name and client_name.strip()
        else docs
    )
    doc_ids = [d.id for d in client_filtered_docs]
    usage_rows = (
        list(
            (
                await db.scalars(
                    select(LLMUsageMetric).where(LLMUsageMetric.document_id.in_(doc_ids))
                )
            ).all()
        )
        if doc_ids
        else []
    )

    metrics = _compute_metrics(client_filtered_docs, usage_rows)
    filtered_docs = [d for d in client_filtered_docs if not status or d.status == status]

    return OverviewOut(
        metrics=metrics,
        documents=[_build_summary(d) for d in filtered_docs],
        clients=clients,
    )


MAX_BATCH_FILES = 50


def _normalize_client_name(client_name: str | None) -> str | None:
    if not client_name:
        return None
    cleaned = client_name.strip()[:120]
    return cleaned or None


async def _ingest_uploaded_file(
    file: UploadFile,
    db: AsyncSession,
    org_id: str | None = None,
    actor: str = "user:upload",
    client_name: str | None = None,
) -> Document:
    safe_name = (file.filename or "documento").replace("/", "_").replace("\\", "_")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Arquivo vazio.")
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Arquivo excede o limite de 15 MB.")

    detected_mime = _detect_valid_file_mime(safe_name, data)
    if detected_mime is None or detected_mime not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Arquivo inválido ou corrompido. Envie apenas PDF, PNG, JPG ou WEBP autênticos (máx. 15 MB).",
        )

    doc_id = str(uuid4())
    storage_key = f"uploads/{doc_id}/{safe_name}"

    storage = get_storage_service()
    storage.save(storage_key, data, detected_mime)

    norm_client = _normalize_client_name(client_name)
    doc = Document(
        id=doc_id,
        organization_id=org_id,
        client_name=norm_client,
        filename=safe_name,
        content_type=detected_mime,
        file_size=len(data),
        storage_key=storage_key,
        file_data=data if os.environ.get("VERCEL") == "1" else None,
        status=DocumentStatus.PENDING.value,
    )
    db.add(doc)
    db.add(
        AuditLog(
            document_id=doc.id,
            actor=actor,
            action="DOCUMENT_UPLOADED",
            changes={
                "filename": safe_name,
                "size_bytes": len(data),
                "mime": detected_mime,
                **({"client_name": norm_client} if norm_client else {}),
            },
            notes="Documento recebido e enviado para a fila de extração.",
        )
    )
    return doc


@router.post("/documents/upload", response_model=DocumentSummaryOut, status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    client_name: str | None = Form(None),
    org_id: str | None = Depends(get_tenant_org_id),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentSummaryOut:
    actor = current_user.email if current_user else "user:upload"
    doc = await _ingest_uploaded_file(
        file, db, org_id=org_id, actor=actor, client_name=client_name
    )
    await db.commit()
    await db.refresh(doc)

    await _dispatch_processing(doc.id, background_tasks)

    return _build_summary(doc, include_extraction=False)


@router.post("/documents/upload-batch", response_model=BatchUploadOut, status_code=201)
async def upload_documents_batch(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    client_name: str | None = Form(None),
    org_id: str | None = Depends(get_tenant_org_id),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> BatchUploadOut:
    if not files:
        raise HTTPException(status_code=400, detail="Nenhum arquivo enviado.")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"Limite máximo de {MAX_BATCH_FILES} arquivos por lote.",
        )

    actor = current_user.email if current_user else "user:upload"
    created_docs: list[Document] = []
    errors: list[BatchUploadErrorOut] = []

    for f in files:
        fname = f.filename or "documento"
        try:
            doc = await _ingest_uploaded_file(
                f, db, org_id=org_id, actor=actor, client_name=client_name
            )
            created_docs.append(doc)
        except HTTPException as exc:
            errors.append(BatchUploadErrorOut(filename=fname, detail=str(exc.detail)))

    if created_docs:
        await db.commit()
        for doc in created_docs:
            await db.refresh(doc)
        for doc in created_docs:
            await _dispatch_processing(doc.id, background_tasks)

    return BatchUploadOut(
        uploaded=[_build_summary(doc, include_extraction=False) for doc in created_docs],
        errors=errors,
    )


@router.post("/documents/demo", response_model=DocumentSummaryOut, status_code=201)
async def create_demo_document(
    background_tasks: BackgroundTasks,
    scenario: Literal["valid", "divergent"] = Query("divergent"),
    org_id: str | None = Depends(get_tenant_org_id),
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
        organization_id=org_id,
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
            notes="Documento de demonstração gerado para teste do pipeline.",
        )
    )
    await db.commit()
    await db.refresh(doc)

    await _dispatch_processing(doc.id, background_tasks)

    return _build_summary(doc, include_extraction=False)


@router.get("/documents", response_model=list[DocumentSummaryOut])
async def list_documents(
    status: str | None = Query(None),
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentSummaryOut]:
    stmt = (
        select(Document)
        .where(_org_filter(org_id))
        .options(selectinload(Document.extraction))
        .order_by(desc(Document.created_at))
    )
    if status:
        stmt = stmt.where(Document.status == status)

    rows = (await db.scalars(stmt)).all()
    return [_build_summary(d) for d in rows]


def _fmt_br_decimal(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.2f}".replace(".", ",")


@router.get("/documents/export")
async def export_documents_csv(
    status: str | None = Query(None),
    client_name: str | None = Query(None),
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> Response:
    stmt = (
        select(Document)
        .where(_org_filter(org_id))
        .options(selectinload(Document.extraction))
        .order_by(desc(Document.created_at))
    )
    if status:
        stmt = stmt.where(Document.status == status)
    if client_name and client_name.strip():
        stmt = stmt.where(Document.client_name == client_name.strip())

    rows = (await db.scalars(stmt)).all()

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    writer.writerow(
        [
            "ID",
            "Cliente",
            "Arquivo",
            "Status",
            "Fornecedor",
            "CNPJ",
            "Numero_Nota",
            "Emissao",
            "Vencimento",
            "Moeda",
            "Subtotal",
            "Impostos",
            "Total",
            "Confianca_Pct",
            "Qtd_Alertas",
            "Alertas",
            "Provedor",
            "Criado_Em",
        ]
    )

    for d in rows:
        ext = d.extraction
        issues_list = ext.validation_issues if ext and ext.validation_issues else []
        issues_summary = " | ".join(
            f"{i.get('code', '')}: {i.get('message', '')}" for i in issues_list
        )
        conf_pct = (
            f"{round(ext.overall_confidence * 100, 1):.1f}".replace(".", ",")
            if ext and ext.overall_confidence is not None
            else ""
        )
        writer.writerow(
            [
                d.id,
                d.client_name or "",
                d.filename,
                d.status,
                ext.supplier_name if ext and ext.supplier_name else "",
                ext.supplier_cnpj if ext and ext.supplier_cnpj else "",
                ext.invoice_number if ext and ext.invoice_number else "",
                ext.issue_date if ext and ext.issue_date else "",
                ext.due_date if ext and ext.due_date else "",
                ext.currency if ext and ext.currency else "BRL",
                _fmt_br_decimal(ext.subtotal if ext else None),
                _fmt_br_decimal(ext.tax_amount if ext else None),
                _fmt_br_decimal(ext.total_amount if ext else None),
                conf_pct,
                len(issues_list),
                issues_summary,
                ext.provider_used if ext and ext.provider_used else "",
                d.created_at.isoformat() if d.created_at else "",
            ]
        )

    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    suffix = f"-{status.lower()}" if status else ""
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="docaudit-export{suffix}.csv"'
        },
    )


@router.get("/documents/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: str,
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    stmt = (
        select(Document)
        .where(Document.id == document_id, _org_filter(org_id))
        .options(
            selectinload(Document.extraction),
            selectinload(Document.audit_logs),
            selectinload(Document.usage_metrics),
        )
    )
    doc = await db.scalar(stmt)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    return DocumentDetailOut.model_validate(doc)


@router.get("/documents/{document_id}/file")
async def get_document_file(
    document_id: str,
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> Response:
    doc = await db.scalar(select(Document).where(Document.id == document_id, _org_filter(org_id)))
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    storage = get_storage_service()
    try:
        content = storage.load(doc.storage_key)
    except FileNotFoundError as exc:
        if doc.file_data is not None:
            content = doc.file_data
        else:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(content=content, media_type=doc.content_type)


@router.post("/documents/{document_id}/reprocess", response_model=DocumentSummaryOut)
async def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    org_id: str | None = Depends(get_tenant_org_id),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentSummaryOut:
    doc = await db.scalar(
        select(Document)
        .where(Document.id == document_id, _org_filter(org_id))
        .options(selectinload(Document.extraction))
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")

    doc.status = DocumentStatus.PENDING.value
    doc.error_message = None
    db.add(
        AuditLog(
            document_id=doc.id,
            actor=current_user.email if current_user else "user:reprocess",
            action="DOCUMENT_REPROCESSED",
            changes={"status": "PENDING"},
            notes="Documento reenfileirado manualmente para nova extração e auditoria.",
        )
    )
    await db.commit()
    await db.refresh(doc)

    await _dispatch_processing(doc.id, background_tasks)

    refreshed = await db.scalar(
        select(Document)
        .where(Document.id == doc.id)
        .options(selectinload(Document.extraction))
    )
    return _build_summary(refreshed or doc)


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(
    document_id: str,
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> Response:
    doc = await db.scalar(select(Document).where(Document.id == document_id, _org_filter(org_id)))
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    await db.delete(doc)
    await db.commit()
    return Response(status_code=204)


@router.patch("/documents/{document_id}/review", response_model=DocumentDetailOut)
async def review_document(
    document_id: str,
    payload: ReviewDecisionIn,
    org_id: str | None = Depends(get_tenant_org_id),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    stmt = (
        select(Document)
        .where(Document.id == document_id, _org_filter(org_id))
        .options(
            selectinload(Document.extraction),
            selectinload(Document.audit_logs),
            selectinload(Document.usage_metrics),
        )
    )
    doc = await db.scalar(stmt)
    if not doc or not doc.extraction:
        raise HTTPException(status_code=404, detail="Documento ou extração não encontrada.")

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
        is_financial_document=True,
        document_type="nota_fiscal",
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
            actor=current_user.email if current_user else payload.actor,
            action=f"HUMAN_{payload.decision}",
            changes=diff,
            notes=payload.notes or f"Revisão humana concluída com status {payload.decision}.",
        )
    )
    await db.commit()

    # Reload full relations for response (populate_existing refreshes cached collections)
    refreshed = await db.scalar(stmt.execution_options(populate_existing=True))
    return DocumentDetailOut.model_validate(refreshed)


@router.get("/metrics", response_model=DashboardMetricsOut)
async def get_metrics(
    org_id: str | None = Depends(get_tenant_org_id),
    db: AsyncSession = Depends(get_db),
) -> DashboardMetricsOut:
    docs = list(
        (
            await db.scalars(
                select(Document)
                .where(_org_filter(org_id))
                .options(selectinload(Document.extraction))
            )
        ).all()
    )
    doc_ids = [d.id for d in docs]
    metrics = (
        list(
            (
                await db.scalars(
                    select(LLMUsageMetric).where(LLMUsageMetric.document_id.in_(doc_ids))
                )
            ).all()
        )
        if doc_ids
        else []
    )
    return _compute_metrics(docs, metrics)
