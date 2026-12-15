'use client';

import { useState } from 'react';
import { createQueryClient } from '@/lib/query/client';
import { QueryClientProvider } from '@tanstack/react-query';
import { ProgressProvider } from '@/context/progress-provider';

export function Providers(props: { children: React.ReactNode }) {
  const [queryClient] = useState(() => createQueryClient());

  return (
    <ProgressProvider
      color="var(--foreground)"
      height="2px"
      delay={300}
      options={{ showSpinner: false }}
    >
      <QueryClientProvider client={queryClient}>
        {props.children}
      </QueryClientProvider>
    </ProgressProvider>
  );
}
