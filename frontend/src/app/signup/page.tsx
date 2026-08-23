"use client";

import { useState } from "react";
import { UserPlus, AlertCircle, CheckCircle, ArrowLeft } from "lucide-react";
import { LogoDgiFull } from "@/components/Logos";
import { signup } from "@/lib/api";

export default function SignupPage() {
  const [name,     setName]     = useState("");
  const [email,    setEmail]    = useState("");
  const [password, setPassword] = useState("");
  const [confirm,  setConfirm]  = useState("");
  const [error,    setError]    = useState("");
  const [success,  setSuccess]  = useState(false);
  const [loading,  setLoading]  = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (password !== confirm) { setError("Les mots de passe ne correspondent pas"); return; }
    if (password.length < 8)  { setError("Le mot de passe doit faire au moins 8 caractères"); return; }

    setLoading(true);
    try {
      await signup({ email, name, password });
      setSuccess(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de l'inscription");
    } finally {
      setLoading(false);
    }
  }

  if (success) {
    return (
      <div className="min-h-screen bg-paper flex flex-col items-center justify-center px-4">
        <div className="w-full max-w-[400px] space-y-8">
          <div className="flex justify-center"><LogoDgiFull height={52} /></div>
          <div className="bg-white rounded-2xl border border-emerald-100 shadow-2 p-8 text-center space-y-4">
            <div className="w-14 h-14 rounded-full bg-emerald-50 flex items-center justify-center mx-auto">
              <CheckCircle size={28} className="text-emerald-600" />
            </div>
            <h2 className="text-[20px] font-bold text-navy-900">Vérifiez votre email</h2>
            <p className="text-[14px] text-grey-600 leading-relaxed">
              Un lien de confirmation a été envoyé à <strong>{email}</strong>.
              Cliquez dessus pour activer votre compte et accéder à l&apos;assistant.
            </p>
            <a
              href="/login"
              className="inline-flex items-center gap-2 text-[13px] font-semibold text-navy-700 hover:underline"
            >
              <ArrowLeft size={13} />
              Retour à la connexion
            </a>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-[420px] space-y-8">

        <div className="flex justify-center"><LogoDgiFull height={52} /></div>

        <div className="bg-white rounded-2xl border border-navy-900/10 shadow-2 p-8 space-y-6">
          <div>
            <h1 className="text-[22px] font-bold text-navy-900">Créer un compte</h1>
            <p className="text-sm text-grey-500 mt-1">
              Accédez à l&apos;assistant fiscal DGI
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-[12px] font-semibold text-grey-600 uppercase tracking-wide">Nom complet</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                placeholder="Prénom Nom"
                className="w-full text-[14px] border border-navy-900/15 rounded-lg px-4 py-3 focus:outline-none focus:border-navy-700 focus:ring-1 focus:ring-navy-200 transition-all text-navy-900 placeholder:text-grey-400"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-[12px] font-semibold text-grey-600 uppercase tracking-wide">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="prenom.nom@exemple.com"
                className="w-full text-[14px] border border-navy-900/15 rounded-lg px-4 py-3 focus:outline-none focus:border-navy-700 focus:ring-1 focus:ring-navy-200 transition-all text-navy-900 placeholder:text-grey-400"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-[12px] font-semibold text-grey-600 uppercase tracking-wide">Mot de passe</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                placeholder="8 caractères minimum"
                className="w-full text-[14px] border border-navy-900/15 rounded-lg px-4 py-3 focus:outline-none focus:border-navy-700 focus:ring-1 focus:ring-navy-200 transition-all text-navy-900 placeholder:text-grey-400"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-[12px] font-semibold text-grey-600 uppercase tracking-wide">Confirmer le mot de passe</label>
              <input
                type="password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                required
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
              <UserPlus size={15} />
              {loading ? "Envoi en cours…" : "Créer mon compte"}
            </button>
          </form>

          <div className="border-t border-navy-900/[0.06] pt-4 text-center">
            <a href="/login" className="inline-flex items-center gap-1.5 text-[13px] text-grey-500 hover:text-navy-700 transition-colors">
              <ArrowLeft size={13} />
              Retour à la connexion
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
