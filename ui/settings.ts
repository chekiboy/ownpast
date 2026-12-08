/** A setting under its name, else under its name before 0.6, as the server reads them. */
export function setting(name: string): string | undefined {
  return process.env[`OWNPAST_${name}`] || process.env[`WHAAT_${name}`] || undefined;
}
