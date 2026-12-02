/** The CohereSpace mark (stacked layers). Decorative: the name always appears next to it. */
export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <img
      className="brand-mark"
      src="/brand/coherespace-icon-64.png"
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
    />
  );
}
