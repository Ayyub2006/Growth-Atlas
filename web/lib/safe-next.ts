/** Where to go after sign-in: only a path inside the account area on THIS site (one leading slash, no "//", no backslash, no scheme). Else the account home. */
export function safeNext(raw: string | null | undefined): string {
  if (!raw || raw.includes("..") || !/^\/account(\/[A-Za-z0-9._~-]+)*(\?[A-Za-z0-9_=&.~%-]*)?$/.test(raw)) return "/account";
  return raw;
}
