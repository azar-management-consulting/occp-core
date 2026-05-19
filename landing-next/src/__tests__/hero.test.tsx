import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it } from "vitest";

import { Hero } from "../app/components/hero";
import en from "../../messages/en.json";

describe("Hero", () => {
  it("renders a top-level heading", () => {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <Hero />
      </NextIntlClientProvider>,
    );
    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading).toBeInTheDocument();
  });

  it("renders at least one primary CTA (link or button)", () => {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <Hero />
      </NextIntlClientProvider>,
    );
    const ctas = [
      ...screen.queryAllByRole("link"),
      ...screen.queryAllByRole("button"),
    ];
    expect(ctas.length).toBeGreaterThan(0);
  });
});
