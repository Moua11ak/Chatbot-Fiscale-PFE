"use client";

import { useState, useEffect, useCallback } from "react";
import { Users, CheckCircle, XCircle, Clock, ArrowLeft, RefreshCw, ShieldCheck, ShieldPlus } from "lucide-react";
import clsx from "clsx";
import { LogoDgiFull } from "@/components/Logos";
import { listUsers, approveUser, disableUser, promoteUser } from "@/lib/api";
import type { UserResponse } from "@/lib/api";

export default function UsersPage() {
  const [users,   setUsers]   = useState<UserResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [acting,  setActing]  = useState<number | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try { setUsers(await listUsers()); } catch { setUsers([]); }
    setLoading(false);
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  async function handleApprove(id: number) {
    setActing(id);
    try { await approveUser(id); await refresh(); }
    catch (err) { alert(err instanceof Error ? err.message : "Erreur"); }
    setActing(null);
  }

  async function handleDisable(id: number) {
    if (!confirm("Désactiver ce compte ?")) return;
    setActing(id);
    try { await disableUser(id); await refresh(); }
    catch (err) { alert(err instanceof Error ? err.message : "Erreur"); }
    setActing(null);
  }

  async function handlePromote(id: number) {
    if (!confirm("Promouvoir ce compte administrateur ?")) return;
    setActing(id);
    try { await promoteUser(id); await refresh(); }
    catch (err) { alert(err instanceof Error ? err.message : "Erreur"); }
    setActing(null);
  }

  const pending  = users.filter((u) => u.status === "pending");
  const active   = users.filter((u) => u.status === "active");
  const disabled = users.filter((u) => u.status === "disabled");

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      {/* Header */}
      <header className="bg-paper border-b border-navy-900/10">
        <div className="max-w-[1200px] mx-auto px-8 h-[72px] flex items-center justify-between">
          <a href="/" className="flex items-center" aria-label="DGI">
            <LogoDgiFull height={48} />
          </a>
          <div className="flex items-center gap-4">
            <a
              href="/admin"
              className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-navy-800 transition-colors"
            >
              <ArrowLeft size={14} />
              Panneau admin
            </a>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-[900px] mx-auto w-full px-8 py-10 space-y-8">
        <div className="flex items-end justify-between flex-wrap gap-4">
          <div>
            <p className="eyebrow mb-1.5">Super administration</p>
            <h1 className="text-[28px] font-bold text-navy-900 tracking-[-0.01em]">
              Gestion des accès
            </h1>
            <p className="text-grey-700 text-sm mt-1.5">
              Approuvez ou désactivez les comptes des agents CIFD et ministère.
            </p>
          </div>
          <button
            onClick={refresh}
            className="inline-flex items-center gap-2 text-sm text-grey-700 hover:text-navy-800 border border-navy-900/15 hover:border-navy-700 bg-white px-4 py-2 rounded-lg transition-colors"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            Actualiser
          </button>
        </div>

        {/* Pending */}
        {pending.length > 0 && (
          <Section
            title="En attente d'approbation"
            icon={Clock}
            iconClass="text-amber-600"
            bgClass="bg-amber-50 border-amber-100"
          >
            {pending.map((u) => (
              <UserRow key={u.id} user={u} acting={acting === u.id}>
                <button
                  onClick={() => handleApprove(u.id)}
                  disabled={acting === u.id}
                  className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 px-3 py-1.5 rounded-md transition-colors"
                >
                  <CheckCircle size={12} />
                  Approuver
                </button>
                <button
                  onClick={() => handleDisable(u.id)}
                  disabled={acting === u.id}
                  className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-red-700 hover:bg-red-50 border border-red-200 disabled:opacity-50 px-3 py-1.5 rounded-md transition-colors"
                >
                  <XCircle size={12} />
                  Rejeter
                </button>
              </UserRow>
            ))}
          </Section>
        )}

        {/* Active */}
        <Section title="Comptes actifs" icon={ShieldCheck} iconClass="text-emerald-600" bgClass="bg-white border-navy-900/10">
          {loading ? (
            <div className="px-6 py-8 text-center text-grey-400 text-sm animate-pulse">Chargement…</div>
          ) : active.length === 0 ? (
            <div className="px-6 py-8 text-center text-grey-500 text-sm">Aucun compte actif</div>
          ) : (
            active.map((u) => (
              <UserRow key={u.id} user={u} acting={acting === u.id}>
                {u.role === "user" && u.admin_requested_at && (
                  <button
                    onClick={() => handlePromote(u.id)}
                    disabled={acting === u.id}
                    className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-white bg-navy-700 hover:bg-navy-600 disabled:opacity-50 px-3 py-1.5 rounded-md transition-colors"
                  >
                    <ShieldPlus size={12} />
                    Promouvoir admin
                  </button>
                )}
                <button
                  onClick={() => handleDisable(u.id)}
                  disabled={acting === u.id}
                  className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-red-700 hover:bg-red-50 border border-red-200 disabled:opacity-50 px-3 py-1.5 rounded-md transition-colors"
                >
                  <XCircle size={12} />
                  Désactiver
                </button>
              </UserRow>
            ))
          )}
        </Section>

        {/* Disabled */}
        {disabled.length > 0 && (
          <Section title="Comptes désactivés" icon={XCircle} iconClass="text-grey-400" bgClass="bg-white border-navy-900/10">
            {disabled.map((u) => (
              <UserRow key={u.id} user={u} acting={acting === u.id}>
                <button
                  onClick={() => handleApprove(u.id)}
                  disabled={acting === u.id}
                  className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-navy-700 hover:bg-navy-050 border border-navy-200 disabled:opacity-50 px-3 py-1.5 rounded-md transition-colors"
                >
                  <CheckCircle size={12} />
                  Réactiver
                </button>
              </UserRow>
            ))}
          </Section>
        )}
      </main>
    </div>
  );
}

