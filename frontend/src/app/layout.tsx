import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import { AuthControl } from "@/components/AuthControl";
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
  title: "DOCAUDIT — Auditoria Fiscal & Extração Estruturada",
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
      <body className="min-h-screen bg-[#f2f2f0] font-sans text-[#111111]">
        <header className="sticky top-0 z-40 h-13 border-b border-[#d4d4d0] bg-white">
          <div className="mx-auto flex h-13 max-w-[1440px] items-center justify-between px-6 py-3">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-2.5">
                <span className="inline-block h-3.5 w-3.5 bg-[#111111]" />
                <span className="font-mono text-xs font-semibold uppercase tracking-[0.16em] text-[#111111]">
                  DOCAUDIT
                </span>
              </Link>

              <div className="hidden h-4 w-px bg-[#d4d4d0] sm:block" />

              <nav className="hidden items-center gap-4 sm:flex">
                <Link
                  href="/"
                  className="text-xs font-medium text-[#52524e] transition hover:text-[#111111]"
                >
                  Documentos
                </Link>
              </nav>
            </div>

            <div className="flex items-center gap-3">
              <AuthControl />
            </div>
          </div>
        </header>

        {children}
      </body>
    </html>
  );
}
