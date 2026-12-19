import type {
  BatchUploadResponse,
  DashboardMetrics,
  DocumentDetail,
  DocumentSummary,
  OverviewResponse,
} from "@/types/document";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export async function fetchOverview(status?: string): Promise<OverviewResponse> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(`${API_URL}/api/overview${query}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Falha ao carregar painel de auditoria");
  return res.json();
}

export async function deleteDocument(id: string): Promise<void> {
  const res = await fetch(`${API_URL}/api/documents/${id}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Falha ao excluir documento");
}

export async function fetchMetrics(): Promise<DashboardMetrics> {
  const res = await fetch(`${API_URL}/api/metrics`, { cache: "no-store" });
  if (!res.ok) throw new Error("Falha ao carregar metricas");
  return res.json();
}

export async function fetchDocuments(status?: string): Promise<DocumentSummary[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(`${API_URL}/api/documents${query}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Falha ao carregar documentos");
  return res.json();
}

export async function fetchDocumentDetail(id: string): Promise<DocumentDetail> {
  const res = await fetch(`${API_URL}/api/documents/${id}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Documento nao encontrado");
  return res.json();
}

export async function uploadDocument(file: File): Promise<DocumentSummary> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_URL}/api/documents/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro no upload" }));
    throw new Error(err.detail || "Erro no upload");
  }
  return res.json();
}

export async function createDemoDocument(
  scenario: "valid" | "divergent"
): Promise<DocumentSummary> {
  const res = await fetch(`${API_URL}/api/documents/demo?scenario=${scenario}`, {
    method: "POST",
  });
  if (!res.ok) throw new Error("Erro ao gerar documento demo");
  return res.json();
}

export async function submitHumanReview(
  id: string,
  payload: {
    decision: "APPROVED" | "REJECTED";
    actor: string;
    notes?: string;
    supplier_name?: string | null;
    supplier_cnpj?: string | null;
    invoice_number?: string | null;
    issue_date?: string | null;
    due_date?: string | null;
    subtotal?: number | null;
    tax_amount?: number | null;
    total_amount?: number | null;
  }
): Promise<DocumentDetail> {
  const res = await fetch(`${API_URL}/api/documents/${id}/review`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro ao salvar revisao" }));
    throw new Error(err.detail || "Erro ao salvar revisao");
  }
  return res.json();
}

export async function uploadDocumentsBatch(
  files: File[]
): Promise<BatchUploadResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  const res = await fetch(`${API_URL}/api/documents/upload-batch`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro no upload em lote" }));
    throw new Error(err.detail || "Erro no upload em lote");
  }
  return res.json();
}

export function getExportCsvUrl(status?: string): string {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return `${API_URL}/api/documents/export${query}`;
}

export function getDocumentFileUrl(id: string): string {
  return `${API_URL}/api/documents/${id}/file`;
}
