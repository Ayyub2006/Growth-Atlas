"use client";
import { useEffect, useRef, useState, type ComponentType } from "react";

type Props = { city: string; options: { slug: string; name: string }[]; initial: string[]; initialType?: "flat" | "house" | "plot"; rich?: boolean };

/**
 * The Budget lens sits far below the first screen, so its code is fetched only when the section nears the viewport (or a jump
 * link lands on it). Until then the server HTML carries the heading and a reserved box, so nothing shifts when it arrives. The box is as tall as the loaded lens at each width (.lens-box in globals.css; tests/e2e/lens-geometry.spec.ts proves it).
 */
export default function LazyLens(props: Props) {
  const [Lens, setLens] = useState<ComponentType<Props> | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const load = () => { void import("./BudgetLens").then((m) => setLens(() => m.default)); };
    if (typeof IntersectionObserver === "undefined") { load(); return; }
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); load(); } }, { rootMargin: "400px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  // ONE persistent wrapper carries the reserve: the placeholder and the loaded lens both render inside it, so the box neither grows nor
  // collapses when the lens arrives (removing the reserve with the placeholder moved everything below it up instead).
  return (
    <div ref={box} className={props.rich ? "lens-box rich" : "lens-box"}>  {/* rich: the area has typical per-sqft bands, so the result carries per-measure lines and needs a taller reserve */}
      {Lens ? <Lens {...props} /> : (
        <div>{/* the same wrapper the loaded lens uses, so the heading's margins do not change when it arrives */}
          <h2>Budget lens</h2>
          <p className="sub">What size range a budget buys, from asking-price ranges only. Pick 1 to 3 areas.</p>
        </div>
      )}
    </div>
  );
}
