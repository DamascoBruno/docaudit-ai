interface BrandLogoProps {
  size?: "sm" | "md";
}

export function BrandMark({ className = "h-6 w-6" }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="10" fill="#111111" />
      <path d="M18 14H36L46 24V50H18V14Z" fill="#FFFFFF" />
      <path d="M36 14V24H46L36 14Z" fill="#D4D4D0" />
      <rect x="23" y="29" width="16" height="3" rx="1" fill="#111111" />
      <rect x="23" y="36" width="11" height="3" rx="1" fill="#6B6B66" />
      <rect x="23" y="43" width="8" height="3" rx="1" fill="#A3A39E" />
      <circle
        cx="44"
        cy="44"
        r="11"
        fill="#166534"
        stroke="#111111"
        strokeWidth="3"
      />
      <path
        d="M39.5 44.2L42.6 47.2L48.8 41"
        stroke="#FFFFFF"
        strokeWidth="2.8"
        strokeLinecap="square"
        strokeLinejoin="miter"
      />
    </svg>
  );
}

export function BrandLogo({ size = "sm" }: BrandLogoProps) {
  const iconClass = size === "md" ? "h-8 w-8" : "h-6 w-6";
  const textClass =
    size === "md"
      ? "font-mono text-sm font-semibold uppercase tracking-[0.16em] text-[#111111]"
      : "font-mono text-xs font-semibold uppercase tracking-[0.16em] text-[#111111]";

  return (
    <span className="inline-flex items-center gap-2.5">
      <BrandMark className={iconClass} />
      <span className="inline-flex items-baseline gap-1.5">
        <span className={textClass}>DOCAUDIT</span>
        <span className="border border-[#166534] bg-[#166534]/10 px-1 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wider text-[#166534]">
          AI
        </span>
      </span>
    </span>
  );
}
