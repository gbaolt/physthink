'use client';

import { ArrowRight, CircleCheckBig } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Loader } from '@/components/ui/loader';
import { useEnrollCourse } from '@/queries/course';

interface EnrollButtonProps {
  courseId: string;
  isEnrolled: boolean;
}

export const EnrollButton = ({ courseId, isEnrolled }: EnrollButtonProps) => {
  const { mutate: enroll, isPending } = useEnrollCourse();

  return (
    <Button
      size="lg"
      className="group/btn w-full gap-2 text-base"
      disabled={isPending || isEnrolled}
      onClick={() => {
        if (!isEnrolled) enroll({ courseId });
      }}
    >
      {isPending ? (
        <>
          <Loader /> Enrolling...
        </>
      ) : isEnrolled ? (
        <>
          <CircleCheckBig /> Already enrolled
        </>
      ) : (
        <>
          Enroll Course
          <ArrowRight className="transition-transform group-hover/btn:translate-x-1.5" />
        </>
      )}
    </Button>
  );
};
