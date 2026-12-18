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
from app.services.ai_extractor import extract_invoice_with_ai
from app.services.storage import get_storage_service
from app.services.validator import validate_extraction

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
