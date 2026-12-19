"use client";

import { useCallback, useEffect, useState } from "react";
import { Building2, LogIn, LogOut, X } from "lucide-react";

import {
  AUTH_CHANGE_EVENT,
  OPEN_AUTH_MODAL_EVENT,
  clearAuthToken,
  fetchAuthMe,
  loginAccount,
  registerAccount,
  setAuthToken,
} from "@/lib/api";
import type { AuthUser } from "@/types/document";

export function AuthControl() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authRequired, setAuthRequired] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [mode, setMode] = useState<"login" | "register">("login");

  const [orgName, setOrgName] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const syncAuth = useCallback(async () => {
    try {
      const me = await fetchAuthMe();
      setUser(me.user);
      setAuthRequired(me.auth_required);
    } catch {
      // Ignore transient API errors in header
    }
  }, []);

  useEffect(() => {
    syncAuth();
    function handleOpenModal(ev: Event) {
      const detail = (ev as CustomEvent<{ mode?: "login" | "register" }>).detail;
      setMode(detail?.mode ?? "register");
      setError(null);
      setModalOpen(true);
    }
    window.addEventListener(AUTH_CHANGE_EVENT, syncAuth);
    window.addEventListener(OPEN_AUTH_MODAL_EVENT, handleOpenModal);
    return () => {
      window.removeEventListener(AUTH_CHANGE_EVENT, syncAuth);
      window.removeEventListener(OPEN_AUTH_MODAL_EVENT, handleOpenModal);
    };
  }, [syncAuth]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res =
        mode === "register"
          ? await registerAccount({
              organization_name: orgName,
              name,
              email,
              password,
            })
          : await loginAccount({ email, password });
      setAuthToken(res.access_token);
      setUser(res.user);
      setModalOpen(false);
      setPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro de autenticação");
    } finally {
      setSubmitting(false);
    }
  }

  function handleLogout() {
    clearAuthToken();
    setUser(null);
    if (authRequired) setModalOpen(true);
  }

  return (
    <>
      {user ? (
        <div className="flex items-center gap-2">
          <span
            className="hidden items-center gap-1.5 border border-[#d4d4d0] bg-[#fafaf8] px-2.5 py-1 font-mono text-[11px] text-[#111111] sm:inline-flex"
            title={`${user.name} (${user.email})`}
          >
            <Building2 className="h-3 w-3 text-[#6b6b66]" />
            {user.organization_name}
          </span>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1 border border-[#d4d4d0] bg-white px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider text-[#444440] transition hover:border-[#111111] hover:text-[#111111]"
          >
            <LogOut className="h-3 w-3" />
            Sair
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => {
            setError(null);
            setModalOpen(true);
          }}
          className="inline-flex items-center gap-1.5 border border-[#111111] bg-[#111111] px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider text-white transition hover:bg-[#2a2a28]"
        >
          <LogIn className="h-3 w-3" />
          Entrar
        </button>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md border border-[#111111] bg-white p-6 shadow-lg">
            <div className="flex items-center justify-between border-b border-[#d4d4d0] pb-3">
              <div>
                <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6b6b66]">
                  AMBIENTE MULTI-EMPRESA
                </p>
                <h2 className="mt-0.5 text-base font-semibold text-[#111111]">
                  {mode === "login"
                    ? "Entrar na sua empresa"
                    : "Criar conta da empresa"}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="p-1 text-[#6b6b66] hover:text-[#111111]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 grid grid-cols-2 border border-[#d4d4d0]">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
                className={`py-2 text-xs font-medium transition ${
                  mode === "login"
                    ? "bg-[#111111] text-white"
                    : "bg-white text-[#52524e] hover:bg-[#f2f2f0]"
                }`}
              >
                Entrar
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError(null);
                }}
                className={`py-2 text-xs font-medium transition ${
                  mode === "register"
                    ? "bg-[#111111] text-white"
                    : "bg-white text-[#52524e] hover:bg-[#f2f2f0]"
                }`}
              >
                Criar conta
              </button>
            </div>

            <form onSubmit={handleSubmit} className="mt-4 space-y-3">
              {mode === "register" && (
                <>
                  <div>
                    <label className="block font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                      Nome da empresa / BPO
                    </label>
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                      placeholder="Ex: Silva BPO Financeiro"
                      className="mt-1 w-full border border-[#c8c8c4] px-3 py-2 text-xs text-[#111111] focus:border-[#111111] focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                      Seu nome
                    </label>
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Ex: Bruno Damasco"
                      className="mt-1 w-full border border-[#c8c8c4] px-3 py-2 text-xs text-[#111111] focus:border-[#111111] focus:outline-none"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="block font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                  E-mail
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="voce@empresa.com.br"
                  className="mt-1 w-full border border-[#c8c8c4] px-3 py-2 text-xs text-[#111111] focus:border-[#111111] focus:outline-none"
                />
              </div>

              <div>
                <label className="block font-mono text-[10px] uppercase tracking-wider text-[#6b6b66]">
                  Senha
                </label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Mínimo 6 caracteres"
                  className="mt-1 w-full border border-[#c8c8c4] px-3 py-2 text-xs text-[#111111] focus:border-[#111111] focus:outline-none"
                />
              </div>

              {error && (
                <p className="border border-[#b91c1c] bg-white px-3 py-2 text-xs text-[#b91c1c]">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full border border-[#111111] bg-[#111111] py-2.5 text-xs font-medium text-white transition hover:bg-[#2a2a28] disabled:opacity-50"
              >
                {submitting
                  ? "Aguarde..."
                  : mode === "login"
                    ? "Entrar"
                    : "Criar ambiente isolado"}
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
