import { CourseDAL } from '@/app/server/course/dal';
import { requireSession } from '@/lib/session';
import { QueryParamsSchema } from '@/lib/validations';
import { DataRenderer } from '@/components/data-renderer';
import { NextPagination } from '@/components/ui/next-pagination';
import { queryFetch } from '@/lib/query/helper';
import CourseCard from '@/modules/home/courses/components/course-card';
import { EmptyCourseList } from '@/modules/home/courses/layout/empty';

export async function CourseList({
  searchParams,
}: Pick<RouteParams, 'searchParams'>) {
  const { page, pageSize, query, sort, filter } = await searchParams;

  const result = await queryFetch({
    promise: (async () => {
      const input = QueryParamsSchema.parse({
        page: page || 1,
        pageSize: pageSize || 10,
        query,
        sort,
        filter,
      });

      if (input.filter === 'unregistered') {
        const session = await requireSession();
        return CourseDAL.publicFindMany({ ...input, userId: session.user.id });
      }

      return CourseDAL.publicFindMany(input);
    })(),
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
