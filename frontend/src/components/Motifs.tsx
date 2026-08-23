import clsx from "clsx";

// ── Civic-skyline motifs ─────────────────────────────────────────────────
// Shared decorative devices for the app shell. Linework resolves to the
// existing DGI navy tokens; the accent dot on each motif uses Signature
// Cyan (--dgi-cyan-*, see globals.css) — the one new color from the source
// pattern library, reserved for these motifs specifically. Gold stays the
// institutional accent everywhere else in the app.

// ── Colonnade ─────────────────────────────────────────────────────────────
// A staggered row of hairline columns on a baseline — DGI's own "column"
// mark, pluralized into a skyline. Marks the seam between two sections.
// The tallest column carries a small cyan light, echoing the sun/beacon
// used above the peak in the source composition.

const COLONNADE_HEIGHTS = [12, 19, 13, 27, 17, 23, 13, 31, 19, 25, 15, 35, 21, 27, 15, 23, 13, 19, 11, 17, 10, 15];

export function Colonnade({
  tone = "onPaper",
  className = "",
}: {
  tone?: "onPaper" | "onNavy";
  className?: string;
}) {
  const stroke = tone === "onNavy" ? "#FFFFFF" : "var(--dgi-navy-900)";
  const strokeOpacity = tone === "onNavy" ? 0.14 : 0.12;
  const gap = 480 / COLONNADE_HEIGHTS.length;
  const peakIndex = COLONNADE_HEIGHTS.indexOf(Math.max(...COLONNADE_HEIGHTS));

  return (
    <svg
      viewBox="0 0 480 40"
      preserveAspectRatio="none"
      className={className}
      aria-hidden="true"
    >
      <line x1="0" y1="39.25" x2="480" y2="39.25" stroke={stroke} strokeOpacity={strokeOpacity} strokeWidth={1.5} />
      {COLONNADE_HEIGHTS.map((h, i) => {
        const x = i * gap + gap / 2;
        return (
          <line
            key={i}
            x1={x} y1={40 - h} x2={x} y2={40}
            stroke={stroke}
            strokeOpacity={strokeOpacity}
            strokeWidth={1.5}
            strokeLinecap="round"
          />
        );
      })}
      <circle
        cx={peakIndex * gap + gap / 2}
        cy={40 - COLONNADE_HEIGHTS[peakIndex] - 4.5}
        r="2.4"
        fill="var(--dgi-cyan-500)"
      />
    </svg>
  );
}

// ── StepRuler ─────────────────────────────────────────────────────────────
// A measuring-line with dot ticks, binding a sequence of steps together —
// used only where content is genuinely ordered (a real procedure).

export function StepRuler({ count = 3, className = "" }: { count?: number; className?: string }) {
  return (
    <div className={clsx("relative h-5", className)} aria-hidden="true">
      <div className="absolute inset-x-0 top-1/2 h-px bg-navy-900/10" />
      <div className="relative grid h-full gap-12" style={{ gridTemplateColumns: `repeat(${count}, 1fr)` }}>
        {Array.from({ length: count }).map((_, i) => (
          <div key={i} className="flex items-center">
            <span className="w-[7px] h-[7px] rounded-full bg-cyan-500 ring-4 ring-paper" />
          </div>
        ))}
      </div>
    </div>
  );
}

// ── AxisSeam ──────────────────────────────────────────────────────────────
// Dashed rule with a solid center dot, marking the seam where a structured
// element (citations, data) meets free-form content (the answer prose).

export function AxisSeam({
  tone = "onWhite",
  className = "",
}: {
  tone?: "onWhite" | "onNavy";
  className?: string;
}) {
  const line = tone === "onNavy" ? "border-white/15" : "border-navy-900/15";
  return (
    <div className={clsx("flex items-center gap-2.5", className)} aria-hidden="true">
      <span className={clsx("flex-1 border-t border-dashed", line)} />
      <span className="w-[5px] h-[5px] rounded-full bg-cyan-500 flex-shrink-0" />
      <span className={clsx("flex-1 border-t border-dashed", line)} />
    </div>
  );
}
