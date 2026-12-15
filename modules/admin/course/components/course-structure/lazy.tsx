'use client';

import dynamic from 'next/dynamic';
import { Skeleton } from '@/components/ui/skeleton';

export const LazyCourseStructure = dynamic(
  () => import('./index').then((mod) => mod.CourseStructure),
  {
    ssr: false,
    loading: () => (
      <div className="space-y-4">
        <Skeleton className="h-14 w-full rounded-lg" />
        <Skeleton className="h-32 w-full rounded-lg" />
        <Skeleton className="h-32 w-full rounded-lg" />
      </div>
    ),
  }
);
