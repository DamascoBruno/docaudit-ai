import os

# Force isolated mock + sqlite test environment before importing app
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_docaudit.db"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_DIR"] = "./test_storage"
os.environ["QUEUE_BACKEND"] = "memory"

import shutil
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import engine, init_db
from app.main import app


@pytest.fixture(scope="module", autouse=True)
async def setup_test_env():
    await init_db()
    yield
    await engine.dispose()
    db_file = Path("./test_docaudit.db")
    if db_file.exists():
        db_file.unlink()
    storage_dir = Path("./test_storage")
    if storage_dir.exists():
        shutil.rmtree(storage_dir)


async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["ai_provider"] == "mock"


async def test_demo_divergent_and_human_review_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create a divergent demo document (BackgroundTasks runs within ASGI lifespan/request in httpx)
        create_resp = await client.post("/api/documents/demo?scenario=divergent")
        assert create_resp.status_code == 201
        doc_id = create_resp.json()["id"]

        # 2. Fetch document detail and verify deterministic validator flagged issues
        detail_resp = await client.get(f"/api/documents/{doc_id}")
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["status"] == "NEEDS_REVIEW"
        assert detail["extraction"] is not None
        assert len(detail["extraction"]["validation_issues"]) >= 2

        # 3. Human reviewer fixes CNPJ, total_amount and due_date, then approves
        review_resp = await client.patch(
            f"/api/documents/{doc_id}/review",
            json={
                "decision": "APPROVED",
                "actor": "bruno@docaudit.ai",
                "notes": "CNPJ e total corrigidos apos conferencia no portal da NF-e.",
                "supplier_cnpj": "11.222.333/0001-81",
                "due_date": "2026-12-25",
                "total_amount": 3520.0,
            },
        )
        assert review_resp.status_code == 200
        reviewed = review_resp.json()
        assert reviewed["status"] == "APPROVED"
        assert reviewed["extraction"]["total_amount"] == 3520.0

        # Audit log should record the human diff
        human_logs = [log for log in reviewed["audit_logs"] if log["action"] == "HUMAN_APPROVED"]
        assert len(human_logs) == 1
        assert "total_amount" in human_logs[0]["changes"]
        assert human_logs[0]["changes"]["total_amount"]["old"] == 3990.0
        assert human_logs[0]["changes"]["total_amount"]["new"] == 3520.0

        # 4. Metrics endpoint reflects processed document
        metrics_resp = await client.get("/api/metrics")
        assert metrics_resp.status_code == 200
        assert metrics_resp.json()["total_documents"] >= 1


async def test_upload_rejects_invalid_and_spoofed_files():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unsupported extension (.txt) -> 400
        txt_resp = await client.post(
            "/api/documents/upload",
            files={"file": ("nota.txt", b"texto qualquer", "text/plain")},
        )
        assert txt_resp.status_code == 400

        # 2. Spoofed .pdf with non-PDF bytes -> 400
        spoof_resp = await client.post(
            "/api/documents/upload",
            files={"file": ("falso.pdf", b"not a real pdf binary", "application/pdf")},
        )
        assert spoof_resp.status_code == 400

        # 3. Valid PDF header in mock mode (no GEMINI_API_KEY) -> rejected as unverified, NEVER falsely auto-approved
        real_pdf_resp = await client.post(
            "/api/documents/upload",
            files={"file": ("aleatorio.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf")},
        )
        assert real_pdf_resp.status_code == 201
        uploaded_id = real_pdf_resp.json()["id"]

        detail = (await client.get(f"/api/documents/{uploaded_id}")).json()
        assert detail["status"] == "REJECTED"
        assert detail["extraction"]["validation_issues"][0]["code"] == "NOT_A_FINANCIAL_DOCUMENT"


async def test_overview_and_delete_document():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/api/documents/demo?scenario=valid")
        assert created.status_code == 201
        doc_id = created.json()["id"]

        overview_resp = await client.get("/api/overview")
        assert overview_resp.status_code == 200
        overview = overview_resp.json()
        assert "metrics" in overview
        assert any(d["id"] == doc_id for d in overview["documents"])

        del_resp = await client.delete(f"/api/documents/{doc_id}")
        assert del_resp.status_code == 204

        missing_resp = await client.get(f"/api/documents/{doc_id}")
        assert missing_resp.status_code == 404


