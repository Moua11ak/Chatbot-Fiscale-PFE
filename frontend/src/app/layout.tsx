import type { Metadata } from "next";
import "./globals.css";
import { LogoDGI, LogoRepublique, LogoMinistere, LogoCIMF } from "@/components/Logos";

export const metadata: Metadata = {
  title: "Assistant Fiscal — Jibaya.tn",
  description: "Assistant juridique et fiscal IA Direction Générale des Impôts, Tunisie",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body className="min-h-screen flex flex-col bg-[#F4F6FA] text-[#1A2744]">
        <Header />
        <main className="flex-1 flex flex-col">{children}</main>
        <Footer />
      </body>
    </html>
  );
}

function Header() {
  return (
    <header>
      {/* ── Top utility bar (République strip) ── */}
      <div className="bg-[#1A3B6E] text-white">
        <div className="max-w-7xl mx-auto px-6 h-8 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <LogoRepublique size={18} />
            <span className="text-[11px] font-medium tracking-widest uppercase opacity-80 select-none">
              الجمهورية التونسية &nbsp;&nbsp; République Tunisienne
            </span>
          </div>
          <div className="flex items-center gap-3">
            <LogoCIMF size={20} />
            <span className="text-[11px] opacity-60 select-none">Ministère des Finances</span>
            <LogoMinistere size={22} />
          </div>
        </div>
      </div>

      {/* ── Main Jibaya-style nav bar ── */}
      <div className="bg-[#1A66CC] shadow-lg">
        <div className="max-w-7xl mx-auto px-6 h-[62px] flex items-center justify-between">

          {/* Brand */}
          <a href="/" className="flex items-center gap-3 group">
            <div className="bg-white/10 rounded-lg p-1.5">
              <LogoDGI size={36} />
            </div>
            <div>
              <p className="text-white font-bold text-[15px] leading-none tracking-tight">
                Direction Générale des Impôts
              </p>
              <p className="text-white/60 text-[11px] mt-0.5 tracking-wide">
                Assistant Fiscal Intelligent
              </p>
            </div>
          </a>

          {/* Nav links — Jibaya style */}
          <nav className="flex items-center gap-1">
            <a href="/" className="text-white text-[13px] font-semibold px-4 py-2 rounded hover:bg-white/10 transition-colors">
              Assistant
            </a>
            <div className="w-px h-3.5 bg-white/20" />
            <a href="/admin" className="text-white/70 text-[13px] font-medium px-4 py-2 rounded hover:bg-white/10 hover:text-white transition-colors">
              Administration
            </a>
            {/* Lang toggle — Jibaya style */}
            <div className="ml-2 flex items-center gap-0.5 bg-white/10 rounded overflow-hidden">
              <button className="text-white text-[11px] font-bold px-2.5 py-1.5 bg-white/15">FR</button>
              <button className="text-white/60 text-[11px] font-bold px-2.5 py-1.5 hover:bg-white/10 transition-colors">AR</button>
            </div>
          </nav>
        </div>
      </div>

      {/* ── Breadcrumb bar ── */}
      <div className="bg-white border-b border-[#E2EAF6]">
        <div className="max-w-7xl mx-auto px-6 h-9 flex items-center gap-2 text-[12px] text-gray-400">
          <span className="hover:text-jibaya-500 cursor-pointer transition-colors">jibaya.tn</span>
          <span className="text-gray-300">/</span>
          <span className="hover:text-jibaya-500 cursor-pointer transition-colors">Services en ligne</span>
          <span className="text-gray-300">/</span>
          <span className="text-jibaya-600 font-medium">Assistant Fiscal IA</span>
        </div>
      </div>
    </header>
  );
}

function Footer() {
  return (
    <footer>
      {/* Main footer */}
      <div className="bg-[#1A3B6E] text-white">
        <div className="max-w-7xl mx-auto px-6 py-8 grid grid-cols-3 gap-8">
          <div>
            <div className="flex items-center gap-2.5 mb-3">
              <LogoDGI size={32} />
              <span className="font-bold text-sm">Direction Générale des Impôts</span>
            </div>
            <p className="text-white/50 text-xs leading-relaxed">
              Assistant IA basé sur les textes officiels de la DGI.
              Pour usage interne , vérifiez toujours les sources.
            </p>
          </div>

          <div>
            <p className="text-[11px] font-bold uppercase tracking-widest text-white/40 mb-3">Liens rapides</p>
            <div className="flex flex-col gap-1.5">
              {["Déclaration en ligne", "Code fiscal", "Notes communes", "Circulaires"].map((l) => (
                <span key={l} className="text-white/60 text-xs hover:text-white cursor-pointer transition-colors flex items-center gap-1.5">
                  <span className="text-[#C8960C]">›</span> {l}
                </span>
              ))}
            </div>
          </div>

          <div>
            <p className="text-[11px] font-bold uppercase tracking-widest text-white/40 mb-3">Contact</p>
            <div className="flex flex-col gap-1.5 text-xs text-white/60">
              <span>Direction Générale des Impôts</span>
              <span>Ministère des Finances, Tunisie</span>
              <span className="text-[#C8960C] mt-1">www.jibaya.tn</span>
            </div>
          </div>
        </div>
      </div>

      {/* Copyright bar */}
      <div className="bg-[#0F2548] py-2.5 px-6">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <span className="text-white/40 text-[11px]">
            © {new Date().getFullYear()} Direction Générale des Impôts — Tous droits réservés
          </span>
          <span className="text-white/30 text-[11px]">
            الإدارة العامة للضرائب
          </span>
        </div>
      </div>
    </footer>
  );
}
