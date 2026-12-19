import json
import logging
import re
import time
from dataclasses import dataclass

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.schemas.document import (
    ExtractedInvoiceSchema,
    FieldConfidencesSchema,
)

logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = """
Você é um auditor fiscal e extrator de documentos financeiros brasileiros (Notas Fiscais, Faturas, Boletos e Recibos).
Primeiro verifique se o arquivo fornecido é realmente um documento financeiro/fiscal.
- Se NÃO for um documento financeiro (ex: foto aleatória, meme, captura de tela comum, documento pessoal, texto genérico ou imagem ilegível), defina is_financial_document=false, document_type="nao_fiscal", deixe os campos financeiros como null e zere as notas em field_confidences.
- Se FOR um documento financeiro, defina is_financial_document=true e extraia os campos estruturados com máxima precisão.

Regras:
- Datas devem estar estritamente no formato YYYY-MM-DD.
- Valores monetários devem ser números decimais (ex: 1250.50), sem símbolo de moeda.
- Preserve o CNPJ exatamente como aparece no documento (não corrija dígitos automaticamente; se estiver ilegível ou suspeito, reduza a confiança em field_confidences.supplier_cnpj).
- Em field_confidences, atribua uma nota realista de 0.0 a 1.0 para cada campo extraído.
- Se algum campo não existir no documento, retorne null e confiança baixa.
""".strip()

# Approximate Gemini Flash pricing per 1M tokens (USD) for observability estimates
GEMINI_INPUT_PRICE_PER_M = 0.15
GEMINI_OUTPUT_PRICE_PER_M = 0.60


@dataclass
class ExtractionResult:
    data: ExtractedInvoiceSchema
    provider: str
    model_name: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float


def _parse_text_invoice_for_mock(raw_bytes: bytes, filename: str) -> ExtractedInvoiceSchema:
    """
    Deterministic mock extractor for Demo/CI mode (zero API cost).
    - Demo & eval fixtures embed structured metadata in <!-- DOCAUDIT_META:{...} -->.
    - Arbitrary user uploads in Demo mode (without GEMINI_API_KEY) are NEVER falsely auto-approved:
      they are explicitly flagged as unverified so visitors never see fake extracted data on random files.
    """
    text = raw_bytes.decode("utf-8", errors="ignore")

    # If the uploaded file embeds a JSON payload block (used by evals & demo fixtures), parse it cleanly
    json_match = re.search(r"<!--\s*DOCAUDIT_META:(\{.*?\})\s*-->", text, re.DOTALL)
    if json_match:
        payload = json.loads(json_match.group(1))
        return ExtractedInvoiceSchema.model_validate(payload)

    # Arbitrary upload while running without GEMINI_API_KEY -> flag cleanly instead of faking data
    return ExtractedInvoiceSchema(
        is_financial_document=False,
        document_type="modo_demo_sem_ia_real",
        supplier_name=None,
        supplier_cnpj=None,
        invoice_number=None,
        issue_date=None,
        due_date=None,
        currency="BRL",
        subtotal=None,
        tax_amount=None,
        total_amount=None,
        line_items=[],
        field_confidences=FieldConfidencesSchema(
            supplier_name=0.0,
            supplier_cnpj=0.0,
            invoice_number=0.0,
            issue_date=0.0,
            due_date=0.0,
            total_amount=0.0,
        ),
    )


def _is_transient_gemini_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "503",
            "429",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "HIGH DEMAND",
            "OVERLOADED",
            "DEADLINE_EXCEEDED",
            "TIMEOUT",
        )
    )


def extract_invoice_with_ai(
    file_bytes: bytes,
    content_type: str,
    filename: str,
) -> ExtractionResult:
    settings = get_settings()
    provider = settings.effective_ai_provider
    start = time.perf_counter()

    if provider == "mock":
        data = _parse_text_invoice_for_mock(file_bytes, filename)
        latency_ms = max(int((time.perf_counter() - start) * 1000), 120)
        return ExtractionResult(
            data=data,
            provider="mock",
            model_name="docaudit-mock-v1",
            latency_ms=latency_ms,
            prompt_tokens=420,
            completion_tokens=210,
            estimated_cost_usd=0.0,
        )

    # Real Google Gemini multimodal extraction with strict Pydantic Structured Outputs
    client = genai.Client(api_key=settings.gemini_api_key)
    mime = content_type if content_type else "application/pdf"

    # Gemini supports PDF, PNG, JPEG, WEBP, TXT; for SVG/HTML demo files send as text/plain
    if mime in ("image/svg+xml", "text/html"):
        contents = [
            EXTRACTION_PROMPT,
            file_bytes.decode("utf-8", errors="ignore"),
        ]
    else:
        contents = [
            types.Part.from_bytes(data=file_bytes, mime_type=mime),
            EXTRACTION_PROMPT,
        ]

    candidate_models = [settings.gemini_model]
    if (
        settings.gemini_fallback_model
        and settings.gemini_fallback_model != settings.gemini_model
    ):
        candidate_models.append(settings.gemini_fallback_model)

    gen_config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ExtractedInvoiceSchema,
        temperature=0.1,
    )

    response = None
    model_used = settings.gemini_model
    last_error: Exception | None = None

    for model_idx, model_name in enumerate(candidate_models):
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=gen_config,
                )
                model_used = model_name
                break
            except Exception as exc:
                last_error = exc
                is_transient = _is_transient_gemini_error(exc)
                logger.warning(
                    "Gemini call failed (model=%s, attempt=%d, transient=%s): %s",
                    model_name,
                    attempt + 1,
                    is_transient,
                    exc,
                )
                if not is_transient:
                    # Try fallback model on 404/model-not-found, otherwise raise immediately
                    if "404" in str(exc) and model_idx < len(candidate_models) - 1:
                        break
                    raise
                if attempt == 0:
                    time.sleep(1.0)
        if response is not None:
            break

    if response is None:
        assert last_error is not None
        raise last_error

    latency_ms = int((time.perf_counter() - start) * 1000)
    parsed = (
        response.parsed
        if isinstance(response.parsed, ExtractedInvoiceSchema)
        else ExtractedInvoiceSchema.model_validate_json(response.text)
    )

    usage = getattr(response, "usage_metadata", None)
    prompt_tokens = getattr(usage, "prompt_token_count", 0) or 0
    completion_tokens = getattr(usage, "candidates_token_count", 0) or 0
    estimated_cost = (
        (prompt_tokens / 1_000_000) * GEMINI_INPUT_PRICE_PER_M
        + (completion_tokens / 1_000_000) * GEMINI_OUTPUT_PRICE_PER_M
    )

    return ExtractionResult(
        data=parsed,
        provider="gemini",
        model_name=model_used,
        latency_ms=latency_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        estimated_cost_usd=round(estimated_cost, 6),
    )
