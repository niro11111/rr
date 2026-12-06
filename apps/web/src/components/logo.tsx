
/** Brand mark: a node network inside a rounded tile (gradient primary → secondary). */
export function LogoMark({ size = 36, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" className={`shrink-0 ${className ?? ""}`} aria-hidden>
      <defs>
        <linearGradient id="nx-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--color-primary)" />
          <stop offset="1" stopColor="var(--color-secondary)" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="11" fill="url(#nx-g)" />
      <g stroke="var(--color-on-primary)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" fill="none">
        <path d="M13 29V11l14 18V11" />
      </g>
      <g fill="var(--color-on-primary)">
        <circle cx="13" cy="11" r="3.2" />
        <circle cx="27" cy="29" r="3.2" />
        <circle cx="13" cy="29" r="2" />
        <circle cx="27" cy="11" r="2" />
      </g>
    </svg>
  );
}

export function Wordmark({ sub = true }: { sub?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      <div className="leading-tight">
        <div className="text-sm font-black tracking-wider">INSTINCT NEXUS</div>
        {sub && <div className="text-[11px] text-muted">AI Operating Intelligence</div>}
      </div>
    </div>
  );
}
