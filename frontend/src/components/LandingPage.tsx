"use client";

import { useState } from "react";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  FileSpreadsheet,
  Lock,
  Play,
  ShieldAlert,
  SplitSquareHorizontal,
} from "lucide-react";

import { BrandLogo } from "@/components/BrandLogo";
import { loginDemoAccount, openAuthModal, setAuthToken } from "@/lib/api";

export function LandingPage() {
  const [startingDemo, setStartingDemo] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  async function handleStartDemo() {
    setStartingDemo(true);
    setDemoError(null);
    try {
      const res = await loginDemoAccount();
      setAuthToken(res.access_token);
    } catch (err) {
      setDemoError(
        err instanceof Error
          ? err.message
          : "Não foi possível abrir o ambiente de demonstração."
      );
    } finally {
      setStartingDemo(false);
    }
  }

  return (
    <main className="mx-auto max-w-[1200px] px-6 py-12 sm:py-16">
      {/* Hero */}
      <section className="border border-[#d4d4d0] bg-white p-8 sm:p-12">
        <div className="mb-5">
          <BrandLogo size="md" />
        </div>
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#6b6b66]">
          AUDITORIA FISCAL AUTOMATIZADA · BPO FINANCEIRO &amp; CONTABILIDADE
        </p>

        <h1 className="mt-4 max-w-3xl text-3xl font-semibold tracking-tight text-[#111111] sm:text-4xl sm:leading-[1.15]">
          Audite 50 notas fiscais em 60 segundos — sem pagar nota duplicada nem
          conferir soma na mão.
        </h1>

        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[#52524e] sm:text-base">
          Suba lotes de NFS-e, faturas e recibos em PDF por cliente. O{" "}
          <strong className="font-medium text-[#111111]">DocAudit AI</strong>{" "}
          extrai os dados, consulta o CNPJ ativo na Receita Federal, valida a
          matemática e duplicidades, separa apenas as exceções para conferência
          lado a lado e exporta tudo pronto para Excel.
        </p>

        <div className="mt-8 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleStartDemo}
            disabled={startingDemo}
            className="inline-flex items-center gap-2 border border-[#166534] bg-[#166534] px-5 py-3 text-xs font-medium uppercase tracking-wider text-white transition hover:bg-[#14532d] disabled:opacity-60"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {startingDemo ? "Abrindo demo..." : "Testar Demo ao Vivo (sem cadastro)"}
          </button>

          <button
            type="button"
            onClick={() => openAuthModal("register")}
            className="inline-flex items-center gap-2 border border-[#111111] bg-[#111111] px-5 py-3 text-xs font-medium uppercase tracking-wider text-white transition hover:bg-[#2a2a28]"
          >
            Criar conta da empresa
            <ArrowRight className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={() => openAuthModal("login")}
            className="inline-flex items-center gap-2 border border-[#c8c8c4] bg-white px-5 py-3 text-xs font-medium uppercase tracking-wider text-[#111111] transition hover:border-[#111111]"
          >
            Já tenho conta · Entrar
          </button>
        </div>

        {demoError && (
          <p className="mt-3 text-xs text-[#b91c1c]">{demoError}</p>
        )}

        <div className="mt-8 grid grid-cols-1 gap-3 border-t border-[#e6e6e2] pt-6 text-xs text-[#52524e] sm:grid-cols-3">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#166534]" />
            <span>Upload em lote de até 50 PDFs por cliente</span>
          </div>
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#166534]" />
            <span>Consulta automática de CNPJ ativo na Receita</span>
          </div>
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#166534]" />
            <span>Exportação CSV formatada para Excel PT-BR</span>
          </div>
        </div>
      </section>

      {/* Feature Grid */}
      <section className="mt-6 grid grid-cols-1 divide-y divide-[#d4d4d0] border border-[#d4d4d0] bg-white md:grid-cols-2 md:divide-x md:divide-y-0">
        <div className="grid divide-y divide-[#d4d4d0]">
          <div className="p-6">
            <ShieldAlert className="h-4 w-4 text-[#92400e]" />
            <h2 className="mt-3 text-sm font-semibold text-[#111111]">
              Bloqueio automático de duplicidade e divergências
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[#52524e]">
              Detecta notas repetidas (mesmo CNPJ + número/valor), erros de soma
              entre itens e impostos, vencimentos anteriores à emissão e CNPJs
              baixados ou inaptos na Receita Federal.
            </p>
          </div>
          <div className="p-6">
            <Building2 className="h-4 w-4 text-[#111111]" />
            <h2 className="mt-3 text-sm font-semibold text-[#111111]">
              Organização por cliente para BPOs financeiros
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[#52524e]">
              Etiquete cada lote pelo cliente atendido, filtre o painel por
              carteira e acompanhe em tempo real o valor total auditado e o
              valor em risco bloqueado antes do pagamento.
            </p>
          </div>
        </div>

        <div className="grid divide-y divide-[#d4d4d0]">
          <div className="p-6">
            <SplitSquareHorizontal className="h-4 w-4 text-[#111111]" />
            <h2 className="mt-3 text-sm font-semibold text-[#111111]">
              Revisão humana Split-Screen com trilha de auditoria
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[#52524e]">
              Notas íntegras são auto-aprovadas. Somente as exceções vão para a
              fila de revisão com o PDF lado a lado, alerta direto no campo e
              registro de quem alterou cada valor.
            </p>
          </div>
          <div className="p-6">
            <FileSpreadsheet className="h-4 w-4 text-[#166534]" />
            <h2 className="mt-3 text-sm font-semibold text-[#111111]">
              Planilha pronta para financeiro e ERP
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[#52524e]">
              Exporte todas as notas aprovadas ou pendentes em CSV padrão
              brasileiro (UTF-8 com separador ponto-e-vírgula e decimais com
              vírgula) pronto para abrir no Excel ou importar no ERP.
            </p>
          </div>
        </div>
      </section>

      {/* LGPD / Security Strip */}
      <section className="mt-6 flex flex-col justify-between gap-3 border border-[#d4d4d0] bg-[#fafaf8] px-6 py-4 text-xs text-[#52524e] sm:flex-row sm:items-center">
        <div className="flex items-center gap-2.5">
          <Lock className="h-4 w-4 shrink-0 text-[#111111]" />
          <span>
            <strong className="font-medium text-[#111111]">
              Privacidade &amp; LGPD:
            </strong>{" "}
            cada empresa opera em ambiente isolado (multi-tenant) com acesso
            autenticado e trilha de auditoria por usuário.
          </span>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
          DOCAUDIT AI · BRASIL
        </span>
      </section>
    </main>
  );
}
