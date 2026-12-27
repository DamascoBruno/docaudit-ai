"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowUpRight,
  Building2,
  ChevronDown,
  Download,
  FileText,
  RefreshCw,
  RotateCcw,
  Trash2,
  Upload,
} from "lucide-react";

import { LandingPage } from "@/components/LandingPage";
import {
  AUTH_CHANGE_EVENT,
  createDemoDocument,
  deleteDocument,
  fetchAuthMe,
  fetchOverview,
  getAuthToken,
  getExportCsvUrl,
  reprocessDocument,
  uploadDocument,
  uploadDocumentsBatch,
} from "@/lib/api";
import type { DashboardMetrics, DocumentSummary } from "@/types/document";

const ALLOWED_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".webp"];
const MAX_FILE_BYTES = 15 * 1024 * 1024;
const BATCH_CHUNK_SIZE = 3;

const STATUS_META: Record<
  DocumentSummary["status"],
  { label: string; marker: string; text: string }
> = {
  PENDING: {
    label: "NA FILA",
    marker: "bg-[#a3a39e]",
    text: "text-[#52524e]",
  },
  PROCESSING: {
    label: "PROCESSANDO",
    marker: "bg-[#111111] animate-pulse",
    text: "text-[#111111]",
  },
  AUTO_APPROVED: {
    label: "AUTO-APROVADO",
    marker: "bg-[#166534]",
    text: "text-[#166534]",
  },
  NEEDS_REVIEW: {
    label: "REVISÃO",
    marker: "bg-[#b45309]",
    text: "text-[#92400e]",
  },
  APPROVED: {
    label: "APROVADO",
    marker: "bg-[#166534]",
    text: "text-[#166534]",
  },
  REJECTED: {
    label: "REJEITADO",
    marker: "bg-[#b91c1c]",
    text: "text-[#b91c1c]",
  },
  FAILED: {
    label: "ERRO",
    marker: "bg-[#b91c1c]",
    text: "text-[#b91c1c]",
  },
};

function formatCurrency(value: number | null) {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });
}

