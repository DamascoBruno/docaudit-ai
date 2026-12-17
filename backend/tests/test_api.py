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
