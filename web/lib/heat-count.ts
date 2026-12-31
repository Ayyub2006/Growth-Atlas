/* The count line under a heat-dot map. "Plotted" is only true for dots that are actually drawn: where a fitted outline frame pushes some checked
   points out of the picture (they become links below it), the line says so instead of calling all of them plotted. */
export type MapCount = { rows: number; checked: number; shown: number; linked: number; unplaced: number; framed: boolean };

export function mapCountLine({ rows, checked, shown, linked, unplaced, framed }: MapCount): string {
  if (framed && linked > 0) {
    const tail = unplaced > 0 ? `; ${unplaced} without a checked position (all ${rows} are in the table)` : `; all ${rows} are in the table`;
    return `${checked} of ${rows} have checked positions; ${shown} shown as dots here, ${linked} linked beyond the 2016 ward frame${tail}`;
  }
  return `${checked} of ${rows} plotted${unplaced ? `; the other ${unplaced} have no checked position yet (all ${rows} are in the table)` : ""}`;
}
