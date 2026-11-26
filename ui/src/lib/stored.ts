/** A value this browser kept under an `ownpast-` key, else under the `whaat-` key it had before 0.6, so a language,
    a width or a curation draft chosen then is still there. Writes go to the new key only. May throw where storage is
    unavailable, as `localStorage.getItem` does. */
export function readStored(key: string): string | null {
  const value = localStorage.getItem(key);
  return value !== null || !key.startsWith("ownpast-") ? value : localStorage.getItem(`whaat-${key.slice(8)}`);
}

/** Forget a value under its key and under the key it had before 0.6, so the old value does not come back. */
export function removeStored(key: string): void {
  localStorage.removeItem(key);
  if (key.startsWith("ownpast-")) localStorage.removeItem(`whaat-${key.slice(8)}`);
}
