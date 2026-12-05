import { CircleAlert, CircleCheck, CircleX } from "lucide-react";
import type { Metric } from "@shared/schemas";

interface Props {
  metric: Pick<Metric, "verified" | "status">;
}

// Status is never color alone: every state carries an icon and a label.
export function StatusBadge({ metric }: Props) {
  if (metric.status === "rejected") {
    return (
      <Badge className="bg-error-bg text-error" icon={CircleX} label="Rejected" />
    );
  }
  if (metric.status === "needs_review" || !metric.verified) {
    return (
      <Badge
        className="bg-warning-bg text-warning"
        icon={CircleAlert}
        label="Needs review"
      />
    );
  }
  return (
    <Badge
      className="text-success"
      icon={CircleCheck}
      label={metric.status === "approved" ? "Approved" : "Verified"}
    />
  );
}

interface BadgeProps {
  className: string;
  icon: typeof CircleCheck;
  label: string;
}

function Badge({ className, icon: Icon, label }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 text-[12px]/[16px] font-medium ${className}`}
    >
      <Icon className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden />
      {label}
    </span>
  );
}
