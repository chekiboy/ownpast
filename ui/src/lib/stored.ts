/* `whaat-` is the prefix these keys had before 0.6; callers write only the `ownpast-` key. Both exports may throw
   where storage is unavailable. */
const NEW = "ownpast-";
const OLD = "whaat-";

const oldKey = (key: string) => (key.startsWith(NEW) ? OLD + key.slice(NEW.length) : null);

export function readStored(key: string): string | null {
  const value = localStorage.getItem(key);
  const old = oldKey(key);
  return value === null && old ? localStorage.getItem(old) : value;
}

export function removeStored(key: string): void {
  localStorage.removeItem(key);
  const old = oldKey(key);
  if (old) localStorage.removeItem(old);
}
