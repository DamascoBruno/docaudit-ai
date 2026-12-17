"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowUpRight,
  ChevronDown,
  FileText,
  RefreshCw,
  UploadCloud,
} from "lucide-react";

import {
  createDemoDocument,
  fetchDocuments,
  fetchMetrics,
  uploadDocument,
} from "@/lib/api";
import type { DashboardMetrics, DocumentSummary } from "@/types/document";

const STATUS_META: Record<
  DocumentSummary["status"],
  { label: string; dot: string; text: string; bg: string }
> = {
  PENDING: {
    label: "Na fila",
    dot: "bg-neutral-400",
    text: "text-neutral-700",
    bg: "bg-neutral-100",
  },
  PROCESSING: {
    label: "Processando",
    dot: "bg-blue-500 animate-pulse",
    text: "text-blue-700",
    bg: "bg-blue-50",
  },
  AUTO_APPROVED: {
    label: "Auto-aprovado",
    dot: "bg-emerald-500",
    text: "text-emerald-800",
    bg: "bg-emerald-50",
  },
  NEEDS_REVIEW: {
    label: "Revisão pendente",
    dot: "bg-amber-500",
    text: "text-amber-800",
    bg: "bg-amber-50",
  },
  APPROVED: {
    label: "Aprovado",
    dot: "bg-emerald-600",
    text: "text-emerald-800",
    bg: "bg-emerald-50",
  },
  REJECTED: {
    label: "Rejeitado",
    dot: "bg-red-500",
    text: "text-red-800",
    bg: "bg-red-50",
  },
  FAILED: {
    label: "Falha",
    dot: "bg-red-600",
    text: "text-red-800",
    bg: "bg-red-50",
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

export default function DashboardPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [demoMenuOpen, setDemoMenuOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [m, d] = await Promise.all([
        fetchMetrics(),
        fetchDocuments(filter || undefined),
      ]);
      setMetrics(m);
      setDocs(d);
      setError(null);
    } catch {
      setError(
        "Sem conexão com a API em http://localhost:8000. Verifique se o backend FastAPI está em execução."
      );
    }
  }, [filter]);

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 3000);
    return () => clearInterval(interval);
  }, [loadData]);

  async function processFile(file: File) {
    setUploading(true);
    setError(null);
    try {
      await uploadDocument(file);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao enviar arquivo");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) await processFile(file);
  }

  async function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) await processFile(file);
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

  return (
    <main className="mx-auto max-w-[1440px] px-5 py-7">
      {/* Page Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-neutral-950">
            Auditoria de Documentos
          </h1>
          <p className="mt-1 text-sm text-neutral-500">
            Extração estruturada de notas fiscais com validação determinística de
            CNPJ, somas e datas.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          {/* Demo dropdown */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setDemoMenuOpen((v) => !v)}
              disabled={uploading}
              className="inline-flex items-center gap-1.5 rounded-md border border-neutral-200 bg-white px-3 py-2 text-[13px] font-medium text-neutral-700 shadow-sm transition hover:bg-neutral-50 disabled:opacity-50"
            >
              Carregar exemplo
              <ChevronDown className="h-3.5 w-3.5 text-neutral-400" />
            </button>

            {demoMenuOpen && (
              <div className="absolute right-0 z-20 mt-1.5 w-64 rounded-lg border border-neutral-200 bg-white p-1.5 shadow-lg">
                <button
                  type="button"
                  onClick={() => handleDemo("divergent")}
                  className="flex w-full flex-col items-start rounded-md px-3 py-2 text-left transition hover:bg-neutral-50"
                >
                  <span className="text-[13px] font-medium text-neutral-900">
                    NF com divergências fiscais
                  </span>
                  <span className="text-xs text-neutral-500">
                    CNPJ inválido, soma incorreta e vencimento
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => handleDemo("valid")}
                  className="flex w-full flex-col items-start rounded-md px-3 py-2 text-left transition hover:bg-neutral-50"
                >
                  <span className="text-[13px] font-medium text-neutral-900">
                    NF válida (auto-aprovação)
                  </span>
                  <span className="text-xs text-neutral-500">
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
            className="inline-flex items-center gap-2 rounded-md bg-neutral-900 px-3.5 py-2 text-[13px] font-medium text-white shadow-sm transition hover:bg-neutral-800 disabled:opacity-50"
          >
            <UploadCloud className="h-4 w-4" />
            {uploading ? "Enviando..." : "Enviar documento"}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,.svg"
            className="hidden"
            onChange={handleFileChange}
          />
        </div>
      </div>

      {error && (
        <div className="mt-5 flex items-center gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
          <span>{error}</span>
        </div>
      )}

      {/* Hairline-divided KPI Strip (Stripe / Ramp style) */}
      <section className="mt-6 grid grid-cols-2 divide-y divide-neutral-200 overflow-hidden rounded-lg border border-neutral-200 bg-white sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div className="p-4 sm:p-5">
          <p className="text-xs font-medium text-neutral-500">
            Documentos processados
          </p>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="tabular-nums text-2xl font-semibold tracking-tight text-neutral-950">
              {metrics?.total_documents ?? 0}
            </span>
            <span className="text-xs text-neutral-500">
              {metrics?.auto_approval_rate ?? 0}% auto-aprovados
            </span>
          </div>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-xs font-medium text-neutral-500">
            Aguardando revisão
          </p>
          <div className="mt-2 flex items-baseline gap-2">
            <span
              className={`tabular-nums text-2xl font-semibold tracking-tight ${
                (metrics?.needs_review ?? 0) > 0
                  ? "text-amber-600"
                  : "text-neutral-950"
              }`}
            >
              {metrics?.needs_review ?? 0}
            </span>
            <span className="text-xs text-neutral-500">
              {metrics?.approved_by_human ?? 0} revisados
            </span>
          </div>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-xs font-medium text-neutral-500">
            Latência média da extração
          </p>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="tabular-nums text-2xl font-semibold tracking-tight text-neutral-950">
              {metrics ? `${Math.round(metrics.avg_latency_ms)} ms` : "—"}
            </span>
            <span className="tabular-nums font-mono text-xs text-neutral-500">
              ${metrics?.total_estimated_cost_usd.toFixed(5) ?? "0.00000"}
            </span>
          </div>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-xs font-medium text-neutral-500">
            Motor de extração
          </p>
          <div className="mt-2 flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                metrics?.active_ai_provider === "gemini"
                  ? "bg-emerald-500"
                  : "bg-neutral-400"
              }`}
            />
            <span className="text-sm font-semibold text-neutral-900">
              {metrics?.active_ai_provider === "gemini"
                ? "Google Gemini"
                : "Modo Demo (Local)"}
            </span>
          </div>
          <p className="mt-1 truncate font-mono text-[11px] text-neutral-500">
            {metrics?.active_model ?? "—"}
          </p>
        </div>
      </section>

      {/* Subtle Drag & Drop Bar */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`mt-5 flex cursor-pointer items-center justify-between rounded-lg border border-dashed px-4 py-3 text-sm transition ${
          dragging
            ? "border-neutral-900 bg-neutral-100"
            : "border-neutral-300 bg-white hover:border-neutral-400 hover:bg-neutral-50/70"
        }`}
      >
        <div className="flex items-center gap-3 text-neutral-600">
          <UploadCloud className="h-4 w-4 text-neutral-400" />
          <span className="text-[13px]">
            <strong className="font-medium text-neutral-900">
              Arraste uma nota fiscal (PDF, PNG ou JPG)
            </strong>{" "}
            ou clique aqui para iniciar a auditoria automática
          </span>
        </div>
        <span className="hidden text-xs text-neutral-400 sm:inline">
          Máx. 15 MB
        </span>
      </div>

      {/* Document Queue Table */}
      <section className="mt-5 overflow-hidden rounded-lg border border-neutral-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 px-4 py-3">
          <div className="flex items-center gap-1">
            {[
              { value: "", label: "Todos" },
              { value: "NEEDS_REVIEW", label: "Revisão pendente" },
              { value: "AUTO_APPROVED", label: "Auto-aprovados" },
              { value: "APPROVED", label: "Aprovados" },
              { value: "REJECTED", label: "Rejeitados" },
            ].map((tab) => (
              <button
                key={tab.value}
                type="button"
                onClick={() => setFilter(tab.value)}
                className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                  filter === tab.value
                    ? "bg-neutral-900 text-white"
                    : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-neutral-500 transition hover:bg-neutral-100 hover:text-neutral-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Atualizar
          </button>
        </div>

        {docs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-neutral-100 text-neutral-400">
              <FileText className="h-5 w-5" />
            </div>
            <p className="mt-3 text-sm font-medium text-neutral-900">
              Nenhum documento encontrado
            </p>
            <p className="mt-1 max-w-sm text-xs text-neutral-500">
              Envie um arquivo acima ou use &ldquo;Carregar exemplo&rdquo; para
              testar a extração e o motor de auditoria.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="border-b border-neutral-200 bg-neutral-50/80 text-[11px] font-medium uppercase tracking-wider text-neutral-500">
                <tr>
                  <th className="px-4 py-2.5">Fornecedor / Arquivo</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Valor total</th>
                  <th className="px-4 py-2.5">Confiança</th>
                  <th className="px-4 py-2.5">Auditoria</th>
                  <th className="px-4 py-2.5">Enviado em</th>
                  <th className="px-4 py-2.5 text-right" />
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100 text-[13px]">
                {docs.map((doc) => {
                  const status = STATUS_META[doc.status] ?? STATUS_META.PENDING;
                  const confPct =
                    doc.overall_confidence !== null
                      ? Math.round(doc.overall_confidence * 100)
                      : null;

                  return (
                    <tr
                      key={doc.id}
                      className="group transition hover:bg-neutral-50/90"
                    >
                      <td className="px-4 py-3">
                        <Link
                          href={`/documents/${doc.id}`}
                          className="block font-medium text-neutral-900 group-hover:text-neutral-950"
                        >
                          {doc.supplier_name || doc.filename}
                        </Link>
                        <p className="mt-0.5 truncate text-xs text-neutral-500">
                          {doc.filename}
                        </p>
                      </td>

                      <td className="px-4 py-3">
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${status.bg} ${status.text}`}
                        >
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${status.dot}`}
                          />
                          {status.label}
                        </span>
                      </td>

                      <td className="tabular-nums px-4 py-3 text-right font-mono font-medium text-neutral-900">
                        {formatCurrency(doc.total_amount)}
                      </td>

                      <td className="px-4 py-3">
                        {confPct !== null ? (
                          <div className="flex items-center gap-2">
                            <div className="h-1.5 w-14 overflow-hidden rounded-full bg-neutral-200">
                              <div
                                className={`h-full rounded-full ${
                                  confPct >= 85
                                    ? "bg-emerald-500"
                                    : confPct >= 70
                                      ? "bg-amber-500"
                                      : "bg-red-500"
                                }`}
                                style={{ width: `${confPct}%` }}
                              />
                            </div>
                            <span className="tabular-nums font-mono text-xs text-neutral-600">
                              {confPct}%
                            </span>
                          </div>
                        ) : (
                          <span className="text-neutral-400">—</span>
                        )}
                      </td>

                      <td className="px-4 py-3">
                        {doc.issues_count > 0 ? (
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-700">
                            <AlertCircle className="h-3.5 w-3.5 text-amber-500" />
                            {doc.issues_count}{" "}
                            {doc.issues_count === 1 ? "alerta" : "alertas"}
                          </span>
                        ) : (
                          <span className="text-xs text-neutral-500">
                            Íntegro
                          </span>
                        )}
                      </td>

                      <td className="tabular-nums px-4 py-3 text-xs text-neutral-500">
                        {formatDateTime(doc.created_at)}
                      </td>

                      <td className="px-4 py-3 text-right">
                        <Link
                          href={`/documents/${doc.id}`}
                          className="inline-flex items-center gap-1 rounded-md border border-neutral-200 bg-white px-2.5 py-1 text-xs font-medium text-neutral-700 transition hover:border-neutral-300 hover:bg-neutral-50 hover:text-neutral-950"
                        >
                          {doc.status === "NEEDS_REVIEW" ? "Revisar" : "Abrir"}
                          <ArrowUpRight className="h-3.5 w-3.5 text-neutral-400" />
                        </Link>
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
