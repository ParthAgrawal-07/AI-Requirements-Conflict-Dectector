const FULL_LOGO_SRC = "/CohereSpace%20full%20logo.png";
const ICON_SRC = "/CohereSpace%20icon.png";

export interface BrandMarkProps {
  size?: number;
  variant?: "icon" | "full";
  className?: string;
  alt?: string;
}

/** CohereSpace product mark: renders the supplied full horizontal logo or compact square icon. */
export function BrandMark({ size = 24, variant = "icon", className, alt = "" }: BrandMarkProps) {
  if (variant === "full") {
    return (
      <span className={className ? `brand-full ${className}` : "brand-full"} aria-hidden={alt === "" ? "true" : undefined}>
        <img
          src={FULL_LOGO_SRC}
          alt={alt}
          className="brand-full-img"
          decoding="async"
        />
      </span>
    );
  }

  return (
    <img
      className={className ? `brand-icon ${className}` : "brand-icon"}
      src={ICON_SRC}
      width={size}
      height={size}
      alt={alt}
      aria-hidden={alt === "" ? "true" : undefined}
      decoding="async"
    />
  );
}
