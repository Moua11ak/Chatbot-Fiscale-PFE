import Image from "next/image";

// ── Full lockup (DGI + Ministère des Finances, FR/AR) ──────────────────────

export function LogoDgiFull({ className = "", height = 56 }: { className?: string; height?: number }) {
  return (
    <Image
      src="/dgi-logo-full.png"
      alt="DGI · Direction Générale des Impôts"
      width={height * 3}
      height={height}
      style={{ height, width: "auto", objectFit: "contain" }}
      className={className}
      priority
    />
  );
}

export function LogoDgiWhite({ className = "", height = 56 }: { className?: string; height?: number }) {
  return (
    <Image
      src="/dgi-logo-white.png"
      alt="DGI · Direction Générale des Impôts"
      width={height * 3}
      height={height}
      style={{ height, width: height * 3, objectFit: "contain", objectPosition: "left center" }}
      className={className}
    />
  );
}

export function LogoDgiCifd({ className = "", height = 56 }: { className?: string; height?: number }) {
  return (
    <Image
      src="/dgi-logo-cifd.png"
      alt="DGI · CIFD — Centre d'Information Fiscale à Distance"
      width={height * 3}
      height={height}
      style={{ height, width: "auto", objectFit: "contain" }}
      className={className}
    />
  );
}

// ── Column-only marks (avatar / watermark workhorse) ───────────────────────

export function ColumnWhite({ className = "", size = 40 }: { className?: string; size?: number }) {
  return (
    <Image
      src="/dgi-column-white.png"
      alt=""
      width={size}
      height={size}
      style={{ width: size, height: size, objectFit: "contain" }}
      className={className}
      aria-hidden
    />
  );
}

export function ColumnNavy({ className = "", size = 40 }: { className?: string; size?: number }) {
  return (
    <Image
      src="/dgi-column-navy.png"
      alt=""
      width={size}
      height={size}
      style={{ width: size, height: size, objectFit: "contain" }}
      className={className}
      aria-hidden
    />
  );
}

export function ColumnGold({ className = "", size = 40 }: { className?: string; size?: number }) {
  return (
    <Image
      src="/dgi-column-gold.png"
      alt=""
      width={size}
      height={size}
      style={{ width: size, height: size, objectFit: "contain" }}
      className={className}
      aria-hidden
    />
  );
}
