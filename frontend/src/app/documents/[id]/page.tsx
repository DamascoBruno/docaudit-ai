"use client";

import { use, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  History,
  Minus,
  Plus,
  RotateCcw,
  X,
} from "lucide-react";

import {
  fetchDocumentDetail,
  getDocumentFileUrl,
  submitHumanReview,
} from "@/lib/api";
import type { DocumentDetail, ValidationIssue } from "@/types/document";

function ConfidencePill({ score }: { score?: number }) {
  if (score === undefined) return null;
  const pct = Math.round(score * 100);
  const style =
    pct >= 85
      ? "text-emerald-700 bg-emerald-50"
      : pct >= 70
        ? "text-amber-700 bg-amber-50"
        : "text-red-700 bg-red-50";
  return (
    <span
      className={`tabular-nums rounded px-1.5 py-0.5 font-mono text-[11px] font-medium ${style}`}
    >
      {pct}%
    </span>
  );
}

function formatMoney(v: number) {
  return v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export default function DocumentReviewPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const [activeTab, setActiveTab] = useState<"fields" | "audit" | "telemetry">(
    "fields"
  );
  const [zoom, setZoom] = useState(100);

  // Editable form state
  const [supplierName, setSupplierName] = useState("");
  const [supplierCnpj, setSupplierCnpj] = useState("");
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [issueDate, setIssueDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [subtotal, setSubtotal] = useState("");
  const [taxAmount, setTaxAmount] = useState("");
  const [totalAmount, setTotalAmount] = useState("");
  const [notes, setNotes] = useState("");

  useEffect(() => {
    fetchDocumentDetail(id).then((data) => {
      setDoc(data);
      if (data.extraction) {
        setSupplierName(data.extraction.supplier_name ?? "");
        setSupplierCnpj(data.extraction.supplier_cnpj ?? "");
        setInvoiceNumber(data.extraction.invoice_number ?? "");
        setIssueDate(data.extraction.issue_date ?? "");
        setDueDate(data.extraction.due_date ?? "");
        setSubtotal(
          data.extraction.subtotal !== null
            ? String(data.extraction.subtotal)
            : ""
        );
        setTaxAmount(
          data.extraction.tax_amount !== null
            ? String(data.extraction.tax_amount)
            : ""
        );
        setTotalAmount(
          data.extraction.total_amount !== null
            ? String(data.extraction.total_amount)
            : ""
        );
      }
    });
  }, [id]);

  // Group validation issues by field for inline error display
  const issuesByField = useMemo(() => {
    const map: Record<string, ValidationIssue[]> = {};
    for (const issue of doc?.extraction?.validation_issues ?? []) {
      if (!map[issue.field]) map[issue.field] = [];
      map[issue.field].push(issue);
    }
    return map;
  }, [doc]);

  // Live mathematical reconciliation preview
  const liveMath = useMemo(() => {
    const itemsSum = (doc?.extraction?.line_items ?? []).reduce(
      (acc, item) => acc + (Number(item.total_price) || 0),
      0
    );
    const tax = Number(taxAmount) || 0;
    const expected = Math.round((itemsSum + tax) * 100) / 100;
    const declared = Number(totalAmount) || 0;
    const diff = Math.round((declared - expected) * 100) / 100;
    return { itemsSum, tax, expected, declared, diff };
  }, [doc, taxAmount, totalAmount]);

  async function handleDecision(decision: "APPROVED" | "REJECTED") {
    setSaving(true);
    setToast(null);
    try {
      const updated = await submitHumanReview(id, {
        decision,
        actor: "analista@docaudit.ai",
        notes: notes || undefined,
        supplier_name: supplierName || null,
        supplier_cnpj: supplierCnpj || null,
        invoice_number: invoiceNumber || null,
        issue_date: issueDate || null,
        due_date: dueDate || null,
        subtotal: subtotal ? Number(subtotal) : null,
        tax_amount: taxAmount ? Number(taxAmount) : null,
        total_amount: totalAmount ? Number(totalAmount) : null,
      });
      setDoc(updated);
      setNotes("");
      setToast({
        type: "success",
        text:
          decision === "APPROVED"
            ? "Alterações salvas e documento aprovado com registro de auditoria."
            : "Documento marcado como rejeitado no log de auditoria.",
      });
    } catch (err) {
      setToast({
        type: "error",
        text: err instanceof Error ? err.message : "Erro ao salvar revisão.",
      });
    } finally {
      setSaving(false);
    }
  }

  if (!doc) {
    return (
      <div className="flex h-[calc(100vh-56px)] items-center justify-center text-sm text-neutral-500">
        Carregando documento...
      </div>
    );
  }

  const ext = doc.extraction;
  const fileUrl = getDocumentFileUrl(doc.id);
  const isPdf = doc.content_type === "application/pdf";
  const issuesCount = ext?.validation_issues?.length ?? 0;

  function fieldInputClass(fieldName: string, extra = "") {
    const hasError = (issuesByField[fieldName] ?? []).some(
      (i) => i.severity === "error"
    );
    const hasWarning = (issuesByField[fieldName] ?? []).length > 0;
    const border = hasError
      ? "border-red-300 bg-red-50/40 focus:border-red-500 focus:ring-red-100"
      : hasWarning
        ? "border-amber-300 bg-amber-50/30 focus:border-amber-500 focus:ring-amber-100"
        : "border-neutral-200 bg-white focus:border-neutral-900 focus:ring-neutral-100";
    return `w-full rounded-md border px-3 py-2 text-[13px] text-neutral-900 transition focus:outline-none focus:ring-2 ${border} ${extra}`;
  }

  function renderFieldIssues(fieldName: string) {
    const fieldIssues = issuesByField[fieldName];
    if (!fieldIssues || fieldIssues.length === 0) return null;
    return (
      <div className="mt-1 space-y-0.5">
        {fieldIssues.map((iss, idx) => (
          <p
            key={idx}
            className={`text-[11px] leading-snug ${
              iss.severity === "error" ? "text-red-600" : "text-amber-700"
            }`}
          >
            {iss.message}
          </p>
        ))}
      </div>
    );
  }

  return (
    <div className="flex flex-col lg:h-[calc(100vh-56px)] lg:overflow-hidden">
      {/* Sticky Workbench Sub-Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 bg-white px-5 py-3">
        <div className="flex items-center gap-2 text-sm">
          <Link
            href="/"
            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-neutral-500 transition hover:bg-neutral-100 hover:text-neutral-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Documentos
          </Link>
          <ChevronRight className="h-3.5 w-3.5 text-neutral-300" />
          <span className="max-w-[260px] truncate font-medium text-neutral-900 sm:max-w-md">
            {ext?.invoice_number || doc.filename}
          </span>
          <span
            className={`ml-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
              doc.status === "APPROVED" || doc.status === "AUTO_APPROVED"
                ? "bg-emerald-50 text-emerald-700"
                : doc.status === "REJECTED" || doc.status === "FAILED"
                  ? "bg-red-50 text-red-700"
                  : "bg-amber-50 text-amber-800"
            }`}
          >
            {doc.status}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => handleDecision("REJECTED")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-md border border-neutral-200 bg-white px-3 py-1.5 text-xs font-medium text-neutral-700 transition hover:border-red-200 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
          >
            <X className="h-3.5 w-3.5" />
            Rejeitar
          </button>
          <button
            type="button"
            onClick={() => handleDecision("APPROVED")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-md bg-neutral-900 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-neutral-800 disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5" />
            {saving ? "Salvando..." : "Salvar e Aprovar"}
          </button>
        </div>
      </div>

      {/* Main Split-Screen Body */}
      <div className="grid flex-1 lg:grid-cols-12 lg:overflow-hidden">
        {/* LEFT PANE: Document Canvas with Zoom Controls */}
        <section className="flex flex-col border-b border-neutral-200 bg-[#f1f3f5] lg:col-span-6 lg:border-b-0 lg:border-r lg:overflow-hidden">
          <div className="flex items-center justify-between border-b border-neutral-200/80 bg-[#f8f9fb] px-4 py-2 text-xs text-neutral-600">
            <span className="truncate font-mono text-[11px] text-neutral-500">
              {doc.filename}
            </span>
            <div className="flex items-center gap-1">
              {!isPdf && (
                <>
                  <button
                    type="button"
                    onClick={() => setZoom((z) => Math.max(60, z - 15))}
                    className="rounded p-1 hover:bg-neutral-200"
                    title="Diminuir zoom"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="tabular-nums w-10 text-center font-mono text-[11px]">
                    {zoom}%
                  </span>
                  <button
                    type="button"
                    onClick={() => setZoom((z) => Math.min(180, z + 15))}
                    className="rounded p-1 hover:bg-neutral-200"
                    title="Aumentar zoom"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setZoom(100)}
                    className="rounded p-1 hover:bg-neutral-200"
                    title="Resetar zoom"
                  >
                    <RotateCcw className="h-3 w-3" />
                  </button>
                  <div className="mx-1 h-3.5 w-px bg-neutral-300" />
                </>
              )}
              <a
                href={fileUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded px-1.5 py-1 text-[11px] text-neutral-600 hover:bg-neutral-200 hover:text-neutral-900"
              >
                Abrir original
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>

          <div className="flex flex-1 items-start justify-center overflow-auto p-6">
            {isPdf ? (
              <iframe
                src={fileUrl}
                title={doc.filename}
                className="h-[680px] w-full rounded border border-neutral-300 bg-white shadow-sm lg:h-full"
              />
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={fileUrl}
                alt={doc.filename}
                style={{ width: `${zoom}%`, maxWidth: "none" }}
                className="rounded border border-neutral-200 bg-white shadow-sm transition-all duration-150"
              />
            )}
          </div>
        </section>

        {/* RIGHT PANE: Tabbed Structured Inspector */}
        <section className="flex flex-col bg-white lg:col-span-6 lg:overflow-hidden">
          {/* Tabs */}
          <div className="flex items-center justify-between border-b border-neutral-200 px-5">
            <div className="flex gap-5">
              {[
                { key: "fields", label: "Dados Extraídos" },
                {
                  key: "audit",
                  label: `Auditoria (${doc.audit_logs.length})`,
                },
                { key: "telemetry", label: "Telemetria IA" },
              ].map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() =>
                    setActiveTab(t.key as "fields" | "audit" | "telemetry")
                  }
                  className={`border-b-2 py-3 text-xs font-medium transition ${
                    activeTab === t.key
                      ? "border-neutral-900 text-neutral-950"
                      : "border-transparent text-neutral-500 hover:text-neutral-800"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {ext && (
              <span className="tabular-nums font-mono text-[11px] text-neutral-500">
                Confiança geral: {Math.round(ext.overall_confidence * 100)}%
              </span>
            )}
          </div>

          {/* Scrollable Inspector Content */}
          <div className="flex-1 overflow-y-auto px-5 py-5">
            {toast && (
              <div
                className={`mb-4 flex items-center gap-2 rounded-md border px-3.5 py-2.5 text-xs font-medium ${
                  toast.type === "success"
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-red-200 bg-red-50 text-red-800"
                }`}
              >
                {toast.type === "success" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <AlertCircle className="h-4 w-4 text-red-600" />
                )}
                {toast.text}
              </div>
            )}

            {activeTab === "fields" && (
              <div className="space-y-6">
                {/* Summary Status Banner */}
                {issuesCount > 0 ? (
                  <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-3">
                    <div className="flex items-center gap-2 text-xs font-semibold text-amber-900">
                      <AlertCircle className="h-4 w-4 text-amber-600" />
                      {issuesCount}{" "}
                      {issuesCount === 1
                        ? "divergência encontrada"
                        : "divergências encontradas"}{" "}
                      pelo motor de regras
                    </div>
                    <p className="mt-1 text-xs text-amber-800">
                      Os campos sinalizados abaixo precisam de conferência com o
                      documento à esquerda antes da aprovação.
                    </p>
                  </div>
                ) : (
                  <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs font-medium text-emerald-800">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    Todas as validações determinísticas (CNPJ, soma, datas e
                    confiança) passaram.
                  </div>
                )}

                {/* Form Fields */}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-neutral-700">
                        Fornecedor
                      </label>
                      <ConfidencePill
                        score={ext?.field_confidences?.supplier_name}
                      />
                    </div>
                    <input
                      value={supplierName}
                      onChange={(e) => setSupplierName(e.target.value)}
                      className={fieldInputClass("supplier_name")}
                    />
                    {renderFieldIssues("supplier_name")}
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-neutral-700">
                        CNPJ
                      </label>
                      <ConfidencePill
                        score={ext?.field_confidences?.supplier_cnpj}
                      />
                    </div>
                    <input
                      value={supplierCnpj}
                      onChange={(e) => setSupplierCnpj(e.target.value)}
                      className={fieldInputClass("supplier_cnpj", "font-mono")}
                    />
                    {renderFieldIssues("supplier_cnpj")}
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-neutral-700">
                        Número da NF
                      </label>
                      <ConfidencePill
                        score={ext?.field_confidences?.invoice_number}
                      />
                    </div>
                    <input
                      value={invoiceNumber}
                      onChange={(e) => setInvoiceNumber(e.target.value)}
                      className={fieldInputClass("invoice_number", "font-mono")}
                    />
                    {renderFieldIssues("invoice_number")}
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-neutral-700">
                        Data de emissão
                      </label>
                      <ConfidencePill
                        score={ext?.field_confidences?.issue_date}
                      />
                    </div>
                    <input
                      value={issueDate}
                      onChange={(e) => setIssueDate(e.target.value)}
                      className={fieldInputClass("issue_date", "font-mono")}
                    />
                    {renderFieldIssues("issue_date")}
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-neutral-700">
                        Data de vencimento
                      </label>
                      <ConfidencePill
                        score={ext?.field_confidences?.due_date}
                      />
                    </div>
                    <input
                      value={dueDate}
                      onChange={(e) => setDueDate(e.target.value)}
                      className={fieldInputClass("due_date", "font-mono")}
                    />
                    {renderFieldIssues("due_date")}
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-neutral-700">
                      Subtotal (R$)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={subtotal}
                      onChange={(e) => setSubtotal(e.target.value)}
                      className={fieldInputClass("subtotal", "font-mono tabular-nums")}
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-medium text-neutral-700">
                      Impostos (R$)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={taxAmount}
                      onChange={(e) => setTaxAmount(e.target.value)}
                      className={fieldInputClass("tax_amount", "font-mono tabular-nums")}
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-neutral-700">
                        Valor Total (R$)
                      </label>
                      <ConfidencePill
                        score={ext?.field_confidences?.total_amount}
                      />
                    </div>
                    <input
                      type="number"
                      step="0.01"
                      value={totalAmount}
                      onChange={(e) => setTotalAmount(e.target.value)}
                      className={fieldInputClass(
                        "total_amount",
                        "font-mono tabular-nums text-sm font-semibold"
                      )}
                    />
                    {renderFieldIssues("total_amount")}
                  </div>
                </div>

                {/* Line Items + Live Reconciliation Box */}
                {ext && ext.line_items.length > 0 && (
                  <div className="overflow-hidden rounded-lg border border-neutral-200">
                    <div className="border-b border-neutral-200 bg-neutral-50 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-neutral-500">
                      Itens Extraídos &amp; Reconciliação
                    </div>
                    <table className="w-full text-left text-xs">
                      <tbody className="divide-y divide-neutral-100">
                        {ext.line_items.map((item, i) => (
                          <tr key={i}>
                            <td className="px-3.5 py-2 text-neutral-800">
                              {item.description}
                            </td>
                            <td className="tabular-nums px-3.5 py-2 text-right font-mono text-neutral-500">
                              {item.quantity}x
                            </td>
                            <td className="tabular-nums px-3.5 py-2 text-right font-mono font-medium text-neutral-900">
                              {formatMoney(item.total_price)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-neutral-200 bg-neutral-50/70 px-3.5 py-2.5 text-xs">
                      <span className="text-neutral-600">
                        Itens ({formatMoney(liveMath.itemsSum)}) + Impostos (
                        {formatMoney(liveMath.tax)}) ={" "}
                        <strong className="tabular-nums font-mono text-neutral-900">
                          {formatMoney(liveMath.expected)}
                        </strong>
                      </span>
                      {Math.abs(liveMath.diff) <= 0.05 ? (
                        <span className="font-medium text-emerald-700">
                          Reconciliado
                        </span>
                      ) : (
                        <span className="tabular-nums font-mono font-medium text-red-600">
                          Diferença: {liveMath.diff > 0 ? "+" : ""}
                          {formatMoney(liveMath.diff)}
                        </span>
                      )}
                    </div>
                  </div>
                )}

                {/* Auditor Note */}
                <div>
                  <label className="mb-1 block text-xs font-medium text-neutral-700">
                    Nota da revisão (opcional — registrada no Audit Log)
                  </label>
                  <input
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Ex: CNPJ e total ajustados conforme consulta na SEFAZ"
                    className="w-full rounded-md border border-neutral-200 bg-white px-3 py-2 text-[13px] text-neutral-900 placeholder:text-neutral-400 focus:border-neutral-900 focus:outline-none focus:ring-2 focus:ring-neutral-100"
                  />
                </div>
              </div>
            )}

            {activeTab === "audit" && (
              <div className="space-y-4">
                {doc.audit_logs.map((log) => {
                  const entries = Object.entries(log.changes || {});
                  return (
                    <div
                      key={log.id}
                      className="relative border-l-2 border-neutral-200 pl-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-900">
                          <History className="h-3.5 w-3.5 text-neutral-400" />
                          {log.action}
                        </span>
                        <span className="tabular-nums text-[11px] text-neutral-400">
                          {new Date(log.created_at).toLocaleString("pt-BR")}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-neutral-500">
                        por <span className="font-mono">{log.actor}</span>
                      </p>
                      {log.notes && (
                        <p className="mt-1.5 text-xs text-neutral-700">
                          {log.notes}
                        </p>
                      )}
                      {entries.length > 0 && (
                        <div className="mt-2 space-y-1 rounded-md border border-neutral-200 bg-neutral-50 p-2.5 text-xs">
                          {entries.map(([key, val]) => {
                            const isDiff =
                              val &&
                              typeof val === "object" &&
                              "old" in val &&
                              "new" in val;
                            return (
                              <div
                                key={key}
                                className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]"
                              >
                                <span className="font-semibold text-neutral-700">
                                  {key}:
                                </span>
                                {isDiff ? (
                                  <>
                                    <span className="rounded bg-red-50 px-1.5 py-0.5 text-red-700 line-through">
                                      {String((val as { old: unknown }).old)}
                                    </span>
                                    <span className="text-neutral-400">→</span>
                                    <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-emerald-700">
                                      {String((val as { new: unknown }).new)}
                                    </span>
                                  </>
                                ) : (
                                  <span className="text-neutral-600">
                                    {String(val)}
                                  </span>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {activeTab === "telemetry" && (
              <div className="space-y-3">
                {doc.usage_metrics.length === 0 ? (
                  <p className="text-xs text-neutral-500">
                    Nenhuma métrica registrada ainda.
                  </p>
                ) : (
                  doc.usage_metrics.map((m, i) => (
                    <div
                      key={i}
                      className="grid grid-cols-2 gap-3 rounded-lg border border-neutral-200 bg-neutral-50/70 p-4 text-xs sm:grid-cols-3"
                    >
                      <div>
                        <p className="text-neutral-500">Provedor / Modelo</p>
                        <p className="mt-1 font-mono font-medium text-neutral-900">
                          {m.provider} / {m.model_name}
                        </p>
                      </div>
                      <div>
                        <p className="text-neutral-500">Latência</p>
                        <p className="tabular-nums mt-1 font-mono font-medium text-neutral-900">
                          {m.latency_ms} ms
                        </p>
                      </div>
                      <div>
                        <p className="text-neutral-500">Tokens (in / out)</p>
                        <p className="tabular-nums mt-1 font-mono font-medium text-neutral-900">
                          {m.prompt_tokens} / {m.completion_tokens}
                        </p>
                      </div>
                      <div>
                        <p className="text-neutral-500">Custo estimado</p>
                        <p className="tabular-nums mt-1 font-mono font-medium text-neutral-900">
                          ${m.estimated_cost_usd.toFixed(6)}
                        </p>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
