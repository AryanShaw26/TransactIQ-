type Props = {
  variant?: "full" | "icon";
  height?: number;
  className?: string;
  decorative?: boolean;
};

export function Logo({
  variant = "full",
  height = 32,
  className,
  decorative,
}: Props) {
  const src =
    variant === "full"
      ? "/brand/transactiq-logo.png"
      : "/brand/transactiq-icon.png";
  return (
    <img
      src={src}
      height={height}
      style={{ height, width: "auto" }}
      className={className}
      alt={decorative ? "" : "TransactIQ"}
    />
  );
}