async def test_duplicate_invoice_detection_and_csv_export():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.post("/api/documents/demo?scenario=valid")
        assert first.status_code == 201
        first_id = first.json()["id"]

        first_detail = (await client.get(f"/api/documents/{first_id}")).json()
        assert first_detail["status"] == "AUTO_APPROVED"

        # Second identical valid invoice must be flagged as DUPLICATE_INVOICE -> NEEDS_REVIEW
        second = await client.post("/api/documents/demo?scenario=valid")
        assert second.status_code == 201
        second_id = second.json()["id"]

        second_detail = (await client.get(f"/api/documents/{second_id}")).json()
        assert second_detail["status"] == "NEEDS_REVIEW"
        codes = [i["code"] for i in second_detail["extraction"]["validation_issues"]]
        assert "DUPLICATE_INVOICE" in codes

        # Export CSV should include UTF-8 BOM, PT-BR semicolon delimiter and both documents
        csv_resp = await client.get("/api/documents/export")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        csv_text = csv_resp.content.decode("utf-8-sig")
        assert "ID;Cliente;Arquivo;Status;Fornecedor;CNPJ;Numero_Nota" in csv_text
        assert "NF-2026-0915" in csv_text
        assert "DUPLICATE_INVOICE" in csv_text


async def test_batch_upload_handles_mixed_valid_and_invalid_files():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/documents/upload-batch",
            files=[
                ("files", ("doc1.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf")),
                ("files", ("invalido.txt", b"nao e pdf", "text/plain")),
            ],
        )
        assert resp.status_code == 201
        body = resp.json()
        assert len(body["uploaded"]) == 1
        assert len(body["errors"]) == 1
        assert body["errors"][0]["filename"] == "invalido.txt"


async def test_auth_and_multi_tenant_isolation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Register Org A
        reg_a = await client.post(
            "/api/auth/register",
            json={
                "organization_name": "BPO Alfa Ltda",
                "name": "Ana Alfa",
                "email": "ana@bpoalfa.com.br",
                "password": "senha-forte-123",
            },
        )
        assert reg_a.status_code == 201
        token_a = reg_a.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        # Login Org A works
        login_a = await client.post(
            "/api/auth/login",
            json={"email": "ana@bpoalfa.com.br", "password": "senha-forte-123"},
        )
        assert login_a.status_code == 200
        assert login_a.json()["user"]["organization_name"] == "BPO Alfa Ltda"

        # Register Org B
        reg_b = await client.post(
            "/api/auth/register",
            json={
                "organization_name": "Contabilidade Beta",
                "name": "Carlos Beta",
                "email": "carlos@beta.com.br",
                "password": "outra-senha-456",
            },
        )
        assert reg_b.status_code == 201
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # Org A creates a valid demo document
        doc_a_resp = await client.post("/api/documents/demo?scenario=valid", headers=headers_a)
        assert doc_a_resp.status_code == 201
        doc_a_id = doc_a_resp.json()["id"]

        # Org A sees its document
        ov_a = (await client.get("/api/overview", headers=headers_a)).json()
        assert any(d["id"] == doc_a_id for d in ov_a["documents"])

        # Org B cannot list, view, or delete Org A's document
        ov_b = (await client.get("/api/overview", headers=headers_b)).json()
        assert all(d["id"] != doc_a_id for d in ov_b["documents"])
        assert (await client.get(f"/api/documents/{doc_a_id}", headers=headers_b)).status_code == 404
        assert (await client.delete(f"/api/documents/{doc_a_id}", headers=headers_b)).status_code == 404

        # Org B creating the same valid invoice must NOT collide with Org A's duplicate check
        doc_b_resp = await client.post("/api/documents/demo?scenario=valid", headers=headers_b)
        assert doc_b_resp.status_code == 201
        doc_b_detail = (
            await client.get(f"/api/documents/{doc_b_resp.json()['id']}", headers=headers_b)
        ).json()
        assert doc_b_detail["status"] == "AUTO_APPROVED"


