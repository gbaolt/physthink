import 'server-only';

import { cacheLife, cacheTag } from 'next/cache';
import { prisma } from '@/lib/prisma';
import { Course, UpdateCourseDTO } from './dto';
import { getPagination } from '../utils';
import { Prisma } from '@/generated/prisma/client';

type CourseSort = 'newest' | 'oldest' | 'popular';
type CourseFilter = 'beginner' | 'intermediate' | 'advanced' | 'unregistered';
type AdminCourseFilter = 'draft' | 'published' | 'archived' | CourseFilter;
export class CourseDAL {
  static async create(data: Course, userId: string) {
    return prisma.$transaction(async (tx) => {
      const course = await tx.course.create({
        data: { ...data, userId },
      });

      return course;
    });
  }

  static async findMany(params: QueryParams) {
    return cachedFindMany(params);
  }

  static async publicFindMany(params: QueryParams & { userId?: string }) {
    return cachedPublicFindMany(params);
  }

  static async findById(id: string) {
    return cachedFindById(id);
  }

  static async findBySlug(slug: string, userId?: string) {
    return cachedFindBySlug(slug, userId);
  }

  static async findSlug(id: string) {
    const course = await prisma.course.findUnique({
      where: { id },
      select: { slug: true },
    });

    return course;
  }

  static async update(id: string, data: UpdateCourseDTO) {
    return prisma.$transaction(async (tx) => {
      const course = await tx.course.update({
        where: { id },
        data,
      });

      return course;
    });
  }

  static async delete(id: string) {
    return prisma.$transaction(async (tx) => {
      await tx.course.delete({
        where: { id },
      });
    });
  }

  static async enroll(courseId: string, userId: string) {
    return prisma.enrollment.create({
      data: { courseId, userId },
    });
  }

  static async listEnrolled(userId: string, params: QueryParams) {
    return cachedListEnrolled(userId, params);
  }
}

const courseSelect = {
  id: true,
  title: true,
  description: true,
  thumbnail: true,
  level: true,
  duration: true,
  slug: true,
};

const chapterSelect = { id: true, title: true };

const lessonSelect = {
  id: true,
  title: true,
  content: true,
  thumbnail: true,
  video: true,
};

function getSortCriteria(
  sort?: CourseSort
): Prisma.CourseOrderByWithRelationInput {
  switch (sort) {
    case 'oldest':
      return { createdAt: 'asc' };
    case 'newest':
      return { createdAt: 'desc' };
    case 'popular':
      return { enrollments: { _count: 'desc' } };
    default:
      return { createdAt: 'desc' };
  }
}

function getAdminCourseFilter(
  filter?: AdminCourseFilter
): Prisma.CourseWhereInput | undefined {
  switch (filter) {
    case 'draft':
      return { status: 'Draft' };
    case 'published':
      return { status: 'Published' };
    case 'archived':
      return { status: 'Archived' };
    case 'beginner':
      return { level: 'Beginner' };
    case 'intermediate':
      return { level: 'Intermediate' };
    case 'advanced':
      return { level: 'Advanced' };
    default:
      return undefined;
  }
}

function getPublicCourseFilter(
  filter?: CourseFilter,
  userId?: string
): Prisma.CourseWhereInput | undefined {
  switch (filter) {
    case 'beginner':
      return { level: 'Beginner' };
    case 'intermediate':
      return { level: 'Intermediate' };
    case 'advanced':
      return { level: 'Advanced' };
    case 'unregistered':
      return userId ? { enrollments: { none: { userId } } } : undefined;
    default:
      return undefined;
  }
}

async function cachedFindMany(params: QueryParams) {
  'use cache';
  cacheLife('minutes');
  cacheTag('courses');

  const { page, pageSize, query, filter, sort } = params;
  const { offset, limit } = getPagination({ page, pageSize });

  const where: Prisma.CourseWhereInput = {
    ...getAdminCourseFilter(filter as AdminCourseFilter),
  };

  if (query) {
    where.OR = [
      {
        title: {
          contains: query,
          mode: 'insensitive',
        },
      },
      {
        description: {
          contains: query,
          mode: 'insensitive',
        },
      },
    ];
  }

  const [courses, totalCourses] = await Promise.all([
    prisma.course.findMany({
      where,
      orderBy: getSortCriteria(sort as CourseSort),
      select: { ...courseSelect, status: true },
      skip: offset,
      take: limit,
    }),
    prisma.course.count({ where }),
  ]);

  return { courses, totalCourses };
}

