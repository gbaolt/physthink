import { CourseDAL } from '@/app/server/course/dal';
import { parseSearchQueryParams } from '@/app/server/utils';
import { requireAdminSession } from '@/lib/session';
import { EMPTY_COURSE } from '@/common/constants/states';
import { DataRenderer } from '@/components/data-renderer';
import { NextPagination } from '@/components/ui/next-pagination';
import { queryFetch } from '@/lib/query/helper';
import CourseCard from '@/modules/admin/course/components/course-card';
import { GridLayout } from '@/modules/admin/course/layout/grid-layout';

export async function CourseList({
  searchParams,
}: Pick<RouteParams, 'searchParams'>) {
  await requireAdminSession();
  const rawParams = await searchParams;
  const input = parseSearchQueryParams(rawParams, 6);
  const { page, pageSize } = rawParams;

  const result = await queryFetch({
    promise: CourseDAL.findMany(input),
    fallbackMessage: 'Failed to get courses',
  });

  const { courses, totalCourses } = result.success
    ? result.data
    : { courses: [], totalCourses: 0 };

  return (
    <>
      <DataRenderer
        data={courses}
        success={result.success}
        error={result.error}
        empty={EMPTY_COURSE}
        render={(courses) => (
          <GridLayout>
            {courses.map((course) => (
              <CourseCard key={course.id} data={course} />
            ))}
          </GridLayout>
        )}
      />
      <NextPagination
        page={page}
        pageSize={pageSize}
        totalCount={totalCourses}
        className="py-10"
      />
    </>
  );
}
