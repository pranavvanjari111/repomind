interface Props { size?: number; showWordmark?: boolean }

/** Code brackets around a single point of focus. Keep in step with public/favicon.svg. */
export default function Logo({ size = 28, showWordmark = true }: Props) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <rect width="32" height="32" rx="6" fill="#2557d6" />
        <path d="M10.5 9.5 4.5 16l6 6.5M21.5 9.5l6 6.5-6 6.5" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="16" cy="16" r="3.2" fill="#fff" />
      </svg>
      {showWordmark && <span className="font-semibold tracking-tight" style={{ fontSize: Math.max(15, size * 0.55) }}>RepoMind</span>}
    </span>
  );
}