async function cachedPublicFindMany(params: QueryParams & { userId?: string }) {
  'use cache';
  cacheLife('minutes');
  cacheTag('courses');
  if (params.userId && params.filter === 'unregistered') {
    cacheTag(`enrolled-courses:${params.userId}`);
  }

  const { page, pageSize, query, filter, sort, userId } = params;
  const { offset, limit } = getPagination({ page, pageSize });

  const where: Prisma.CourseWhereInput = {
    ...getPublicCourseFilter(filter as CourseFilter, userId),
    status: 'Published',
  };

  if (query) {
    where.OR = [
      {
        title: {
          contains: query,
          mode: 'insensitive',
        },
      },
      {
        description: {
          contains: query,
          mode: 'insensitive',
        },
      },
    ];
  }

  const [courses, totalCourses] = await Promise.all([
    prisma.course.findMany({
      where,
      orderBy: getSortCriteria(sort as CourseSort),
      select: { ...courseSelect, category: true },
      skip: offset,
      take: limit,
    }),
    prisma.course.count({ where }),
  ]);

  return { courses, totalCourses };
}

async function cachedFindById(id: string) {
  'use cache';
  cacheLife('minutes');
  cacheTag('courses', `course:${id}`);

  const course = await prisma.course.findUnique({
    where: { id },
    select: {
      ...courseSelect,
      status: true,
      readme: true,
      category: true,
      chapters: {
        orderBy: { position: 'asc' },
        select: {
          ...chapterSelect,
          position: true,
          lessons: {
            orderBy: { position: 'asc' },
            select: { ...lessonSelect, position: true },
          },
        },
      },
    },
  });

  return course;
}

async function cachedFindBySlug(slug: string, userId?: string) {
  'use cache';
  cacheLife('minutes');
  cacheTag('courses');
  if (userId) {
    cacheTag(`enrolled-courses:${userId}`);
  }

  const course = await prisma.course.findUnique({
    where: { slug },
    select: {
      ...courseSelect,
      readme: true,
      category: true,
      chapters: {
        orderBy: { position: 'asc' },
        select: {
          ...chapterSelect,
          lessons: {
            orderBy: { position: 'asc' },
            select: lessonSelect,
          },
        },
      },
      ...(userId
        ? {
            enrollments: {
              where: { userId },
              select: { id: true },
            },
          }
        : {}),
    },
  });

  if (!course) return null;

  cacheTag(`course:${course.id}`);

  const { enrollments, ...rest } = course;

  return {
    ...rest,
    isEnrolled: userId ? (enrollments?.length ?? 0) > 0 : false,
  };
}

async function cachedListEnrolled(userId: string, params: QueryParams) {
  'use cache';
  cacheLife('minutes');
  cacheTag('courses', `enrolled-courses:${userId}`);

  const { page, pageSize, query, filter, sort } = params;
  const { offset, limit } = getPagination({ page, pageSize });

  const where: Prisma.CourseWhereInput = {
    ...getPublicCourseFilter(filter as CourseFilter, userId),
    enrollments: {
      some: { userId },
    },
  };

  if (query) {
    where.OR = [
      {
        title: {
          contains: query,
          mode: 'insensitive',
        },
      },
      {
        description: {
          contains: query,
          mode: 'insensitive',
        },
      },
    ];
  }

  const [courses, totalCourses] = await Promise.all([
    prisma.course.findMany({
      where,
      orderBy: getSortCriteria(sort as CourseSort),
      select: { ...courseSelect, category: true },
      skip: offset,
      take: limit,
    }),
    prisma.course.count({ where }),
  ]);

  return { courses, totalCourses };
}
