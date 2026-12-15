import { CourseDAL } from '@/app/server/course/dal';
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
  const input = parseSearchQueryParams(await searchParams, 10);
  const publicCourseInput =
    input.filter === 'unregistered'
      ? { ...input, userId: (await requireSession()).user.id }
      : input;

  const result = await queryFetch({
    promise: CourseDAL.publicFindMany(publicCourseInput),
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
        page={input.page}
        pageSize={input.pageSize}
        totalCount={totalCourses}
        className="py-10"
      />
    </>
  );
}