function Section({
  title, icon: Icon, iconClass, bgClass, children,
}: {
  title: string;
  icon: React.ElementType;
  iconClass: string;
  bgClass: string;
  children: React.ReactNode;
}) {
  return (
    <div className={clsx("rounded-xl border overflow-hidden shadow-1", bgClass)}>
      <div className="px-6 py-4 border-b border-navy-900/[0.06] flex items-center gap-2">
        <Icon size={15} className={iconClass} />
        <p className="text-sm font-semibold text-navy-800">{title}</p>
      </div>
      <div className="divide-y divide-navy-900/[0.06]">{children}</div>
    </div>
  );
}

function UserRow({
  user, acting, children,
}: {
  user: UserResponse;
  acting: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between px-6 py-3.5 gap-4 flex-wrap">
      <div className="space-y-0.5 min-w-0">
        <p className="text-[14px] font-semibold text-navy-900 truncate">{user.name}</p>
        <p className="text-[12px] text-grey-500">{user.email}</p>
        <div className="flex items-center gap-2 mt-1 flex-wrap">
          <span className={clsx(
            "text-[10px] font-bold px-2 py-0.5 rounded-full border",
            user.role === "super_admin"
              ? "bg-gold-100 text-gold-900 border-gold-300"
              : user.role === "admin"
              ? "bg-navy-050 text-navy-700 border-navy-200"
              : "bg-grey-050 text-grey-600 border-grey-200"
          )}>
            {user.role === "super_admin" ? "Super admin" : user.role === "admin" ? "Admin" : "Utilisateur"}
          </span>
          {user.admin_requested_at && (
            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full border bg-amber-50 text-amber-700 border-amber-200">
              Demande d&apos;accès admin
            </span>
          )}
          {user.approved_by && (
            <span className="text-[11px] text-grey-400">
              approuvé par {user.approved_by}
            </span>
          )}
        </div>
      </div>
      <div className="flex items-center gap-2 flex-shrink-0">
        {acting && <RefreshCw size={13} className="text-grey-400 animate-spin" />}
        {!acting && children}
      </div>
    </div>
  );
}
