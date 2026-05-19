/**
 * Ensures every locale message bundle exposes the same key tree as English.
 *
 * Loads JSON via Node's fs to sidestep Vitest JSON-default-import issues
 * under jsdom/happy-dom.
 */
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const __filename = fileURLToPath(import.meta.url);
const messagesDir = join(dirname(__filename), "..", "..", "messages");

function loadLocale(code: string): Record<string, unknown> {
  return JSON.parse(readFileSync(join(messagesDir, `${code}.json`), "utf-8"));
}

function collectKeys(obj: unknown, prefix = ""): string[] {
  if (typeof obj !== "object" || obj === null) return [];
  const out: string[] = [];
  for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
    const full = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "object" && v !== null) {
      out.push(...collectKeys(v, full));
    } else {
      out.push(full);
    }
  }
  return out.sort();
}

const EN_KEYS = collectKeys(loadLocale("en"));

describe("locale message key parity", () => {
  const codes = ["hu", "de", "fr", "es", "it", "pt"];

  it.each(codes)("%s has every key present in en.json", (code) => {
    const keys = collectKeys(loadLocale(code));
    const missing = EN_KEYS.filter((k) => !keys.includes(k));
    expect(missing, `${code} missing ${missing.length} key(s)`).toEqual([]);
  });
});
