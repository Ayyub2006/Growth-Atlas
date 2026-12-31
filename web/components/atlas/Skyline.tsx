/** A generic illustrated skyline (no landmark is claimed); the variant only changes the rhythm and the sun, so city tiles differ. */
const SHAPES = [
  "M0 120V82h22V60h20v22h14V48h26v34h12V40h18v42h16V64h24v18h14V36h20v46h16V58h22v24h30v38z",
  "M0 120V74h18V54h26v20h16V36h22v38h14V60h20v14h18V30h24v44h14V50h22v24h20V44h24v76z",
  "M0 120V88h26V58h18v30h20V42h22v46h12V66h24v22h16V34h18v54h18V60h22v28h32v32z",
  "M0 120V70h20V50h22v20h18V58h20v12h16V28h26v42h14V54h22v16h20V40h18v30h24v50z",
];
export default function Skyline({ v = 0, tone = "teal" }: { v?: number; tone?: "teal" | "coral" | "gold" | "indigo" }) {
  const back = SHAPES[v % SHAPES.length], front = SHAPES[(v + 2) % SHAPES.length];
  return (
    <svg className={`skyline sky-${tone}`} viewBox="0 0 280 120" preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
      <circle cx={200 - v * 30} cy={34} r={18} className="sky-sun" />
      <path d={back} className="sky-back" transform="scale(1.0)" />
      <path d={front} className="sky-front" transform="translate(30 14) scale(0.9)" />
    </svg>
  );
}
