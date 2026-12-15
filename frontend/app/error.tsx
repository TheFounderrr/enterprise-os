"use client";

import { ErrorState } from "../components/library/feedback";

export default function WorkspaceError({ reset }: { reset: () => void }) {
  return <main><ErrorState onRetry={reset}>Не удалось открыть страницу.</ErrorState></main>;
}