function formatDateTime(iso: string) {
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatMinutesSaved(minutes: number) {
  if (!minutes || minutes <= 0) return "0 min";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} min`;
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
}

export default function DashboardPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [clients, setClients] = useState<string[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [clientFilter, setClientFilter] = useState<string>("");
  const [uploadClient, setUploadClient] = useState<string>("");
  const [requiresAuth, setRequiresAuth] = useState<boolean>(false);
  const [initialLoaded, setInitialLoaded] = useState<boolean>(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reprocessingId, setReprocessingId] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [demoMenuOpen, setDemoMenuOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadData = useCallback(async () => {
    try {
      if (!getAuthToken()) {
        const me = await fetchAuthMe();
        if (me.auth_required && !me.user) {
          setDocs([]);
          setMetrics(null);
          setClients([]);
          setRequiresAuth(true);
          setError(null);
          return;
        }
      }

      const overview = await fetchOverview(
        filter || undefined,
        clientFilter || undefined
      );
      setMetrics(overview.metrics);
      setDocs(overview.documents);
      setClients(overview.clients ?? []);
      setRequiresAuth(false);
      setError(null);
    } catch (err) {
      if (err instanceof Error && err.message === "AUTH_REQUIRED") {
        setDocs([]);
        setMetrics(null);
        setClients([]);
        setRequiresAuth(true);
        setError(null);
      } else {
        setError(
          "Não foi possível conectar à API. Tente atualizar novamente em instantes."
        );
      }
    } finally {
      setInitialLoaded(true);
    }
  }, [filter, clientFilter]);

  useEffect(() => {
    loadData();
    window.addEventListener(AUTH_CHANGE_EVENT, loadData);
    return () => window.removeEventListener(AUTH_CHANGE_EVENT, loadData);
  }, [loadData]);

  // Only poll while there are documents actively being processed
  const hasInFlight = docs.some(
    (d) => d.status === "PENDING" || d.status === "PROCESSING"
  );
  useEffect(() => {
    if (!hasInFlight) return;
    const interval = setInterval(loadData, 3000);
    return () => clearInterval(interval);
  }, [hasInFlight, loadData]);

  async function processFiles(fileList: File[]) {
    if (fileList.length === 0) return;

    const validFiles: File[] = [];
    const localErrors: string[] = [];

    for (const file of fileList) {
      const lowerName = file.name.toLowerCase();
      const hasValidExt = ALLOWED_EXTENSIONS.some((ext) =>
        lowerName.endsWith(ext)
      );
      if (!hasValidExt) {
        localErrors.push(`${file.name}: formato não suportado`);
        continue;
      }
      if (file.size === 0 || file.size > MAX_FILE_BYTES) {
        localErrors.push(`${file.name}: tamanho inválido (máx. 15 MB)`);
        continue;
      }
      validFiles.push(file);
    }

    if (validFiles.length === 0) {
      setError(
        localErrors.length > 0
          ? `Nenhum arquivo válido: ${localErrors.slice(0, 3).join("; ")}.`
          : "Formato não suportado. Envie apenas PDF, PNG, JPG ou WEBP (máx. 15 MB)."
      );
      if (fileInputRef.current) fileInputRef.current.value = "";
      return;
    }

    setUploading(true);
    setError(null);
    setUploadProgress(
      validFiles.length > 1 ? { done: 0, total: validFiles.length } : null
    );
    try {
      const activeClient = uploadClient.trim() || clientFilter || undefined;
      if (validFiles.length === 1) {
        await uploadDocument(validFiles[0], activeClient);
        await loadData();
      } else {
        for (let i = 0; i < validFiles.length; i += BATCH_CHUNK_SIZE) {
          const chunk = validFiles.slice(i, i + BATCH_CHUNK_SIZE);
          const result = await uploadDocumentsBatch(chunk, activeClient);
          for (const err of result.errors) {
            localErrors.push(`${err.filename}: ${err.detail}`);
          }
          setUploadProgress({
            done: Math.min(i + chunk.length, validFiles.length),
            total: validFiles.length,
          });
          await loadData();
        }
      }
      if (localErrors.length > 0) {
        setError(
          `Alguns arquivos foram ignorados: ${localErrors.slice(0, 3).join("; ")}${
            localErrors.length > 3 ? ` (+${localErrors.length - 3})` : ""
          }.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao enviar arquivo(s)");
    } finally {
      setUploading(false);
      setUploadProgress(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files ? Array.from(e.target.files) : [];
    if (files.length > 0) await processFiles(files);
  }

  async function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    const files = e.dataTransfer.files ? Array.from(e.dataTransfer.files) : [];
    if (files.length > 0) await processFiles(files);
  }

  async function handleDemo(scenario: "valid" | "divergent") {
    setDemoMenuOpen(false);
    setUploading(true);
    setError(null);
    try {
      await createDemoDocument(scenario);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao gerar exemplo");
    } finally {
      setUploading(false);
    }
  }

  async function handleReprocess(id: string) {
    setReprocessingId(id);
    setError(null);
    try {
      await reprocessDocument(id);
      await loadData();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erro ao reprocessar documento"
      );
    } finally {
      setReprocessingId(null);
    }
  }

  async function handleDelete(id: string) {
    setDeletingId(id);
    setError(null);
    try {
      await deleteDocument(id);
      await loadData();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erro ao excluir documento"
      );
    } finally {
      setDeletingId(null);
    }
  }

  if (!initialLoaded) {
    return (
      <main className="mx-auto flex min-h-[60vh] max-w-[1200px] items-center justify-center px-6 py-16">
        <p className="font-mono text-xs uppercase tracking-[0.16em] text-[#6b6b66]">
          Carregando DocAudit AI...
        </p>
      </main>
    );
  }

  if (requiresAuth) {
    return <LandingPage />;
  }

  return (
    <main className="mx-auto max-w-[1440px] px-6 py-8">
      {/* Editorial Swiss Header */}
      <div className="flex flex-col justify-between gap-4 border-b border-[#d4d4d0] pb-6 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-[#6b6b66]">
            PAINEL DE AUDITORIA FISCAL
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[#111111]">
            Documentos &amp; Validação
          </h1>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <button
              type="button"
              onClick={() => setDemoMenuOpen((v) => !v)}
              disabled={uploading}
              className="inline-flex items-center gap-1.5 border border-[#c8c8c4] bg-white px-3 py-2 text-xs font-medium text-[#111111] transition hover:border-[#111111] disabled:opacity-50"
            >
              Simular documento
              <ChevronDown className="h-3.5 w-3.5 text-[#6b6b66]" />
            </button>

            {demoMenuOpen && (
              <div className="absolute right-0 z-20 mt-1 w-64 border border-[#111111] bg-white p-1 shadow-sm">
                <button
                  type="button"
                  onClick={() => handleDemo("divergent")}
                  className="flex w-full flex-col items-start px-3 py-2 text-left transition hover:bg-[#f2f2f0]"
                >
                  <span className="text-xs font-medium text-[#111111]">
                    NF com divergências fiscais
                  </span>
                  <span className="text-[11px] text-[#6b6b66]">
                    CNPJ inválido, soma divergente e vencimento
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => handleDemo("valid")}
                  className="flex w-full flex-col items-start px-3 py-2 text-left transition hover:bg-[#f2f2f0]"
                >
                  <span className="text-xs font-medium text-[#111111]">
                    NF válida (auto-aprovação)
                  </span>
                  <span className="text-[11px] text-[#6b6b66]">
                    Passa em todas as regras determinísticas
                  </span>
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="inline-flex items-center gap-2 border border-[#111111] bg-[#111111] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#2a2a28] disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" />
            {uploading ? "Enviando..." : "Enviar PDF / Imagem"}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,.webp"
            className="hidden"
            onChange={handleFileChange}
          />
        </div>
      </div>

      {uploadProgress && (
        <div className="mt-5 border border-[#111111] bg-white px-4 py-3">
          <div className="flex items-center justify-between font-mono text-[11px] text-[#111111]">
            <span>
              PROCESSANDO LOTE: {uploadProgress.done} / {uploadProgress.total}{" "}
              ARQUIVOS
            </span>
            <span>
              {Math.round((uploadProgress.done / uploadProgress.total) * 100)}%
            </span>
          </div>
          <div className="mt-2 h-1.5 w-full bg-[#e6e6e2]">
            <div
              className="h-full bg-[#111111] transition-all duration-300"
              style={{
                width: `${Math.round(
                  (uploadProgress.done / uploadProgress.total) * 100
                )}%`,
              }}
            />
          </div>
        </div>
      )}

      {error && (
        <div className="mt-5 flex items-center gap-2.5 border border-[#b91c1c] bg-white px-4 py-3 text-xs font-medium text-[#b91c1c]">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Architectural Business Metric Grid */}
      <section className="mt-6 grid grid-cols-2 divide-y divide-[#d4d4d0] border border-[#d4d4d0] bg-white sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div className="p-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#6b6b66]">
            NOTAS AUDITADAS
          </p>
          <div className="mt-2.5 flex items-baseline gap-2.5">
            <span className="tabular-nums text-3xl font-semibold tracking-tight text-[#111111]">
              {metrics?.total_documents ?? 0}
            </span>
            <span className="font-mono text-[11px] text-[#166534]">
              {metrics?.auto_approval_rate ?? 0}% auto
            </span>
          </div>
        </div>

        <div className="p-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#6b6b66]">
            VALOR AUDITADO
          </p>
          <div className="mt-2.5 flex flex-col">
            <span className="tabular-nums text-2xl font-semibold tracking-tight text-[#111111]">
              {formatCurrency(metrics?.total_audited_amount ?? 0)}
            </span>
            <span className="mt-0.5 font-mono text-[11px] text-[#6b6b66]">
              {(metrics?.auto_approved ?? 0) + (metrics?.approved_by_human ?? 0)}{" "}
              aprovadas
            </span>
          </div>
        </div>

        <div className="p-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#6b6b66]">
            VALOR EM RISCO BLOQUEADO
          </p>
          <div className="mt-2.5 flex flex-col">
            <span
              className={`tabular-nums text-2xl font-semibold tracking-tight ${
                (metrics?.at_risk_amount ?? 0) > 0
                  ? "text-[#92400e]"
                  : "text-[#111111]"
              }`}
            >
              {formatCurrency(metrics?.at_risk_amount ?? 0)}
            </span>
            <span className="mt-0.5 font-mono text-[11px] text-[#6b6b66]">
              {metrics?.needs_review ?? 0} em revisão
            </span>
          </div>
        </div>

        <div className="p-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#6b6b66]">
            TEMPO ECONOMIZADO
          </p>
          <div className="mt-2.5 flex items-baseline gap-2">
            <span className="tabular-nums text-2xl font-semibold tracking-tight text-[#111111]">
              {formatMinutesSaved(metrics?.estimated_minutes_saved ?? 0)}
            </span>
          </div>
          <p className="mt-0.5 font-mono text-[11px] text-[#6b6b66]">
            estimativa ~4 min/nota
          </p>
        </div>
      </section>

      {/* Client Tag + Dropzone Strip */}
      <div className="mt-5 flex flex-col gap-2 sm:flex-row sm:items-stretch">
        <div className="flex items-center gap-2 border border-[#d4d4d0] bg-white px-3 py-2 sm:w-72">
          <Building2 className="h-3.5 w-3.5 shrink-0 text-[#6b6b66]" />
          <input
            type="text"
            list="docaudit-clients-list"
            value={uploadClient}
            onChange={(e) => setUploadClient(e.target.value)}
            placeholder="Cliente / carteira (opcional)"
            className="w-full bg-transparent text-xs text-[#111111] placeholder:text-[#8a8a84] focus:outline-none"
          />
          <datalist id="docaudit-clients-list">
            {clients.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`flex flex-1 cursor-pointer items-center justify-between border border-dashed px-4 py-3 transition ${
            dragging
              ? "border-[#111111] bg-white"
              : "border-[#b8b8b2] bg-[#fafaf8] hover:border-[#111111] hover:bg-white"
          }`}
        >
          <div className="flex items-center gap-3 text-xs text-[#444440]">
            <Upload className="h-3.5 w-3.5 text-[#6b6b66]" />
            <span>
              <strong className="font-medium text-[#111111]">
                Arraste uma ou várias notas fiscais (PDF, PNG, JPG ou WEBP)
              </strong>{" "}
              ou clique para enviar em lote
            </span>
          </div>
          <span className="hidden font-mono text-[11px] text-[#6b6b66] sm:inline">
            ATÉ 50 ARQUIVOS · MAX 15 MB
          </span>
        </div>
      </div>

      {/* Swiss Data Table */}
      <section className="mt-5 border border-[#d4d4d0] bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#d4d4d0] px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-1">
            {[
              { value: "", label: "Todos" },
              { value: "NEEDS_REVIEW", label: "Revisão" },
              { value: "AUTO_APPROVED", label: "Auto-aprovados" },
              { value: "APPROVED", label: "Aprovados" },
              { value: "REJECTED", label: "Rejeitados" },
            ].map((tab) => (
              <button
                key={tab.value}
                type="button"
                onClick={() => setFilter(tab.value)}
                className={`px-2.5 py-1 text-xs font-medium transition ${
                  filter === tab.value
                    ? "bg-[#111111] text-white"
                    : "text-[#52524e] hover:bg-[#f2f2f0] hover:text-[#111111]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {clients.length > 0 && (
              <select
                value={clientFilter}
                onChange={(e) => setClientFilter(e.target.value)}
                aria-label="Filtrar por cliente"
                className="border border-[#c8c8c4] bg-white px-2.5 py-1 text-xs text-[#111111] focus:border-[#111111] focus:outline-none"
              >
                <option value="">Todos os clientes</option>
                {clients.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            )}
            {docs.length > 0 && (
              <a
                href={getExportCsvUrl(
                  filter || undefined,
                  clientFilter || undefined
                )}
                download
                className="inline-flex items-center gap-1.5 border border-[#c8c8c4] bg-white px-2.5 py-1 font-mono text-[11px] text-[#111111] transition hover:border-[#111111]"
              >
                <Download className="h-3 w-3" />
                EXPORTAR CSV
              </a>
            )}
            <button
              type="button"
              onClick={loadData}
              className="inline-flex items-center gap-1.5 px-2 py-1 font-mono text-[11px] text-[#52524e] transition hover:text-[#111111]"
            >
              <RefreshCw className="h-3 w-3" />
              ATUALIZAR
            </button>
          </div>
        </div>

        {docs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <FileText className="h-6 w-6 text-[#a3a39e]" />
            <p className="mt-3 text-sm font-medium text-[#111111]">
              Nenhum documento na fila
            </p>
            <p className="mt-1 max-w-sm text-xs text-[#6b6b66]">
              Envie um arquivo acima ou use &ldquo;Simular documento&rdquo; para
              executar o pipeline completo.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="border-b border-[#d4d4d0] bg-[#fafaf8] font-mono text-[10px] uppercase tracking-[0.12em] text-[#6b6b66]">
                <tr>
                  <th className="px-3 py-2.5">Fornecedor / Arquivo</th>
                  <th className="whitespace-nowrap px-3 py-2.5">Status</th>
                  <th className="whitespace-nowrap px-3 py-2.5 text-right">
                    Valor total
                  </th>
                  <th className="hidden whitespace-nowrap px-3 py-2.5 md:table-cell">
                    Confiança
                  </th>
                  <th className="whitespace-nowrap px-3 py-2.5">Auditoria</th>
                  <th className="hidden whitespace-nowrap px-3 py-2.5 xl:table-cell">
                    Data
                  </th>
                  <th className="whitespace-nowrap px-3 py-2.5 text-right">
                    Ações
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e6e6e2] text-[13px]">
                {docs.map((doc) => {
                  const status = STATUS_META[doc.status] ?? STATUS_META.PENDING;
                  const confPct =
                    doc.overall_confidence !== null
                      ? Math.round(doc.overall_confidence * 100)
                      : null;

                  if (initialLoaded && requiresAuth) {
    return <LandingPage />;
  }

  return (
                    <tr
                      key={doc.id}
                      className="group transition hover:bg-[#fafaf8]"
                    >
                      <td className="max-w-[200px] px-3 py-3 sm:max-w-[260px]">
                        <Link
                          href={`/documents/${doc.id}`}
                          className="block truncate font-medium text-[#111111] group-hover:underline"
                          title={doc.supplier_name || doc.filename}
                        >
                          {doc.supplier_name || doc.filename}
                        </Link>
                        <div className="mt-0.5 flex items-center gap-1.5">
                          {doc.client_name && (
                            <span className="shrink-0 border border-[#d4d4d0] bg-[#f2f2f0] px-1.5 py-0.5 font-mono text-[10px] text-[#444440]">
                              {doc.client_name}
                            </span>
                          )}
                          <p
                            className="truncate font-mono text-[11px] text-[#6b6b66]"
                            title={doc.filename}
                          >
                            {doc.filename}
                          </p>
                        </div>
                      </td>

                      <td className="whitespace-nowrap px-3 py-3">
                        <span
                          className={`inline-flex items-center gap-2 font-mono text-[11px] font-medium ${status.text}`}
                        >
                          <span
                            className={`inline-block h-1.5 w-1.5 ${status.marker}`}
                          />
                          {status.label}
                        </span>
                      </td>

                      <td className="tabular-nums whitespace-nowrap px-3 py-3 text-right font-mono text-[13px] font-medium text-[#111111]">
                        {formatCurrency(doc.total_amount)}
                      </td>

                      <td className="hidden whitespace-nowrap px-3 py-3 md:table-cell">
                        {confPct !== null ? (
                          <div className="flex items-center gap-2">
                            <div className="h-1 w-12 bg-[#e6e6e2]">
                              <div
                                className={`h-full ${
                                  confPct >= 85
                                    ? "bg-[#111111]"
                                    : confPct >= 70
                                      ? "bg-[#92400e]"
                                      : "bg-[#b91c1c]"
                                }`}
                                style={{ width: `${confPct}%` }}
                              />
                            </div>
                            <span className="tabular-nums font-mono text-[11px] text-[#52524e]">
                              {confPct}%
                            </span>
                          </div>
                        ) : (
                          <span className="text-[#a3a39e]">—</span>
                        )}
                      </td>

                      <td className="whitespace-nowrap px-3 py-3">
                        {doc.issues_count > 0 ? (
                          <span className="font-mono text-[11px] font-medium text-[#b91c1c]">
                            {doc.issues_count}{" "}
                            {doc.issues_count === 1 ? "ALERTA" : "ALERTAS"}
                          </span>
                        ) : (
                          <span className="font-mono text-[11px] text-[#6b6b66]">
                            OK
                          </span>
                        )}
                      </td>

                      <td className="tabular-nums hidden whitespace-nowrap px-3 py-3 font-mono text-[11px] text-[#6b6b66] xl:table-cell">
                        {formatDateTime(doc.created_at)}
                      </td>

                      <td className="whitespace-nowrap px-3 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {doc.status === "FAILED" && (
                            <button
                              type="button"
                              onClick={() => handleReprocess(doc.id)}
                              disabled={reprocessingId === doc.id}
                              title={doc.error_message || "Reprocessar documento"}
                              className="inline-flex items-center gap-1 border border-[#b91c1c] bg-white px-2.5 py-1 font-mono text-[11px] text-[#b91c1c] transition hover:bg-[#b91c1c] hover:text-white disabled:opacity-40"
                            >
                              <RotateCcw className="h-3 w-3" />
                              {reprocessingId === doc.id ? "..." : "REPROCESSAR"}
                            </button>
                          )}
                          <Link
                            href={`/documents/${doc.id}`}
                            className="inline-flex items-center gap-1 border border-[#d4d4d0] bg-white px-2.5 py-1 font-mono text-[11px] text-[#111111] transition hover:border-[#111111] hover:bg-[#111111] hover:text-white"
                          >
                            {doc.status === "NEEDS_REVIEW"
                              ? "AUDITAR"
                              : "ABRIR"}
                            <ArrowUpRight className="h-3 w-3" />
                          </Link>
                          <button
                            type="button"
                            onClick={() => handleDelete(doc.id)}
                            disabled={deletingId === doc.id}
                            title="Excluir documento"
                            className="inline-flex items-center justify-center border border-transparent p-1.5 text-[#6b6b66] transition hover:border-[#b91c1c] hover:text-[#b91c1c] disabled:opacity-40"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
