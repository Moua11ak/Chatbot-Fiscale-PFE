/**
 * Logos using the official provided image assets.
 * Images are served from /public/.
 */

import Image from "next/image";

// ── DGI Logo ───────────────────────────────────────────────────────────────

export function LogoDGI({ size = 48 }: { size?: number }) {
  return (
    <Image
      src="/OIP-removebg-preview.png"
      alt="DGI — Direction Générale des Impôts"
      width={size}
      height={size}

      style={{ objectFit: "contain" }}
    />
  );
}

// ── Ministère des Finances Logo ────────────────────────────────────────────

export function LogoMinistere({ size = 44 }: { size?: number }) {
  return (
    <Image
      src="/minestre-des-finances.png"
      alt="Ministère des Finances — Tunisie"
      width={size}
      height={size}
      style={{ objectFit: "contain" }}
    />
  );
}

// ── CIMF Logo (transparent) ────────────────────────────────────────────────

export function LogoCIMF({ size = 44 }: { size?: number }) {
  return (
    <Image
      src="/logoCIMF_transparent.png"
      alt="CIMF"
      width={size}
      height={size}
      style={{ objectFit: "contain" }}
    />
  );
}

// ── République de Tunisie (kept as SVG fallback) ───────────────────────────

export function LogoRepublique({ size = 40 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="République Tunisienne"
    >
      <circle cx="50" cy="50" r="48" fill="white" stroke="#E70013" strokeWidth="5" />
      <circle cx="50" cy="50" r="34" fill="#E70013" />
      <circle cx="50" cy="50" r="18" fill="white" />
      <circle cx="55" cy="50" r="14" fill="#E70013" />
      <polygon
        points="65,50 67,55.8 73,55.8 68.5,59.3 70.4,65 65,61.5 59.6,65 61.5,59.3 57,55.8 63,55.8"
        fill="white"
        transform="translate(0,-8)"
      />
    </svg>
  );
}

// ── App wordmark ───────────────────────────────────────────────────────────

export function LogoWordmark({ className = "" }: { className?: string }) {
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <Image src="/dgi.jpg" alt="DGI" width={28} height={28} style={{ objectFit: "contain" }} />
      <span style={{ fontFamily: "Georgia, serif", color: "#93afd4", fontSize: 11, letterSpacing: "0.03em" }}>
        Assistant Fiscal DGI
      </span>
    </div>
  );
}
