"use client";

import { use, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowLeft,
  Check,
  ChevronRight,
  ExternalLink,
  Minus,
  Plus,
  RotateCcw,
  X,
} from "lucide-react";

import {
  AUTH_CHANGE_EVENT,
  fetchAuthMe,
  fetchDocumentDetail,
  getDocumentFileUrl,
  submitHumanReview,
} from "@/lib/api";
import type { DocumentDetail, ValidationIssue } from "@/types/document";

function ConfidenceTag({ score }: { score?: number }) {
  if (score === undefined) return null;
  const pct = Math.round(score * 100);
  const color =
    pct >= 85
      ? "text-[#52524e]"
      : pct >= 70
        ? "text-[#92400e] font-semibold"
        : "text-[#b91c1c] font-semibold";
  return (
    <span className={`tabular-nums font-mono text-[10px] ${color}`}>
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
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actorEmail, setActorEmail] = useState<string>("analista@docaudit.ai");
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
    let active = true;

    async function loadDocument() {
      setLoadError(null);
      try {
        const [data, me] = await Promise.all([
          fetchDocumentDetail(id),
          fetchAuthMe().catch(() => null),
        ]);
        if (!active) return;
        if (me?.user?.email) {
          setActorEmail(me.user.email);
        }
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
      } catch (err) {
        if (!active) return;
        setDoc(null);
        setLoadError(
          err instanceof Error
            ? err.message
            : "Não foi possível carregar o documento. Verifique seu login ou permissões."
        );
      }
    }

    loadDocument();
    window.addEventListener(AUTH_CHANGE_EVENT, loadDocument);
    return () => {
      active = false;
      window.removeEventListener(AUTH_CHANGE_EVENT, loadDocument);
    };
  }, [id]);

  const issuesByField = useMemo(() => {
    const map: Record<string, ValidationIssue[]> = {};
    for (const issue of doc?.extraction?.validation_issues ?? []) {
      if (!map[issue.field]) map[issue.field] = [];
      map[issue.field].push(issue);
    }
    return map;
  }, [doc]);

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
        actor: actorEmail,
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
            ? "Alterações salvas e documento aprovado no log de auditoria."
            : "Documento rejeitado e registrado no log de auditoria.",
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

  if (loadError) {
    return (
      <div className="flex h-[calc(100vh-52px)] flex-col items-center justify-center gap-4 px-6 text-center">
        <AlertCircle className="h-6 w-6 text-[#b91c1c]" />
        <p className="max-w-md text-sm font-medium text-[#111111]">
          {loadError}
        </p>
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 border border-[#111111] bg-[#111111] px-4 py-2 font-mono text-xs uppercase tracking-wider text-white transition hover:bg-[#2a2a28]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Voltar ao painel
        </Link>
      </div>
    );
  }

  if (!doc) {
    return (
      <div className="flex h-[calc(100vh-52px)] items-center justify-center font-mono text-xs text-[#6b6b66]">
        CARREGANDO DOCUMENTO...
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
      ? "border-[#b91c1c] bg-[#fef2f2]/50 focus:border-[#b91c1c]"
      : hasWarning
        ? "border-[#b45309] bg-[#fffbeb]/50 focus:border-[#92400e]"
        : "border-[#d4d4d0] bg-white focus:border-[#111111]";
    return `w-full border px-3 py-2 text-[13px] text-[#111111] transition focus:outline-none ${border} ${extra}`;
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
              iss.severity === "error" ? "text-[#b91c1c]" : "text-[#92400e]"
            }`}
          >
            {iss.message}
          </p>
        ))}
      </div>
    );
  }

  return (
    <div className="flex flex-col lg:h-[calc(100vh-52px)] lg:overflow-hidden">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#d4d4d0] bg-white px-6 py-2.5">
        <div className="flex items-center gap-2 text-xs">
          <Link
            href="/"
            className="inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-wider text-[#6b6b66] transition hover:text-[#111111]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Voltar
          </Link>
          <ChevronRight className="h-3.5 w-3.5 text-[#c8c8c4]" />
          <span className="max-w-[260px] truncate font-mono text-xs font-semibold text-[#111111] sm:max-w-md">
            {ext?.invoice_number || doc.filename}
          </span>
          <span
            className={`ml-2 border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider ${
              doc.status === "APPROVED" || doc.status === "AUTO_APPROVED"
                ? "border-[#166534] text-[#166534]"
                : doc.status === "REJECTED" || doc.status === "FAILED"
                  ? "border-[#b91c1c] text-[#b91c1c]"
                  : "border-[#92400e] text-[#92400e]"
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
            className="inline-flex items-center gap-1.5 border border-[#c8c8c4] bg-white px-3 py-1.5 text-xs font-medium text-[#111111] transition hover:border-[#b91c1c] hover:text-[#b91c1c] disabled:opacity-50"
          >
            <X className="h-3.5 w-3.5" />
            Rejeitar
          </button>
          <button
            type="button"
            onClick={() => handleDecision("APPROVED")}
            disabled={saving}
            className="inline-flex items-center gap-1.5 border border-[#111111] bg-[#111111] px-4 py-1.5 text-xs font-medium text-white transition hover:bg-[#2a2a28] disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5" />
            {saving ? "Salvando..." : "Salvar e Aprovar"}
          </button>
        </div>
      </div>

      {/* Main Split-Screen Workbench */}
      <div className="grid flex-1 lg:grid-cols-12 lg:overflow-hidden">
        {/* LEFT PANE: Drafting-Board Document Canvas */}
        <section className="flex flex-col border-b border-[#d4d4d0] bg-[#e8e8e4] lg:col-span-6 lg:border-b-0 lg:border-r lg:overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#d4d4d0] bg-[#f2f2f0] px-4 py-2 text-xs text-[#52524e]">
            <span className="truncate font-mono text-[11px]">
              {doc.filename}
            </span>
            <div className="flex items-center gap-1">
              {!isPdf && (
                <>
                  <button
                    type="button"
                    onClick={() => setZoom((z) => Math.max(60, z - 15))}
                    className="p-1 transition hover:bg-[#d4d4d0]"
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
                    className="p-1 transition hover:bg-[#d4d4d0]"
                    title="Aumentar zoom"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setZoom(100)}
                    className="p-1 transition hover:bg-[#d4d4d0]"
                    title="Resetar zoom"
                  >
                    <RotateCcw className="h-3 w-3" />
                  </button>
                  <div className="mx-1 h-3.5 w-px bg-[#c8c8c4]" />
                </>
              )}
              <a
                href={fileUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 px-1.5 py-1 font-mono text-[11px] text-[#444440] transition hover:text-[#111111]"
              >
                ORIGINAL
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>

          <div className="flex flex-1 items-start justify-center overflow-auto p-6">
            {isPdf ? (
              <iframe
                src={fileUrl}
                title={doc.filename}
                className="h-[680px] w-full border border-[#c8c8c4] bg-white lg:h-full"
              />
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={fileUrl}
                alt={doc.filename}
                style={{ width: `${zoom}%`, maxWidth: "none" }}
                className="border border-[#c8c8c4] bg-white shadow-sm transition-all duration-150"
              />
            )}
          </div>
        </section>

        {/* RIGHT PANE: Tabbed Inspector */}
        <section className="flex flex-col bg-white lg:col-span-6 lg:overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#d4d4d0] px-6">
            <div className="flex gap-6">
              {[
                { key: "fields", label: "DADOS EXTRAÍDOS" },
                {
                  key: "audit",
                  label: `AUDITORIA (${doc.audit_logs.length})`,
                },
                { key: "telemetry", label: "TELEMETRIA" },
              ].map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() =>
                    setActiveTab(t.key as "fields" | "audit" | "telemetry")
                  }
                  className={`border-b-2 py-3 font-mono text-[11px] font-medium tracking-wider transition ${
                    activeTab === t.key
                      ? "border-[#111111] text-[#111111]"
                      : "border-transparent text-[#6b6b66] hover:text-[#111111]"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {ext && (
              <span className="tabular-nums font-mono text-[11px] text-[#6b6b66]">
                CONF. {Math.round(ext.overall_confidence * 100)}%
              </span>
            )}
          </div>

          <div className="flex-1 overflow-y-auto px-6 py-5">
            {toast && (
              <div
                className={`mb-5 flex items-center gap-2 border px-3.5 py-2.5 text-xs font-medium ${
                  toast.type === "success"
                    ? "border-[#166534] bg-[#f0fdf4] text-[#166534]"
                    : "border-[#b91c1c] bg-[#fef2f2] text-[#b91c1c]"
                }`}
              >
                {toast.type === "success" ? (
                  <Check className="h-3.5 w-3.5" />
                ) : (
                  <AlertCircle className="h-3.5 w-3.5" />
                )}
                {toast.text}
              </div>
            )}

            {activeTab === "fields" && (
              <div className="space-y-6">
                {issuesCount > 0 ? (
                  <div className="border-l-2 border-[#b91c1c] bg-[#fafaf8] px-4 py-3">
                    <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#b91c1c]">
                      {issuesCount}{" "}
                      {issuesCount === 1
                        ? "DIVERGÊNCIA DETECTADA"
                        : "DIVERGÊNCIAS DETECTADAS"}
                    </p>
                    <p className="mt-1 text-xs text-[#52524e]">
                      Revise os campos destacados em vermelho/âmbar abaixo
                      comparando com o documento original à esquerda.
                    </p>
                  </div>
                ) : (
                  <div className="border-l-2 border-[#166534] bg-[#fafaf8] px-4 py-3">
                    <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#166534]">
                      AUDITORIA DETERMINÍSTICA APROVADA
                    </p>
                    <p className="mt-1 text-xs text-[#52524e]">
                      CNPJ, reconciliação matemática, datas e nível de confiança
                      estão conformes.
                    </p>
                  </div>
                )}

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <div className="mb-1 flex items-center justify-between">
                      <label className="font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                        Fornecedor
                      </label>
                      <ConfidenceTag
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
                      <label className="font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                        CNPJ
                      </label>
                      <ConfidenceTag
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
                      <label className="font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                        Número da NF
                      </label>
                      <ConfidenceTag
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
                      <label className="font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                        Emissão
                      </label>
                      <ConfidenceTag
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
                      <label className="font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                        Vencimento
                      </label>
                      <ConfidenceTag score={ext?.field_confidences?.due_date} />
                    </div>
                    <input
                      value={dueDate}
                      onChange={(e) => setDueDate(e.target.value)}
                      className={fieldInputClass("due_date", "font-mono")}
                    />
                    {renderFieldIssues("due_date")}
                  </div>

                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                      Subtotal (R$)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={subtotal}
                      onChange={(e) => setSubtotal(e.target.value)}
                      className={fieldInputClass(
                        "subtotal",
                        "font-mono tabular-nums"
                      )}
                    />
                  </div>

                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                      Impostos (R$)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={taxAmount}
                      onChange={(e) => setTaxAmount(e.target.value)}
                      className={fieldInputClass(
                        "tax_amount",
                        "font-mono tabular-nums"
                      )}
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <div className="mb-1 flex items-center justify-between">
                      <label className="font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                        Valor Total (R$)
                      </label>
                      <ConfidenceTag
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

                {/* Line Items & Live Reconciliation */}
                {ext && ext.line_items.length > 0 && (
                  <div className="border border-[#d4d4d0]">
                    <div className="border-b border-[#d4d4d0] bg-[#fafaf8] px-3.5 py-2 font-mono text-[10px] uppercase tracking-[0.12em] text-[#6b6b66]">
                      ITENS EXTRAÍDOS &amp; RECONCILIAÇÃO
                    </div>
                    <table className="w-full text-left text-xs">
                      <tbody className="divide-y divide-[#e6e6e2]">
                        {ext.line_items.map((item, i) => (
                          <tr key={i}>
                            <td className="px-3.5 py-2 text-[#111111]">
                              {item.description}
                            </td>
                            <td className="tabular-nums px-3.5 py-2 text-right font-mono text-[#6b6b66]">
                              {item.quantity}x
                            </td>
                            <td className="tabular-nums px-3.5 py-2 text-right font-mono font-medium text-[#111111]">
                              {formatMoney(item.total_price)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#d4d4d0] bg-[#fafaf8] px-3.5 py-2.5 text-xs">
                      <span className="text-[#52524e]">
                        Itens ({formatMoney(liveMath.itemsSum)}) + Impostos (
                        {formatMoney(liveMath.tax)}) ={" "}
                        <strong className="tabular-nums font-mono text-[#111111]">
                          {formatMoney(liveMath.expected)}
                        </strong>
                      </span>
                      {Math.abs(liveMath.diff) <= 0.05 ? (
                        <span className="font-mono text-[11px] font-medium text-[#166534]">
                          RECONCILIADO
                        </span>
                      ) : (
                        <span className="tabular-nums font-mono text-[11px] font-semibold text-[#b91c1c]">
                          DIFERENÇA: {liveMath.diff > 0 ? "+" : ""}
                          {formatMoney(liveMath.diff)}
                        </span>
                      )}
                    </div>
                  </div>
                )}

                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[#52524e]">
                    Observação da auditoria (opcional)
                  </label>
                  <input
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Ex: CNPJ e valor total conferidos na SEFAZ"
                    className="w-full border border-[#d4d4d0] bg-white px-3 py-2 text-[13px] text-[#111111] placeholder:text-[#a3a39e] focus:border-[#111111] focus:outline-none"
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
                      className="border-l-2 border-[#111111] pl-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-[#111111]">
                          {log.action}
                        </span>
                        <span className="tabular-nums font-mono text-[11px] text-[#6b6b66]">
                          {new Date(log.created_at).toLocaleString("pt-BR")}
                        </span>
                      </div>
                      <p className="mt-0.5 font-mono text-[11px] text-[#6b6b66]">
                        {log.actor}
                      </p>
                      {log.notes && (
                        <p className="mt-1.5 text-xs text-[#444440]">
                          {log.notes}
                        </p>
                      )}
                      {entries.length > 0 && (
                        <div className="mt-2 space-y-1 border border-[#e6e6e2] bg-[#fafaf8] p-2.5 text-xs">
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
                                <span className="font-semibold text-[#111111]">
                                  {key}:
                                </span>
                                {isDiff ? (
                                  <>
                                    <span className="text-[#b91c1c] line-through">
                                      {String((val as { old: unknown }).old)}
                                    </span>
                                    <span className="text-[#a3a39e]">→</span>
                                    <span className="font-semibold text-[#166534]">
                                      {String((val as { new: unknown }).new)}
                                    </span>
                                  </>
                                ) : (
                                  <span className="text-[#52524e]">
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
                  <p className="text-xs text-[#6b6b66]">
                    Nenhuma métrica registrada.
                  </p>
                ) : (
                  doc.usage_metrics.map((m, i) => (
                    <div
                      key={i}
                      className="grid grid-cols-2 gap-4 border border-[#d4d4d0] bg-[#fafaf8] p-4 text-xs sm:grid-cols-4"
                    >
                      <div>
                        <p className="font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                          Provedor
                        </p>
                        <p className="mt-1 font-mono font-medium text-[#111111]">
                          {m.provider}
                        </p>
                      </div>
                      <div>
                        <p className="font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                          Modelo
                        </p>
                        <p className="mt-1 truncate font-mono font-medium text-[#111111]">
                          {m.model_name}
                        </p>
                      </div>
                      <div>
                        <p className="font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                          Latência
                        </p>
                        <p className="tabular-nums mt-1 font-mono font-medium text-[#111111]">
                          {m.latency_ms} ms
                        </p>
                      </div>
                      <div>
                        <p className="font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                          Tokens / Custo
                        </p>
                        <p className="tabular-nums mt-1 font-mono font-medium text-[#111111]">
                          {m.prompt_tokens + m.completion_tokens} / $
                          {m.estimated_cost_usd.toFixed(6)}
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
