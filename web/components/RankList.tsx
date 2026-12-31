export type RankItem = { name: string; v: number; note?: string };

export default function RankList({ items, unit, fmt, onPick, delegated }: { items: RankItem[]; unit: string; fmt: (v: number) => string; onPick?: (name: string) => void; delegated?: boolean }) {
  const mx = Math.max(...items.map((i) => Math.abs(i.v)), 1);
  return (
    <ol className="rank" aria-label={`Ranking, ${unit}`}>
      {items.map((it, i) => (
        <li key={it.name}>
          <span className="no">{i + 1}</span>
          <span>
            {onPick ? <button type="button" className="link" onClick={() => onPick(it.name)}>{it.name}</button> : delegated ? <button type="button" className="link" data-pick={it.name}>{it.name}</button> : it.name}
            {it.note && <span className="no"> {it.note}</span>}
          </span>
          <span className="val">{fmt(it.v)}</span>
          <span className="bar" aria-hidden="true"><i className={it.v < 0 ? "neg" : ""} style={{ width: `${Math.max(2, (Math.abs(it.v) / mx) * 100)}%` }} /></span>
        </li>
      ))}
    </ol>
  );
}
