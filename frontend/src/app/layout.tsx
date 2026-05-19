import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DGI · Assistant Fiscal",
  description: "Assistant juridique et fiscal IA — Direction Générale des Impôts, Tunisie",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body className="min-h-screen bg-paper text-ink font-sans">
        {children}
      </body>
    </html>
  );
}
