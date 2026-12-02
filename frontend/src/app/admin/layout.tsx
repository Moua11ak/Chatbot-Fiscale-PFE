import NotificationBell from "@/components/NotificationBell";

/**
 * Layout commun à toutes les pages /admin.
 * Ajoute la cloche de notifications flottante (coin inférieur droit).
 * La cloche se masque d'elle-même tant que le fetch admin échoue
 * (pages login/register ou simple utilisateur).
 */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      {children}
      <NotificationBell />
    </>
  );
}
