import json
import re
import time
from dataclasses import dataclass

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.schemas.document import (
    ExtractedInvoiceSchema,
    FieldConfidencesSchema,
    LineItemSchema,
)

EXTRACTION_PROMPT = """
Voce e um auditor fiscal e extrator de documentos financeiros brasileiros (Notas Fiscais, Faturas, Recibos).
Analise o documento fornecido e extraia os campos estruturados com maxima precisao.

Regras:
- Datas devem estar estritamente no formato YYYY-MM-DD.
- Valores monetarios devem ser numeros decimais (ex: 1250.50), sem simbolo de moeda.
- Preserve o CNPJ exatamente como aparece no documento (nao corrija digitos automaticamente; se estiver ilegivel ou suspeito, reduza a confianca em field_confidences.supplier_cnpj).
- Em field_confidences, atribua uma nota realista de 0.0 a 1.0 para cada campo extraido.
- Se algum campo nao existir no documento, retorne null e confianca baixa.
""".strip()

# Approximate Gemini 2.5 Flash pricing per 1M tokens (USD) for observability estimates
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
    Parses structured hints in text/SVG/HTML demo invoices or returns realistic scenarios
    based on filename keywords so users can test BOTH auto-approval and human-in-the-loop flows.
    """
    text = raw_bytes.decode("utf-8", errors="ignore")

    # If the uploaded file embeds a JSON payload block (used by evals & demo fixtures), parse it cleanly
    json_match = re.search(r"<!--\s*DOCAUDIT_META:(\{.*?\})\s*-->", text, re.DOTALL)
    if json_match:
        payload = json.loads(json_match.group(1))
        return ExtractedInvoiceSchema.model_validate(payload)

    lower_name = filename.lower()
    if "divergencia" in lower_name or "erro" in lower_name or "review" in lower_name:
        return ExtractedInvoiceSchema(
            supplier_name="NuvemSul Infraestrutura Ltda",
            supplier_cnpj="11.222.333/0001-99",  # Invalid checksum on purpose
            invoice_number="NF-2026-0842",
            issue_date="2026-12-10",
            due_date="2026-12-25",
            currency="BRL",
            subtotal=3200.00,
            tax_amount=320.00,
            total_amount=3990.00,  # Mismatch: 3200 + 320 = 3520 != 3990
            line_items=[
                LineItemSchema(
                    description="Cluster Kubernetes Gerenciado (Mensal)",
                    quantity=1,
                    unit_price=2400.00,
                    total_price=2400.00,
                ),
                LineItemSchema(
                    description="Banco PostgreSQL Alta Disponibilidade",
                    quantity=1,
                    unit_price=800.00,
                    total_price=800.00,
                ),
            ],
            field_confidences=FieldConfidencesSchema(
                supplier_name=0.96,
                supplier_cnpj=0.68,
                invoice_number=0.95,
                issue_date=0.94,
                due_date=0.92,
                total_amount=0.71,
            ),
        )

    # Default clean valid Brazilian invoice (valid CNPJ: 11.222.333/0001-81)
    return ExtractedInvoiceSchema(
        supplier_name="TechBridge Solucoes em Software S.A.",
        supplier_cnpj="11.222.333/0001-81",
        invoice_number="NF-2026-0915",
        issue_date="2026-12-12",
        due_date="2026-12-28",
        currency="BRL",
        subtotal=4500.00,
        tax_amount=450.00,
        total_amount=4950.00,
        line_items=[
            LineItemSchema(
                description="Licenca Plataforma Observabilidade Enterprise",
                quantity=1,
                unit_price=3000.00,
                total_price=3000.00,
            ),
            LineItemSchema(
                description="Suporte Tecnico Dedicado 24x7",
                quantity=1,
                unit_price=1500.00,
                total_price=1500.00,
            ),
        ],
        field_confidences=FieldConfidencesSchema(
            supplier_name=0.98,
            supplier_cnpj=0.97,
            invoice_number=0.99,
            issue_date=0.97,
            due_date=0.96,
            total_amount=0.99,
        ),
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

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ExtractedInvoiceSchema,
            temperature=0.1,
        ),
    )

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
        model_name=settings.gemini_model,
        latency_ms=latency_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        estimated_cost_usd=round(estimated_cost, 6),
    )
