import { describe, expect, it } from "vitest";

import { routing } from "@/i18n/routing";

describe("i18n routing", () => {
  it("declares 7 locales", () => {
    expect(routing.locales).toHaveLength(7);
  });

  it("includes en, hu, de, fr, es, it, pt", () => {
    for (const code of ["en", "hu", "de", "fr", "es", "it", "pt"] as const) {
      expect(routing.locales).toContain(code);
    }
  });

  it("defaults to en", () => {
    expect(routing.defaultLocale).toBe("en");
  });
});
