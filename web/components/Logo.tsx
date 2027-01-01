export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect x="2" y="2" width="28" height="28" rx="7" fill="var(--accent)" />
      <rect x="8" y="17" width="4" height="7" rx="1" fill="#fff" />
      <rect x="14" y="12" width="4" height="12" rx="1" fill="#fff" />
      <rect x="20" y="8" width="4" height="16" rx="1" fill="#fff" opacity="0.85" />
    </svg>
  );
}