async def test_cnpj_lookup_handles_active_inactive_and_not_found(monkeypatch):
    from app.services import cnpj_lookup

    cnpj_lookup.clear_cnpj_cache()

    class DummyResp:
        def __init__(self, status_code: int, payload: dict | None = None):
            self.status_code = status_code
            self._payload = payload or {}

        def json(self):
            return self._payload

    responses = {
        "11222333000181": DummyResp(
            200, {"descricao_situacao_cadastral": "ATIVA", "situacao_cadastral": 2, "razao_social": "EMPRESA OK"}
        ),
        "22333444000155": DummyResp(
            200, {"descricao_situacao_cadastral": "BAIXADA", "situacao_cadastral": 8}
        ),
        "33444555000122": DummyResp(404),
    }

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            digits = url.rsplit("/", 1)[-1]
            return responses[digits]

    monkeypatch.setattr(cnpj_lookup.httpx, "AsyncClient", DummyClient)

    active = await cnpj_lookup.lookup_cnpj_status("11.222.333/0001-81")
    assert active is not None and active.found and active.is_active

    inactive = await cnpj_lookup.lookup_cnpj_status("22.333.444/0001-55")
    assert inactive is not None and inactive.found and not inactive.is_active
    assert inactive.status_label == "BAIXADA"

    missing = await cnpj_lookup.lookup_cnpj_status("33.444.555/0001-22")
    assert missing is not None and not missing.found and not missing.is_active


async def test_reprocess_document_and_gemini_fallback(monkeypatch):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/api/documents/demo?scenario=valid")
        assert created.status_code == 201
        doc_id = created.json()["id"]

        reproc = await client.post(f"/api/documents/{doc_id}/reprocess")
        assert reproc.status_code == 200
        detail = (await client.get(f"/api/documents/{doc_id}")).json()
        actions = [log["action"] for log in detail["audit_logs"]]
        assert "DOCUMENT_REPROCESSED" in actions

    # Unit-test Gemini transient 503 retry + fallback to secondary model
    from app.schemas.document import ExtractedInvoiceSchema
    from app.services import ai_extractor

    calls: list[str] = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            calls.append(model)
            if model == "gemini-primary":
                raise RuntimeError("503 UNAVAILABLE: high demand")

            class FakeResp:
                parsed = ExtractedInvoiceSchema(is_financial_document=True, total_amount=100.0)
                text = ""
                usage_metadata = None

            return FakeResp()

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    class FakeSettings:
        effective_ai_provider = "gemini"
        gemini_api_key = "fake-key"
        gemini_model = "gemini-primary"
        gemini_fallback_model = "gemini-fallback"

    monkeypatch.setattr(ai_extractor, "get_settings", lambda: FakeSettings())
    monkeypatch.setattr(ai_extractor.genai, "Client", FakeClient)
    monkeypatch.setattr(ai_extractor.time, "sleep", lambda _: None)

    result = ai_extractor.extract_invoice_with_ai(b"%PDF-1.4", "application/pdf", "a.pdf")
    assert result.model_name == "gemini-fallback"
    assert calls == ["gemini-primary", "gemini-primary", "gemini-fallback"]


async def test_one_click_demo_login_seeds_sample_invoices():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        demo_resp = await client.post("/api/auth/demo")
        assert demo_resp.status_code == 200
        body = demo_resp.json()
        assert body["access_token"]
        assert body["user"]["email"] == "demo@docaudit.ai"

        headers = {"Authorization": f"Bearer {body['access_token']}"}
        ov = await client.get("/api/overview", headers=headers)
        assert ov.status_code == 200
        docs = ov.json()["documents"]
        assert len(docs) >= 2
        statuses = {d["status"] for d in docs}
        assert "AUTO_APPROVED" in statuses
        assert "NEEDS_REVIEW" in statuses

        # Calling /api/auth/demo again reuses the existing sandbox without duplicating seed docs
        demo_again = await client.post("/api/auth/demo")
        assert demo_again.status_code == 200
        ov_again = await client.get("/api/overview", headers=headers)
        assert len(ov_again.json()["documents"]) == len(docs)

