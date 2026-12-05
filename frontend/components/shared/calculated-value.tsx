interface Props {
  children: React.ReactNode;
  className?: string;
}

// A number the backend calculated from sourced inputs. Not clickable: its
// trail is the sourced inputs shown alongside it. Formatting only, no math.
export function CalculatedValue({ children, className = "" }: Props) {
  return (
    <span
      title="Calculated in code from the sourced peer inputs"
      className={`cursor-help font-medium tabular-nums underline decoration-ink-muted decoration-dotted decoration-1 underline-offset-4 ${className}`}
    >
      {children}
    </span>
  );
}
