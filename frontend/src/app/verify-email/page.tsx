"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle, AlertCircle } from "lucide-react";
import { LogoDgiFull } from "@/components/Logos";
import { verifyEmail } from "@/lib/api";

function VerifyEmailContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const [state, setState] = useState<"pending" | "error">("pending");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) { setState("error"); setError("Lien invalide"); return; }
    verifyEmail(token)
      .then(() => router.replace("/chat"))
      .catch((err) => {
        setState("error");
        setError(err instanceof Error ? err.message : "Lien invalide ou expiré");
      });
  }, [token, router]);

  return (
    <div className="min-h-screen bg-paper flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-[400px] space-y-8">
        <div className="flex justify-center"><LogoDgiFull height={52} /></div>
        <div className="bg-white rounded-2xl border border-navy-900/10 shadow-2 p-8 text-center space-y-4">
          {state === "pending" ? (
            <>
              <div className="w-14 h-14 rounded-full bg-navy-050 flex items-center justify-center mx-auto animate-pulse">
                <CheckCircle size={28} className="text-navy-700" />
              </div>
              <h2 className="text-[20px] font-bold text-navy-900">Vérification en cours…</h2>
            </>
          ) : (
            <>
              <div className="w-14 h-14 rounded-full bg-red-50 flex items-center justify-center mx-auto">
                <AlertCircle size={28} className="text-red-600" />
              </div>
              <h2 className="text-[20px] font-bold text-navy-900">Lien invalide</h2>
              <p className="text-[14px] text-grey-600 leading-relaxed">{error}</p>
              <a
                href="/signup"
                className="inline-flex items-center gap-2 text-[13px] font-semibold text-navy-700 hover:underline"
              >
                Créer un nouveau compte
              </a>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <VerifyEmailContent />
    </Suspense>
  );
}
