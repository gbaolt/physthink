import { queryPublicCourses } from '@/app/server/course/queries';
import { parseSearchQueryParams } from '@/app/server/utils';
import { requireSession } from '@/lib/session';
import { DataRenderer } from '@/components/data-renderer';
import { NextPagination } from '@/components/ui/next-pagination';
import { queryFetch } from '@/lib/query/helper';
import CourseCard from '@/modules/home/courses/components/course-card';
import { EmptyCourseList } from '@/modules/home/courses/layout/empty';

export async function CourseList({
  searchParams,
}: Pick<RouteParams, 'searchParams'>) {
  const rawParams = await searchParams;
  const input = parseSearchQueryParams(rawParams, 10);
  const { page, pageSize } = rawParams;

  const userId =
    input.filter === 'unregistered' ? (await requireSession()).user.id : null;

  const result = await queryFetch({
    promise: queryPublicCourses(input, async () => {
      if (!userId) throw new Error('Unauthorized');
      return userId;
    }),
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
        renderEmpty={() => <EmptyCourseList />}
        render={(courses) => (
          <div className="grid grid-cols-1 gap-6 max-sm:pt-24 md:grid-cols-2 xl:grid-cols-3">
            {courses.map((course) => (
              <CourseCard key={course.id} data={course} />
            ))}
          </div>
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
