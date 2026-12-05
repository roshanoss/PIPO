"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, isFixtureMode } from "@/lib/api";

interface Props {
  children: React.ReactNode;
}

export function Providers({ children }: Props) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: isFixtureMode ? Infinity : 30_000,
            // Not-found and bad data will not fix themselves; only retry network errors.
            retry: (failureCount, error) =>
              !(error instanceof ApiError && error.kind !== "network") &&
              failureCount < 2,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
