import 'server-only';

import { CourseDAL } from './dal';

export async function queryPublicCourses(
  input: QueryParams,
  resolveUserId: () => Promise<string>
) {
  if (input.filter === 'unregistered') {
    const userId = await resolveUserId();
    return CourseDAL.publicFindMany({ ...input, userId });
  }

  return CourseDAL.publicFindMany(input);
}
