"use client";

import { useState, useEffect, useCallback } from "react";
import { Bell, ShieldAlert, AlertTriangle, X, Check } from "lucide-react";
import clsx from "clsx";
import { getAlerts } from "@/lib/api";
import type { AlertItem } from "@/lib/api";

const SEEN_KEY = "dgi_alerts_seen";
const POLL_MS = 120_000; // rafraîchit les alertes toutes les 2 min

function readSeen(): string[] {
  try {
    const raw = localStorage.getItem(SEEN_KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function writeSeen(keys: string[]) {
  try {
    localStorage.setItem(SEEN_KEY, JSON.stringify(keys));
  } catch {
    /* localStorage indisponible — on ignore */
  }
}

export default function NotificationBell() {
  const [alerts, setAlerts]   = useState<AlertItem[]>([]);
  const [authed, setAuthed]   = useState<boolean>(false); // n'affiche la cloche qu'une fois le fetch admin réussi
  const [open, setOpen]       = useState(false);
  const [seen, setSeen]       = useState<string[]>([]);

  const load = useCallback(async () => {
    try {
      const data = await getAlerts();
      setAlerts(data);
      setAuthed(true);
      // si plus aucune alerte active, on réarme le compteur « non lu »
      if (data.length === 0) {
        writeSeen([]);
        setSeen([]);
      }
    } catch {
      // 401/403 (non connecté ou simple utilisateur) → cloche masquée
      setAuthed(false);
      setAlerts([]);
    }
  }, []);

  useEffect(() => {
    setSeen(readSeen());
    load();
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, [load]);

  const unread = alerts.filter((a) => !seen.includes(a.key)).length;

  function togglePanel() {
    const next = !open;
    setOpen(next);
    if (next && alerts.length) {
      // ouvrir = tout marquer comme vu
      const keys = alerts.map((a) => a.key);
      writeSeen(keys);
      setSeen(keys);
    }
  }

  if (!authed) return null;

  return (
    <>
      {/* fermeture au clic extérieur */}
      {open && <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} aria-hidden />}

      <div className="fixed bottom-6 right-6 z-50">
        {/* Panneau */}
        {open && (
          <div className="absolute bottom-16 right-0 w-[360px] max-w-[calc(100vw-3rem)] bg-white rounded-xl border border-navy-900/10 shadow-2 overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-navy-900/10 bg-navy-050">
              <div className="flex items-center gap-2">
                <Bell size={15} className="text-navy-700" />
                <span className="text-[14px] font-semibold text-navy-900">Notifications</span>
                {alerts.length > 0 && (
                  <span className="text-[11px] font-semibold text-grey-500">({alerts.length})</span>
                )}
              </div>
              <button
                onClick={() => setOpen(false)}
                className="text-grey-400 hover:text-navy-800 transition-colors"
                aria-label="Fermer"
              >
                <X size={16} />
              </button>
            </div>

            <div className="max-h-[400px] overflow-y-auto">
              {alerts.length === 0 ? (
                <div className="flex flex-col items-center gap-2 py-10 text-grey-400">
                  <Check size={22} className="text-emerald-500" />
                  <p className="text-[13px]">Aucune alerte — tout va bien.</p>
                </div>
              ) : (
                <ul className="divide-y divide-navy-900/[0.06]">
                  {alerts.map((a) => {
                    const critical = a.level === "critical";
                    const Icon = critical ? ShieldAlert : AlertTriangle;
                    return (
                      <li key={a.key} className="flex items-start gap-3 px-4 py-3 hover:bg-grey-050 transition-colors">
                        <span
                          className={clsx(
                            "w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0",
                            critical ? "bg-red-50 text-red-600" : "bg-amber-50 text-amber-600"
                          )}
                        >
                          <Icon size={16} />
                        </span>
                        <div className="min-w-0">
                          <p className="text-[13px] font-semibold text-navy-900">{a.title}</p>
                          <p className="text-[12px] text-grey-600 mt-0.5 leading-relaxed">{a.message}</p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <a
              href="/admin/analytics"
              className="block text-center text-[12px] font-semibold text-navy-700 hover:text-navy-900 py-2.5 border-t border-navy-900/10 bg-grey-050 transition-colors"
            >
              Ouvrir le tableau de bord
            </a>
          </div>
        )}

        {/* Bouton cloche */}
        <button
          onClick={togglePanel}
          className="relative w-14 h-14 rounded-full bg-navy-800 hover:bg-navy-700 text-white shadow-2 flex items-center justify-center transition-colors"
          aria-label={`Notifications${unread ? ` — ${unread} non lues` : ""}`}
        >
          <Bell size={22} strokeWidth={1.8} />
          {unread > 0 && (
            <span className="absolute -top-0.5 -right-0.5 min-w-[20px] h-5 px-1 rounded-full bg-red-600 text-white text-[11px] font-bold flex items-center justify-center border-2 border-paper">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </button>
      </div>
    </>
  );
}
