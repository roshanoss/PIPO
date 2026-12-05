import { AppBar } from "@/components/run/app-bar";
import { SetupForm } from "@/components/setup/setup-form";

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col">
      <AppBar />
      <main className="mx-auto w-full max-w-[560px] px-6 pt-24 pb-16">
        <h1 className="font-display text-[40px]/[48px] tracking-[-0.01em] text-ink">
          Value an IPO
        </h1>
        <p className="mt-2 mb-8 text-[15px]/[22px] text-ink-muted">
          Peers, filings and every number traced to its source.
        </p>
        <SetupForm />
      </main>
    </div>
  );
}
