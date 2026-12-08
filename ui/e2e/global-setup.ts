import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

export default function globalSetup() {
  const instance = process.env.OWNPAST_INSTANCE || process.env.WHAAT_INSTANCE;
  const port = process.env.OWNPAST_PORT || process.env.WHAAT_PORT;
  if (!instance || instance === "live" || !port) {
    throw new Error(
      "e2e runs against a test instance, never the live one: set OWNPAST_INSTANCE (e.g. e2e) and OWNPAST_PORT (e.g. 1113)",
    );
  }
  // reports.spec.ts needs a review and a report of another kind; an instance that already runs keeps the reports it
  // started with
  const reports = { e2e: { path: resolve(import.meta.dirname, "fixtures"), dirs: ["reviews", "investigations"] } };
  execFileSync("uv", ["run", "ownpast", "ensure"], {
    cwd: resolve(import.meta.dirname, "../../server"),
    env: { ...process.env, OWNPAST_SHARED_REPORTS: JSON.stringify(reports) },
    stdio: "inherit",
  });
}
