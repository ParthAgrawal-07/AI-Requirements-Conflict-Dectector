/** The product mark: two requirements, offset, joined by the link the analysis found. */
export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg
      className="brand-mark"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="2.5" y="3" width="11" height="7" rx="2" stroke="currentColor" strokeWidth="1.8" />
      <rect x="10.5" y="14" width="11" height="7" rx="2" stroke="currentColor" strokeWidth="1.8" />
      <path className="brand-link" d="M7 10v4.5a2 2 0 0 0 2 2h1.5" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
