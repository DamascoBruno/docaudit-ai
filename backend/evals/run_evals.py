"""
Automated Evaluation Suite for DocAudit AI.

Measures:
- Extraction schema fidelity (JSON roundtrip through extractor)
- Deterministic business rule detection accuracy (expected vs detected issue codes)
- Routing accuracy (AUTO_APPROVED vs NEEDS_REVIEW)
- Latency and estimated token cost

Run:
    cd backend
    uv run python evals/run_evals.py
"""

import json
import os
import sys
from datetime import date
from pathlib import Path

# Default to deterministic mock mode for CI unless --live is passed
if "--live" not in sys.argv:
    os.environ["AI_PROVIDER"] = "mock"

# Ensure backend/ is importable when running as a script
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ai_extractor import extract_invoice_with_ai
from app.services.validator import validate_extraction


def run_evals() -> int:
    dataset_path = Path(__file__).resolve().parent / "dataset.json"
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))

    total = len(cases)
    routing_correct = 0
    rule_exact_match = 0
    latencies: list[int] = []
    total_cost = 0.0

    print("\n=== DocAudit AI - Evaluation Suite ===")
    print(f"Dataset: {total} casos de teste\n")

    for case in cases:
        # Wrap payload as a synthetic document with embedded metadata for deterministic eval
        raw_doc = f"<!-- DOCAUDIT_META:{json.dumps(case['payload'])} -->\nInvoice {case['id']}".encode()
        extraction = extract_invoice_with_ai(raw_doc, "text/html", f"{case['id']}.html")
        issues, confidence, auto_approve = validate_extraction(
            extraction.data,
            confidence_threshold=0.85,
            today=date(2026, 12, 17),
        )

        latencies.append(extraction.latency_ms)
        total_cost += extraction.estimated_cost_usd

        detected_codes = sorted({i.code for i in issues})
        expected_codes = sorted(case["expected_issue_codes"])

        route_ok = auto_approve == case["expected_auto_approve"]
        rules_ok = detected_codes == expected_codes
        if route_ok:
            routing_correct += 1
        if rules_ok:
            rule_exact_match += 1

        status_icon = "PASS" if (route_ok and rules_ok) else "FAIL"
        print(
            f"[{status_icon}] {case['id']:<24} | conf={confidence:.2f} "
            f"| route={'AUTO' if auto_approve else 'REVIEW':<6} "
            f"| issues={detected_codes}"
        )

    avg_latency = sum(latencies) / max(len(latencies), 1)
    routing_acc = (routing_correct / total) * 100
    rule_acc = (rule_exact_match / total) * 100

    print("\n--- Resumo das Metricas ---")
    print(f"Acuracia de Roteamento (Auto vs Review): {routing_correct}/{total} ({routing_acc:.1f}%)")
    print(f"Acuracia Exata de Regras de Negocio:     {rule_exact_match}/{total} ({rule_acc:.1f}%)")
    print(f"Latencia Media por Documento:            {avg_latency:.1f} ms")
    print(f"Custo Estimado Total (USD):              ${total_cost:.6f}\n")

    return 0 if (routing_correct == total and rule_exact_match == total) else 1


if __name__ == "__main__":
    raise SystemExit(run_evals())
