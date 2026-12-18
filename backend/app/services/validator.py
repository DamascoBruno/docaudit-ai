import re
from datetime import date

from app.schemas.document import ExtractedInvoiceSchema, ValidationIssueSchema


def sanitize_digits(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\D", "", value)


def is_valid_cnpj(cnpj: str | None) -> bool:
    """Validates Brazilian CNPJ check digits (modulo 11)."""
    digits = sanitize_digits(cnpj)
    if len(digits) != 14 or len(set(digits)) == 1:
        return False

    weights_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    weights_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    def calc_digit(nums: str, weights: list[int]) -> int:
        total = sum(int(d) * w for d, w in zip(nums, weights))
        remainder = total % 11
        return 0 if remainder < 2 else 11 - remainder

    d1 = calc_digit(digits[:12], weights_1)
    d2 = calc_digit(digits[:12] + str(d1), weights_2)
    return digits[-2:] == f"{d1}{d2}"


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def validate_extraction(
    data: ExtractedInvoiceSchema,
    confidence_threshold: float = 0.85,
    today: date | None = None,
) -> tuple[list[ValidationIssueSchema], float, bool]:
    """
    Deterministic business-rule engine.
    Returns: (issues, overall_confidence, should_auto_approve)
    """
    issues: list[ValidationIssueSchema] = []
    ref_today = today or date.today()

    # 0. Reject non-financial documents immediately
    if not data.is_financial_document:
        issues.append(
            ValidationIssueSchema(
                code="NOT_A_FINANCIAL_DOCUMENT",
                field="supplier_name",
                severity="error",
                message=(
                    f"Arquivo não reconhecido como documento fiscal válido "
                    f"(classificado como '{data.document_type}'). Envie uma nota fiscal, fatura ou recibo."
                ),
            )
        )
        return issues, 0.0, False

    # 1. Required fields check
    if not data.supplier_name or not data.supplier_name.strip():
        issues.append(
            ValidationIssueSchema(
                code="MISSING_SUPPLIER",
                field="supplier_name",
                severity="error",
                message="Nome do fornecedor não identificado no documento.",
            )
        )

    if data.total_amount is None or data.total_amount <= 0:
        issues.append(
            ValidationIssueSchema(
                code="INVALID_TOTAL_AMOUNT",
                field="total_amount",
                severity="error",
                message="Valor total ausente ou menor/igual a zero.",
            )
        )

    # 2. Brazilian CNPJ checksum validation
    if not data.supplier_cnpj:
        issues.append(
            ValidationIssueSchema(
                code="MISSING_CNPJ",
                field="supplier_cnpj",
                severity="error",
                message="CNPJ do fornecedor não encontrado.",
            )
        )
    elif not is_valid_cnpj(data.supplier_cnpj):
        issues.append(
            ValidationIssueSchema(
                code="INVALID_CNPJ_CHECKSUM",
                field="supplier_cnpj",
                severity="error",
                message=f"CNPJ '{data.supplier_cnpj}' falhou na validação de dígitos verificadores.",
            )
        )

    # 3. Line items mathematical reconciliation
    if data.line_items and data.total_amount is not None:
        items_sum = round(sum(item.total_price for item in data.line_items), 2)
        tax = round(data.tax_amount or 0.0, 2)
        expected_with_tax = round(items_sum + tax, 2)
        total = round(data.total_amount, 2)

        # Allow small rounding tolerance (R$ 0.05) and accept either items_sum == total or items_sum + tax == total
        matches_direct = abs(items_sum - total) <= 0.05
        matches_with_tax = abs(expected_with_tax - total) <= 0.05
        if not (matches_direct or matches_with_tax):
            issues.append(
                ValidationIssueSchema(
                    code="TOTAL_MISMATCH",
                    field="total_amount",
                    severity="error",
                    message=(
                        f"Soma dos itens (R$ {items_sum:.2f}) + impostos (R$ {tax:.2f}) "
                        f"diverge do total declarado (R$ {total:.2f})."
                    ),
                )
            )

    # 4. Date consistency checks
    issue_dt = parse_iso_date(data.issue_date)
    due_dt = parse_iso_date(data.due_date)

    if data.issue_date and issue_dt is None:
        issues.append(
            ValidationIssueSchema(
                code="INVALID_ISSUE_DATE_FORMAT",
                field="issue_date",
                severity="error",
                message=f"Data de emissão '{data.issue_date}' não está no formato YYYY-MM-DD.",
            )
        )
    elif issue_dt and issue_dt > ref_today:
        issues.append(
            ValidationIssueSchema(
                code="FUTURE_ISSUE_DATE",
                field="issue_date",
                severity="warning",
                message=f"Data de emissão ({issue_dt.isoformat()}) está no futuro.",
            )
        )

    if data.due_date and due_dt is None:
        issues.append(
            ValidationIssueSchema(
                code="INVALID_DUE_DATE_FORMAT",
                field="due_date",
                severity="error",
                message=f"Data de vencimento '{data.due_date}' não está no formato YYYY-MM-DD.",
            )
        )
    elif issue_dt and due_dt and due_dt < issue_dt:
        issues.append(
            ValidationIssueSchema(
                code="DUE_BEFORE_ISSUE",
                field="due_date",
                severity="error",
                message=(
                    f"Vencimento ({due_dt.isoformat()}) é anterior à data de emissão "
                    f"({issue_dt.isoformat()})."
                ),
            )
        )

    # 5. Field confidence gating
    conf_dict = data.field_confidences.model_dump()
    overall_confidence = round(sum(conf_dict.values()) / max(len(conf_dict), 1), 4)

    for field_name, score in conf_dict.items():
        if score < confidence_threshold:
            issues.append(
                ValidationIssueSchema(
                    code="LOW_CONFIDENCE",
                    field=field_name,
                    severity="warning",
                    message=(
                        f"Confiança baixa ({score * 100:.0f}%) no campo '{field_name}' "
                        f"(mínimo exigido: {confidence_threshold * 100:.0f}%)."
                    ),
                )
            )

    should_auto_approve = len(issues) == 0 and overall_confidence >= confidence_threshold
    return issues, overall_confidence, should_auto_approve
