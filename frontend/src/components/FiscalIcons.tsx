// ── Fiscal iconography ───────────────────────────────────────────────────
// Bespoke monoline pictograms, drawn to the source pattern library's own
// spec: single stroke weight, rounded caps/joins, no fill except one small
// solid accent dot marking the meaningful detail. Every icon takes its
// color from `currentColor` — set text-color on the parent, same as the
// lucide-react icons they replace.

type IconProps = { size?: number; className?: string; strokeWidth?: number };

// ── Audience icons ───────────────────────────────────────────────────────

// Particuliers — attestation / fiscal ID card
export function IconIdCard({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <rect x="3" y="6" width="18" height="13" rx="2.2" />
      <line x1="6.5" y1="15" x2="12.5" y2="15" />
      <line x1="6.5" y1="12" x2="10.5" y2="12" />
      <circle cx="16.8" cy="10.4" r="2" />
    </svg>
  );
}

// Entreprises — miniature colonnade skyline (echoes the page-level Colonnade motif)
export function IconColonnade({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <line x1="2.5" y1="20" x2="21.5" y2="20" />
      <line x1="5" y1="20" x2="5" y2="9" />
      <line x1="9.5" y1="20" x2="9.5" y2="5.5" />
      <line x1="14" y1="20" x2="14" y2="11" />
      <line x1="18.5" y1="20" x2="18.5" y2="13.5" />
      <circle cx="9.5" cy="3.6" r="1.2" fill="currentColor" stroke="none" />
    </svg>
  );
}

// Professions libérales — briefcase with an autonomous-mechanism dial
export function IconBriefcaseGear({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d="M8.5 8 V6.3 A1.8 1.8 0 0 1 10.3 4.5 h3.4 A1.8 1.8 0 0 1 15.5 6.3 V8" />
      <rect x="3" y="8" width="18" height="11.5" rx="2.1" />
      <circle cx="12" cy="13.6" r="2.3" />
      <circle cx="12" cy="13.6" r="0.6" fill="currentColor" stroke="none" />
    </svg>
  );
}

// Étudiants & chercheurs — open book, one continuous stroke, single marked passage
export function IconOpenBook({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d="M12 6.2 C10.2 4.8 6.8 4.3 4.2 4.9 V17.3 C6.8 16.7 10.2 17.2 12 18.6 C13.8 17.2 17.2 16.7 19.8 17.3 V4.9 C17.2 4.3 13.8 4.8 12 6.2 Z" />
      <line x1="12" y1="6.2" x2="12" y2="18.6" />
      <circle cx="16.2" cy="8.6" r="1" fill="currentColor" stroke="none" />
    </svg>
  );
}

// ── FAQ category icons ───────────────────────────────────────────────────

// L'assistant — reply bubble with a trailing caret, echoing the streaming caret in chat
export function IconAssistant({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d="M4 6.2 h16 a1 1 0 0 1 1 1 v8.6 a1 1 0 0 1 -1 1 H9.2 L5 20.3 V16.8 H4 a1 1 0 0 1 -1 -1 V7.2 a1 1 0 0 1 1 -1 Z" />
      <line x1="7.3" y1="10.9" x2="14.3" y2="10.9" />
      <circle cx="17.3" cy="10.9" r="1" fill="currentColor" stroke="none" />
    </svg>
  );
}

// Fiabilité & Sources — shield with a verified mark and a base seal
export function IconShieldCheck({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d="M12 3.2 L19 6 V11 C19 15.4 16 18.3 12 19.8 C8 18.3 5 15.4 5 11 V6 Z" />
      <path d="M8.8 11.4 L10.8 13.4 L15.3 9" />
      <circle cx="12" cy="17.4" r="0.9" fill="currentColor" stroke="none" />
    </svg>
  );
}

// Confidentialité — lock with a keyhole dot
export function IconLockDot({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <rect x="5" y="11" width="14" height="9" rx="2.1" />
      <path d="M8 11 V7.6 a4 4 0 0 1 8 0 V11" />
      <circle cx="12" cy="15.1" r="1.1" fill="currentColor" stroke="none" />
    </svg>
  );
}

// Utilisation — compass, matching the "outil d'orientation" language in copy
export function IconCompass({ size = 22, className, strokeWidth = 1.6 }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className}>
      <circle cx="12" cy="12" r="8.3" />
      <path d="M15.2 8.8 L13.1 13.1 L8.8 15.2 L10.9 10.9 Z" />
      <circle cx="12" cy="12" r="1" fill="currentColor" stroke="none" />
    </svg>
  );
}
