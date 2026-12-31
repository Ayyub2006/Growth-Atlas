import Link from "next/link";
import { Compass } from "lucide-react";

export default function NotFound() {
  return (
    <div className="statuspage">
      <Compass size={32} strokeWidth={1.75} aria-hidden="true" />
      <h1>We have no page here</h1>
      <p className="sub">The address does not match an area, city or project in the Atlas. Names we do not track yet are never filled in with guesses.</p>
      <p><Link className="btn" href="/gujarat/ahmedabad">Browse Ahmedabad</Link> <Link className="btn ghost" href="/">India overview</Link></p>
    </div>
  );
}
