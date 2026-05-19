import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import { cookies } from "next/headers";
import { Providers } from "./providers";
import "./globals.css";

/** Supported locales — must stay in sync with LanguageSelector + onboarding-i18n. */
const SUPPORTED_LOCALES = ["en", "hu", "de", "fr", "es", "it", "pt"] as const;
type SupportedLocale = (typeof SUPPORTED_LOCALES)[number];

function resolveLocale(raw: string | undefined): SupportedLocale {
  if (raw && (SUPPORTED_LOCALES as readonly string[]).includes(raw))
    return raw as SupportedLocale;
  return "en";
}

export const metadata: Metadata = {
  metadataBase: new URL("https://dash.occp.ai"),
  title: "OCCP – Mission Control",
  description: "OpenCloud Control Plane Dashboard",
  icons: {
    icon: [
      { url: "/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/favicon-16x16.png", sizes: "16x16", type: "image/png" },
    ],
    apple: "/apple-touch-icon.png",
  },
  openGraph: {
    title: "OCCP – Agent Control Plane",
    description: "Verified Autonomy Pipeline for AI agents",
    images: [{ url: "/logo.png", width: 1000, height: 1000, alt: "OCCP Logo" }],
  },
};

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Next.js 15 cookies() is async. Falls back to "en" if cookie absent.
  const cookieStore = await cookies();
  const lang = resolveLocale(cookieStore.get("occp_lang")?.value);

  return (
    <html lang={lang} className="dark">
      <body
        className={`${GeistSans.variable} ${GeistMono.variable} min-h-screen antialiased bg-[var(--bg)] text-[var(--text)] font-mono scanlines retro-grid`}
      >
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
