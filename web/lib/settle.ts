import type { ReactElement, ReactNode } from "react";

/** Resolve an async server component to plain markup BEFORE it is placed in the page tree. An async component that suspends inside a board
    raced hydration on the Ahmedabad page (React #418: 40% of dev loads, 16% on production; ERR-017). Awaiting it here means the tree React
    streams holds only synchronous elements. Non-async elements are returned unchanged. */
export async function settle(el: ReactElement): Promise<ReactNode> {
  const t = el.type as unknown;
  return typeof t === "function" ? await (t as (p: unknown) => ReactNode | Promise<ReactNode>)(el.props) : el;
}
