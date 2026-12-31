import type { ReactNode } from "react";

export default function SectionHeader({
  eyebrow,
  title,
  description,
  action,
  meta,
  id,
  level = "h2",
  className = "",
}: {
  eyebrow?: string;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  meta?: ReactNode;
  id?: string;
  level?: "h1" | "h2" | "h3";
  className?: string;
}) {
  const Heading = level;
  return (
    <header className={`ga-section-hdr ${className}`.trim()}>
      <div className="ga-section-hdr-main">
        {eyebrow ? <p className="ga-eyebrow">{eyebrow}</p> : null}
        <Heading id={id} className="ga-section-title">
          {title}
        </Heading>
        {description ? <p className="ga-section-desc">{description}</p> : null}
      </div>
      {(action || meta) ? (
        <div className="ga-section-hdr-aside">
          {meta ? <div className="ga-section-meta">{meta}</div> : null}
          {action ? <div className="ga-section-action">{action}</div> : null}
        </div>
      ) : null}
    </header>
  );
}
