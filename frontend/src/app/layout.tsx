import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import { FileCheck2, ExternalLink } from "lucide-react";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "DocAudit — Auditoria Fiscal & Extração de Documentos",
  description:
    "Plataforma de extração estruturada de documentos fiscais com validação determinística e revisão humana.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="pt-BR" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-[#f8f9fb] font-sans text-neutral-900">
        <header className="sticky top-0 z-40 h-14 border-b border-neutral-200 bg-white">
          <div className="mx-auto flex h-full max-w-[1440px] items-center justify-between px-5">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-2.5">
                <div className="flex h-7 w-7 items-center justify-center rounded-md bg-neutral-900 text-white">
                  <FileCheck2 className="h-4 w-4" />
                </div>
                <span className="text-sm font-semibold tracking-tight text-neutral-900">
                  DocAudit
                </span>
              </Link>

              <div className="hidden h-4 w-px bg-neutral-200 sm:block" />

              <nav className="hidden items-center gap-1 text-sm sm:flex">
                <Link
                  href="/"
                  className="rounded-md px-2.5 py-1.5 text-[13px] font-medium text-neutral-700 transition hover:bg-neutral-100 hover:text-neutral-950"
                >
                  Documentos
                </Link>
              </nav>
            </div>

            <div className="flex items-center gap-3">
              <a
                href="http://localhost:8000/docs"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-md border border-neutral-200 bg-white px-2.5 py-1.5 text-xs font-medium text-neutral-600 transition hover:border-neutral-300 hover:bg-neutral-50 hover:text-neutral-900"
              >
                API Docs
                <ExternalLink className="h-3 w-3 text-neutral-400" />
              </a>
            </div>
          </div>
        </header>

        {children}
      </body>
    </html>
  );
}
