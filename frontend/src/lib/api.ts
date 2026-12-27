import type {
  AuthMeResponse,
  AuthTokenResponse,
  BatchUploadResponse,
  DashboardMetrics,
  DocumentDetail,
  DocumentSummary,
  OverviewResponse,
} from "@/types/document";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

const TOKEN_KEY = "docaudit_access_token";
export const AUTH_CHANGE_EVENT = "docaudit-auth-change";
export const OPEN_AUTH_MODAL_EVENT = "docaudit-open-auth-modal";

export function openAuthModal(mode: "login" | "register" = "register"): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(OPEN_AUTH_MODAL_EVENT, { detail: { mode } }));
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, token);
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

export function clearAuthToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getAuthToken();
  return {
    ...(extra ?? {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export async function fetchAuthMe(): Promise<AuthMeResponse> {
  const res = await fetch(`${API_URL}/api/auth/me`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Falha ao verificar sessão");
  return res.json();
}

export async function registerAccount(payload: {
  organization_name: string;
  name: string;
  email: string;
  password: string;
}): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_URL}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro ao criar conta" }));
    throw new Error(err.detail || "Erro ao criar conta");
  }
  return res.json();
}

export async function loginAccount(payload: {
  email: string;
  password: string;
}): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Credenciais inválidas" }));
    throw new Error(err.detail || "Credenciais inválidas");
  }
  return res.json();
}

export async function loginDemoAccount(): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_URL}/api/auth/demo`, {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro ao iniciar modo demonstração" }));
    throw new Error(err.detail || "Erro ao iniciar modo demonstração");
  }
  return res.json();
}

export async function fetchOverview(
  status?: string,
  clientName?: string
): Promise<OverviewResponse> {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (clientName) params.set("client_name", clientName);
  const qs = params.toString();
  const res = await fetch(`${API_URL}/api/overview${qs ? `?${qs}` : ""}`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  if (res.status === 401) throw new Error("AUTH_REQUIRED");
  if (!res.ok) throw new Error("Falha ao carregar painel de auditoria");
  return res.json();
}

export async function deleteDocument(id: string): Promise<void> {
  const res = await fetch(`${API_URL}/api/documents/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Falha ao excluir documento");
}

export async function reprocessDocument(id: string): Promise<DocumentSummary> {
  const res = await fetch(`${API_URL}/api/documents/${id}/reprocess`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Falha ao reprocessar documento" }));
    throw new Error(err.detail || "Falha ao reprocessar documento");
  }
  return res.json();
}

export async function fetchMetrics(): Promise<DashboardMetrics> {
  const res = await fetch(`${API_URL}/api/metrics`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Falha ao carregar metricas");
  return res.json();
}

export async function fetchDocuments(status?: string): Promise<DocumentSummary[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(`${API_URL}/api/documents${query}`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Falha ao carregar documentos");
  return res.json();
}

export async function fetchDocumentDetail(id: string): Promise<DocumentDetail> {
  const res = await fetch(`${API_URL}/api/documents/${id}`, {
    cache: "no-store",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Documento nao encontrado");
  return res.json();
}

export async function uploadDocument(
  file: File,
  clientName?: string
): Promise<DocumentSummary> {
  const form = new FormData();
  form.append("file", file);
  if (clientName && clientName.trim()) {
    form.append("client_name", clientName.trim());
  }
  const res = await fetch(`${API_URL}/api/documents/upload`, {
    method: "POST",
    headers: authHeaders(),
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
    headers: authHeaders(),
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
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro ao salvar revisao" }));
    throw new Error(err.detail || "Erro ao salvar revisao");
  }
  return res.json();
}

export async function uploadDocumentsBatch(
  files: File[],
  clientName?: string
): Promise<BatchUploadResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  if (clientName && clientName.trim()) {
    form.append("client_name", clientName.trim());
  }
  const res = await fetch(`${API_URL}/api/documents/upload-batch`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro no upload em lote" }));
    throw new Error(err.detail || "Erro no upload em lote");
  }
  return res.json();
}

export function getExportCsvUrl(status?: string, clientName?: string): string {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (clientName) params.set("client_name", clientName);
  const token = getAuthToken();
  if (token) params.set("token", token);
  const qs = params.toString();
  return `${API_URL}/api/documents/export${qs ? `?${qs}` : ""}`;
}

export function getDocumentFileUrl(id: string): string {
  const token = getAuthToken();
  const qs = token ? `?token=${encodeURIComponent(token)}` : "";
  return `${API_URL}/api/documents/${id}/file${qs}`;
}
