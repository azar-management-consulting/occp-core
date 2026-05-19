import { setRequestLocale } from "next-intl/server";
import { hasLocale } from "next-intl";
import { notFound } from "next/navigation";
import dynamic from "next/dynamic";
import { routing } from "@/i18n/routing";
import { Hero } from "../components/hero";
import { SocialProof } from "../components/social-proof";
import { FeaturesGrid } from "../components/features-grid";
import { Footer } from "../components/footer";

function SectionSkeleton() {
  return (
    <div
      className="mx-auto max-w-6xl px-4 py-20 animate-pulse"
      aria-hidden="true"
    >
      <div className="mb-12 flex flex-col items-center gap-3">
        <div className="h-3 w-20 rounded bg-bg-elev" />
        <div className="h-6 w-64 rounded bg-bg-elev" />
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="h-48 rounded-xl border border-border-subtle bg-bg-elev" />
        ))}
      </div>
    </div>
  );
}

const PricingPreview = dynamic(
  () =>
    import("../components/pricing-preview").then((m) => ({
      default: m.PricingPreview,
    })),
  { loading: () => <SectionSkeleton />, ssr: false },
);

const FAQ = dynamic(
  () =>
    import("../components/faq").then((m) => ({ default: m.FAQ })),
  { loading: () => <SectionSkeleton />, ssr: false },
);

export default async function Home({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);

  return (
    <main className="min-h-screen">
      <Hero />
      <SocialProof />
      <FeaturesGrid />
      <PricingPreview />
      <FAQ />
      <Footer />
    </main>
  );
}
