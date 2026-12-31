import type { ReactNode } from "react";

export type ContainerSize = "narrow" | "default" | "wide";

export default function PageContainer({
  children,
  size = "default",
  className = "",
  as: Tag = "div",
}: {
  children: ReactNode;
  size?: ContainerSize;
  className?: string;
  as?: "div" | "section" | "article";
}) {
  return <Tag className={`ga-container ga-container-${size} ${className}`.trim()}>{children}</Tag>;
}
