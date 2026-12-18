from datetime import date

from app.schemas.document import (
    ExtractedInvoiceSchema,
    FieldConfidencesSchema,
    LineItemSchema,
)
from app.services.validator import is_valid_cnpj, validate_extraction


def test_cnpj_validation():
    assert is_valid_cnpj("11.222.333/0001-81") is True
    assert is_valid_cnpj("11222333000181") is True
    assert is_valid_cnpj("11.222.333/0001-99") is False
    assert is_valid_cnpj("00.000.000/0000-00") is False
    assert is_valid_cnpj("123") is False


def test_auto_approve_valid_invoice():
    invoice = ExtractedInvoiceSchema(
        supplier_name="TechBridge S.A.",
        supplier_cnpj="11.222.333/0001-81",
        invoice_number="NF-100",
        issue_date="2026-12-01",
        due_date="2026-12-20",
        subtotal=1000.0,
        tax_amount=100.0,
        total_amount=1100.0,
        line_items=[
            LineItemSchema(description="Servico A", quantity=1, unit_price=600.0, total_price=600.0),
            LineItemSchema(description="Servico B", quantity=1, unit_price=400.0, total_price=400.0),
        ],
        field_confidences=FieldConfidencesSchema(
            supplier_name=0.98,
            supplier_cnpj=0.96,
            invoice_number=0.99,
            issue_date=0.95,
            due_date=0.95,
            total_amount=0.99,
        ),
    )

    issues, confidence, should_auto_approve = validate_extraction(
        invoice, confidence_threshold=0.85, today=date(2026, 12, 17)
    )
    assert issues == []
    assert confidence > 0.95
    assert should_auto_approve is True


def test_detects_math_mismatch_and_invalid_cnpj():
    invoice = ExtractedInvoiceSchema(
        supplier_name="Fornecedor X",
        supplier_cnpj="11.222.333/0001-00",  # Invalid check digits
        invoice_number="NF-101",
        issue_date="2026-12-10",
        due_date="2026-12-05",  # Due before issue
        subtotal=500.0,
        tax_amount=50.0,
        total_amount=900.0,  # Does not match 550
        line_items=[
            LineItemSchema(description="Item 1", quantity=1, unit_price=500.0, total_price=500.0),
        ],
        field_confidences=FieldConfidencesSchema(
            supplier_name=0.95,
            supplier_cnpj=0.70,  # Low confidence
            invoice_number=0.95,
            issue_date=0.95,
            due_date=0.95,
            total_amount=0.95,
        ),
    )

    issues, _, should_auto_approve = validate_extraction(
        invoice, confidence_threshold=0.85, today=date(2026, 12, 17)
    )
    codes = {i.code for i in issues}
    assert "INVALID_CNPJ_CHECKSUM" in codes
    assert "TOTAL_MISMATCH" in codes
    assert "DUE_BEFORE_ISSUE" in codes
    assert "LOW_CONFIDENCE" in codes
    assert should_auto_approve is False


def test_rejects_non_financial_document():
    doc = ExtractedInvoiceSchema(
        is_financial_document=False,
        document_type="nao_fiscal",
        field_confidences=FieldConfidencesSchema(
            supplier_name=0.0,
            supplier_cnpj=0.0,
            invoice_number=0.0,
            issue_date=0.0,
            due_date=0.0,
            total_amount=0.0,
        ),
    )

    issues, confidence, should_auto_approve = validate_extraction(doc)
    assert [i.code for i in issues] == ["NOT_A_FINANCIAL_DOCUMENT"]
    assert confidence == 0.0
    assert should_auto_approve is False
