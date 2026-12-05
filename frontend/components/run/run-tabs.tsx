"use client";

import Link from "next/link";
import { SharedLayoutBg } from "@/components/motion/shared-layout-bg";
import { usePathname, useSearchParams } from "next/navigation";
import {
  Activity,
  ChartNoAxesGantt,
  GitCompare,
  ListChecks,
  Users,
} from "lucide-react";

export const runTabs = [
  { id: "progress", label: "Progress", icon: Activity },
  { id: "peers", label: "Peers", icon: Users },
  { id: "valuation", label: "Valuation", icon: ChartNoAxesGantt },
  { id: "changes", label: "Changes", icon: GitCompare },
  { id: "review", label: "Review", icon: ListChecks },
] as const;

export type RunTabId = (typeof runTabs)[number]["id"];

export const defaultRunTab: RunTabId = "valuation";

export function parseRunTab(value: string | null): RunTabId {
  return runTabs.some((tab) => tab.id === value)
    ? (value as RunTabId)
    : defaultRunTab;
}

interface Props {
  openCount: number;
}

export function RunTabs({ openCount }: Props) {
  const pathname = usePathname();
  const active = parseRunTab(useSearchParams().get("tab"));

  return (
    <nav aria-label="Run sections" className="border-b border-line-subtle px-8">
      <SharedLayoutBg as="ul" inset={5} className="-mb-px flex-row gap-6" pillContainerClassName="inset-y-1" pillClassName="rounded-md bg-selected">
        {runTabs.map(({ id, label, icon: Icon }) => {
          const isActive = id === active;
          return (
            <li key={id}>
              <Link
                href={`${pathname}?tab=${id}`}
                scroll={false}
                aria-current={isActive ? "page" : undefined}
                className={`flex h-11 items-center gap-2 border-b-2 text-[14px]/[20px] outline-none transition-colors duration-150 ease-out focus-visible:text-ink focus-visible:ring-2 focus-visible:ring-focus ${
                  isActive
                    ? "border-brand font-medium text-ink"
                    : "border-transparent text-ink-muted hover:text-ink-secondary"
                }`}
              >
                <Icon
                  className={`h-4 w-4 ${isActive ? "text-brand" : ""}`}
                  strokeWidth={1.5}
                  aria-hidden
                />
                {label}
                {id === "review" && openCount > 0 && (
                  <span
                    className="rounded-full bg-warning-bg px-1.5 text-[12px]/[18px] font-medium tabular-nums text-warning"
                    aria-label={`${openCount} open`}
                  >
                    {openCount}
                  </span>
                )}
              </Link>
            </li>
          );
        })}
      </SharedLayoutBg>
    </nav>
  );
}
