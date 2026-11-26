type Connection = { apiBase?: string; token?: string };

declare global {
  interface Window {
    ownpast?: Connection;
    /** The same, under its name before 0.6. */
    whaat?: Connection;
  }
}

/** The API's address and the token to call it with, from one place: the server's own page carries the token in a meta
    tag; an app that packages the UI sets `window.ownpast` (or `window.whaat`) before it loads. */
export function apiBase(): string {
  return window.ownpast?.apiBase ?? window.whaat?.apiBase ?? "";
}

export function authToken(): string {
  return (
    window.ownpast?.token ??
    window.whaat?.token ??
    document.querySelector<HTMLMetaElement>('meta[name="ownpast-token"]')?.content ??
    document.querySelector<HTMLMetaElement>('meta[name="whaat-token"]')?.content ??
    ""
  );
}
