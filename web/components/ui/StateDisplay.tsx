import type { ReactNode } from "react";
import { AlertCircle, Inbox, Loader2 } from "lucide-react";

type BaseProps = {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
};

export function EmptyState({ title, description, action, className = "" }: BaseProps) {
  return (
    <div className={`ga-state ga-state-empty ${className}`.trim()} role="status">
      <div className="ga-state-icon" aria-hidden="true">
        <Inbox size={20} strokeWidth={1.75} />
      </div>
      <div className="ga-state-body">
        <h3 className="ga-state-title">{title}</h3>
        {description ? <p className="ga-state-desc">{description}</p> : null}
        {action ? <div className="ga-state-action">{action}</div> : null}
      </div>
    </div>
  );
}

export function LoadingState({
  title = "Loading market data",
  description,
  className = "",
}: {
  title?: string;
  description?: ReactNode;
  className?: string;
}) {
  return (
    <div className={`ga-state ga-state-loading ${className}`.trim()} role="status" aria-live="polite">
      <div className="ga-state-icon ga-spin" aria-hidden="true">
        <Loader2 size={20} strokeWidth={1.75} />
      </div>
      <div className="ga-state-body">
        <p className="ga-state-title">{title}</p>
        {description ? <p className="ga-state-desc">{description}</p> : null}
      </div>
    </div>
  );
}

export function ErrorState({ title, description, action, className = "" }: BaseProps) {
  return (
    <div className={`ga-state ga-state-error ${className}`.trim()} role="alert">
      <div className="ga-state-icon" aria-hidden="true">
        <AlertCircle size={20} strokeWidth={1.75} />
      </div>
      <div className="ga-state-body">
        <h3 className="ga-state-title">{title}</h3>
        {description ? <p className="ga-state-desc">{description}</p> : null}
        {action ? <div className="ga-state-action">{action}</div> : null}
      </div>
    </div>
  );
}
