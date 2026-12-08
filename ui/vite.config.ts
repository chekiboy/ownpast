import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/** A setting under its name, else under its name before 0.6 (read until 1.0), as the server reads them. */
function setting(name: string): string | undefined {
  return process.env[`OWNPAST_${name}`] || process.env[`WHAAT_${name}`] || undefined;
}

const SERVER = setting("SERVER") ?? `http://127.0.0.1:${setting("PORT") ?? 1111}`;

/** The server knows where its state folder is on this system; asking it keeps the rule in one place. */
function stateDir(): string {
  return execFileSync("uv", ["run", "--quiet", "ownpast", "state-dir"], {
    cwd: resolve(import.meta.dirname, "../server"),
    encoding: "utf8",
  }).trim();
}

function serverToken(): string {
  const token = setting("TOKEN");
  if (token) return token;
  try {
    return readFileSync(join(setting("STATE_DIR") ?? stateDir(), "token"), "utf8").trim();
  } catch {
    return "";
  }
}

const TOKEN_PLACEHOLDER = "%OWNPAST_TOKEN%";

// The build keeps the placeholder and the Python server fills it in when it serves index.html, so one build works
// behind any state dir; the dev server fills it from the token file itself.
function devToken(): Plugin {
  return {
    name: "ownpast-dev-token",
    apply: "serve",
    transformIndexHtml: (html) => html.replace(TOKEN_PLACEHOLDER, serverToken()),
  };
}

export default defineConfig(({ command }) => ({
  base: command === "build" ? "/ui/" : "/",
  plugins: [tanstackRouter({ target: "react", autoCodeSplitting: true }), react(), tailwindcss(), devToken()],
  resolve: { alias: { "@": resolve(import.meta.dirname, "src") } },
  server: { port: 5173, strictPort: true, proxy: { "/api": { target: SERVER } } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
}));
