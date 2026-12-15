'use client';

import dynamic from 'next/dynamic';
import { Skeleton } from '@/components/ui/skeleton';

export const LazyChartAreaInteractive = dynamic(
  () =>
    import('./chart-area-interactive').then((mod) => mod.ChartAreaInteractive),
  {
    ssr: false,
    loading: () => <Skeleton className="h-[340px] w-full rounded-xl" />,
  }
);
