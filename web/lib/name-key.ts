/* One place-name matcher for area, city and state names, mirrored in platform/src/atlas_platform/name_key.py (same vectors:
   shared/name_key_vectors.json). Names reach us spelled many ways (Kubernagr / Kubernagar, Wadaj / Vadaj, "Narol Gam",
   "Navrangpura (DRAFT)"); an exact-string join silently drops the row. Two safe tiers plus a review tier:
     exact  - same letters and digits after case, accents, punctuation and "(DRAFT)" style qualifiers
     folded - same key after Indian-English spelling folds (w/v, doubled letters, vowel pairs, silent h, village suffixes)
     review - same consonant skeleton, or one edit apart on a long key: a CANDIDATE, never linked automatically
     none   - different places (Vastral / Vastrapur stay apart)
   Only exact and folded may join data; review is surfaced for a person, never discarded and never guessed. */
export type NameMatch = "exact" | "folded" | "review" | "none";

const GENERIC = new Set(["village", "gam", "gaam", "gaon", "city", "town", "nagar-palika"]);

const plain = (s: string): string =>
  s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/\(.*?\)|\bdraft\b.*$/g, " ").replace(/&/g, " and ");

export const exactKey = (s: string): string => plain(s).replace(/[^a-z0-9]/g, "");

export function foldKey(s: string): string {
  const words = plain(s).split(/[^a-z0-9]+/).filter(Boolean);
  const kept = words.filter((w) => !GENERIC.has(w));
  const base = (kept.length ? kept : words).join("");
  return base
    .replace(/w/g, "v").replace(/ph/g, "f").replace(/(.)h/g, (m, c) => (c === "s" || c === "c" ? m : c))
    .replace(/h/g, "")
    .replace(/(aa|ee|oo|ii|uu)/g, (m) => m[0]).replace(/y(?=a|$)/g, "i").replace(/(.)\1+/g, "$1");
}

const skeleton = (k: string): string => k.charAt(0) + k.slice(1).replace(/[aeiou]/g, "");

function oneEdit(a: string, b: string): boolean {
  if (Math.abs(a.length - b.length) > 1 || a === b) return false;
  let i = 0; while (i < a.length && i < b.length && a[i] === b[i]) i++;
  if (a.length === b.length) return a.slice(i + 1) === b.slice(i + 1) || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
  const [s, l] = a.length < b.length ? [a, b] : [b, a];
  return s.slice(i) === l.slice(i + 1);
}

export function matchName(a: string, b: string): NameMatch {
  const ea = exactKey(a), eb = exactKey(b);
  if (!ea || !eb) return "none";
  if (ea === eb) return "exact";
  const fa = foldKey(a), fb = foldKey(b);
  if (fa === fb) return "folded";
  const sk = skeleton(fa) === skeleton(fb);
  if (sk && fa.length >= 5 && fb.length >= 5 && Math.abs(fa.length - fb.length) <= 1) return "folded"; // one dropped vowel: Kubernagr / Kubernagar
  if (fa.length >= 4 && fb.length >= 4 && (sk || (fa.length >= 5 && oneEdit(fa, fb)))) return "review";
  return "none";
}

export type NameIndex<T> = { find(name: string): { item: T; how: "exact" | "folded" } | null; review(name: string): T[] };
/** Index over candidate names: find() answers only exact/folded and only when ONE candidate fits (ambiguity = no link). */
export function nameIndex<T>(items: T[], nameOf: (t: T) => string): NameIndex<T> {
  const by = (name: string, want: NameMatch) => items.filter((it) => matchName(name, nameOf(it)) === want);
  return {
    find(name) {
      const e = by(name, "exact"); if (e.length === 1) return { item: e[0], how: "exact" };
      if (e.length > 1) return null;
      const f = by(name, "folded"); return f.length === 1 ? { item: f[0], how: "folded" } : null;
    },
    review: (name) => by(name, "review"),
  };
}
