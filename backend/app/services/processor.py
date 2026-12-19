import asyncio
import logging

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.document import (
    AuditLog,
    Document,
    DocumentStatus,
    Extraction,
    LLMUsageMetric,
)
from app.schemas.document import ValidationIssueSchema
from app.services.ai_extractor import extract_invoice_with_ai
from app.services.cnpj_lookup import lookup_cnpj_status
from app.services.storage import get_storage_service
from app.services.validator import sanitize_digits, validate_extraction

logger = logging.getLogger(__name__)


async def process_document_pipeline(document_id: str) -> None:
    """
    End-to-end asynchronous pipeline:
    1. Load document bytes from Storage (Local or MinIO/S3)
    2. Extract structured JSON via Gemini (or Mock)
    3. Run deterministic business rules (CNPJ checksum, math sum, dates, confidence)
    4. Decide AUTO_APPROVED vs NEEDS_REVIEW
    5. Persist extraction, audit log, and LLM usage metrics
    """
    settings = get_settings()
    storage = get_storage_service()

    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, document_id)
        if not doc:
            logger.warning("Documento %s nao encontrado para processamento.", document_id)
            return

        doc.status = DocumentStatus.PROCESSING.value
        doc.error_message = None
        await db.commit()

        try:
            try:
                file_bytes = await asyncio.to_thread(storage.load, doc.storage_key)
            except FileNotFoundError:
                if doc.file_data is None:
                    raise
                file_bytes = doc.file_data
            result = await asyncio.to_thread(
                extract_invoice_with_ai,
                file_bytes,
                doc.content_type,
                doc.filename,
            )

            issues, overall_confidence, should_auto_approve = validate_extraction(
                result.data,
                confidence_threshold=settings.confidence_threshold,
            )

            # Check Receita Federal status via BrasilAPI (skipped in mock mode to keep tests/demos offline)
            if (
                result.data.is_financial_document
                and settings.cnpj_lookup_enabled
                and result.provider != "mock"
                and not any(
                    i.code in ("MISSING_CNPJ", "INVALID_CNPJ_CHECKSUM") for i in issues
                )
            ):
                cnpj_info = await lookup_cnpj_status(result.data.supplier_cnpj)
                if cnpj_info is not None:
                    if not cnpj_info.found:
                        issues.append(
                            ValidationIssueSchema(
                                code="CNPJ_NOT_FOUND_RECEITA",
                                field="supplier_cnpj",
                                severity="warning",
                                message=(
                                    f"CNPJ '{result.data.supplier_cnpj}' não foi localizado "
                                    "na base pública da Receita Federal (BrasilAPI)."
                                ),
                            )
                        )
                        should_auto_approve = False
                    elif not cnpj_info.is_active:
                        issues.append(
                            ValidationIssueSchema(
                                code="CNPJ_INACTIVE_RECEITA",
                                field="supplier_cnpj",
                                severity="error",
                                message=(
                                    f"CNPJ '{result.data.supplier_cnpj}' consta com situação "
                                    f"'{cnpj_info.status_label}' na Receita Federal."
                                ),
                            )
                        )
                        should_auto_approve = False

            # Check for potential duplicate invoices already persisted in the same tenant
            if result.data.is_financial_document:
                cnpj_digits = sanitize_digits(result.data.supplier_cnpj)
                inv_norm = (result.data.invoice_number or "").strip().upper()
                if len(cnpj_digits) == 14 and (
                    inv_norm or (result.data.issue_date and result.data.total_amount is not None)
                ):
                    org_filter = (
                        Document.organization_id == doc.organization_id
                        if doc.organization_id is not None
                        else Document.organization_id.is_(None)
                    )
                    candidates = (
                        await db.execute(
                            select(Document, Extraction)
                            .join(Extraction, Extraction.document_id == Document.id)
                            .where(
                                Document.id != doc.id,
                                org_filter,
                                Document.status.notin_(
                                    [DocumentStatus.REJECTED.value, DocumentStatus.FAILED.value]
                                ),
                            )
                        )
                    ).all()
                    for cand_doc, cand_ext in candidates:
                        if sanitize_digits(cand_ext.supplier_cnpj) != cnpj_digits:
                            continue
                        cand_inv = (cand_ext.invoice_number or "").strip().upper()
                        same_invoice = bool(inv_norm and cand_inv and inv_norm == cand_inv)
                        same_fallback = (
                            not inv_norm
                            and bool(result.data.issue_date)
                            and cand_ext.issue_date == result.data.issue_date
                            and result.data.total_amount is not None
                            and cand_ext.total_amount is not None
                            and abs(cand_ext.total_amount - result.data.total_amount) <= 0.01
                        )
                        if same_invoice or same_fallback:
                            issues.append(
                                ValidationIssueSchema(
                                    code="DUPLICATE_INVOICE",
                                    field="invoice_number",
                                    severity="error",
                                    message=(
                                        f"Possível nota duplicada: já existe documento semelhante "
                                        f"({cand_doc.filename}, ID {cand_doc.id[:8]})."
                                    ),
                                )
                            )
                            should_auto_approve = False
                            break

            existing = await db.scalar(
                select(Extraction).where(Extraction.document_id == doc.id)
            )
            if existing:
                await db.delete(existing)
                await db.flush()

            extraction = Extraction(
                document_id=doc.id,
                supplier_name=result.data.supplier_name,
                supplier_cnpj=result.data.supplier_cnpj,
                invoice_number=result.data.invoice_number,
                issue_date=result.data.issue_date,
                due_date=result.data.due_date,
                currency=result.data.currency,
                subtotal=result.data.subtotal,
                tax_amount=result.data.tax_amount,
                total_amount=result.data.total_amount,
                line_items=[item.model_dump() for item in result.data.line_items],
                field_confidences=result.data.field_confidences.model_dump(),
                overall_confidence=overall_confidence,
                validation_issues=[issue.model_dump() for issue in issues],
                provider_used=result.provider,
                raw_model_output=result.data.model_dump(),
            )
            db.add(extraction)

            metric = LLMUsageMetric(
                document_id=doc.id,
                provider=result.provider,
                model_name=result.model_name,
                latency_ms=result.latency_ms,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                estimated_cost_usd=result.estimated_cost_usd,
            )
            db.add(metric)

            if not result.data.is_financial_document:
                doc.status = DocumentStatus.REJECTED.value
                audit_note = (
                    "Rejeitado automaticamente: arquivo não reconhecido como documento fiscal "
                    "(ou Modo Demo sem GEMINI_API_KEY)."
                )
            elif should_auto_approve:
                doc.status = DocumentStatus.AUTO_APPROVED.value
                audit_note = "Aprovado automaticamente: todas as regras de negócio e confiança atendidas."
            else:
                doc.status = DocumentStatus.NEEDS_REVIEW.value
                audit_note = f"Encaminhado para revisão humana ({len(issues)} alerta(s) detectado(s))."

            audit = AuditLog(
                document_id=doc.id,
                actor=f"system:{result.provider}/{result.model_name}",
                action="AI_EXTRACTED",
                changes={
                    "status": doc.status,
                    "overall_confidence": overall_confidence,
                    "issues_found": len(issues),
                    "latency_ms": result.latency_ms,
                },
                notes=audit_note,
            )
            db.add(audit)
            await db.commit()

        except Exception as exc:
            logger.exception("Erro ao processar documento %s", document_id)
            doc.status = DocumentStatus.FAILED.value
            doc.error_message = str(exc)
            db.add(
                AuditLog(
                    document_id=doc.id,
                    actor="system:pipeline",
                    action="PROCESSING_FAILED",
                    changes={"error": str(exc)},
                    notes="Falha durante extracao ou validacao do documento.",
                )
            )
            await db.commit()
