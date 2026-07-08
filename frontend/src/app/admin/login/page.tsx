"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { LogIn, AlertCircle } from "lucide-react";
import { LogoDgiFull } from "@/components/Logos";

export default function LoginPage() {
  const router = useRouter();
  const [email,    setEmail]    = useState("");
  const [password, setPassword] = useState("");
  const [error,    setError]    = useState("");
  const [loading,  setLoading]  = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.detail ?? "Identifiants incorrects");
        return;
      }
      router.push("/admin");
      router.refresh();
    } catch {
      setError("Erreur de connexion au serveur");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-paper flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-[400px] space-y-8">

        {/* Logo */}
        <div className="flex justify-center">
          <LogoDgiFull height={52} />
        </div>

        {/* Card */}
        <div className="bg-white rounded-2xl border border-navy-900/10 shadow-2 p-8 space-y-6">
          <div>
            <h1 className="text-[22px] font-bold text-navy-900">Espace administration</h1>
            <p className="text-sm text-grey-500 mt-1">Accès réservé aux agents CIFD et ministère</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-[12px] font-semibold text-grey-600 uppercase tracking-wide">
                Email institutionnel
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                placeholder="prenom.nom@finances.gov.tn"
                className="w-full text-[14px] border border-navy-900/15 rounded-lg px-4 py-3 focus:outline-none focus:border-navy-700 focus:ring-1 focus:ring-navy-200 transition-all text-navy-900 placeholder:text-grey-400"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-[12px] font-semibold text-grey-600 uppercase tracking-wide">
                Mot de passe
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                placeholder="••••••••"
                className="w-full text-[14px] border border-navy-900/15 rounded-lg px-4 py-3 focus:outline-none focus:border-navy-700 focus:ring-1 focus:ring-navy-200 transition-all text-navy-900 placeholder:text-grey-400"
              />
            </div>

            {error && (
              <div className="flex items-center gap-2 text-sm text-red-700 bg-red-50 border border-red-100 rounded-lg px-4 py-3">
                <AlertCircle size={14} className="flex-shrink-0" />
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 text-[14px] font-semibold text-white bg-navy-700 hover:bg-navy-600 disabled:opacity-50 px-5 py-3 rounded-lg transition-colors shadow-1"
            >
              <LogIn size={15} />
              {loading ? "Connexion…" : "Se connecter"}
            </button>
          </form>

          <div className="border-t border-navy-900/[0.06] pt-4 text-center">
            <p className="text-[13px] text-grey-500">
              Pas encore de compte ?{" "}
              <a href="/admin/register" className="text-navy-700 font-semibold hover:underline">
                Demander un accès
              </a>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
