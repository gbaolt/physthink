import 'server-only';

import { cacheLife, cacheTag } from 'next/cache';
import { prisma } from '@/lib/prisma';
import { LessonConfigDTO, LessonOrderDTO } from './dto';

const lessonSelect = {
  id: true,
  title: true,
  content: true,
  thumbnail: true,
  video: true,
  position: true,
};

async function cachedFindById(id: string) {
  'use cache';
  cacheLife('minutes');
  cacheTag(`lesson:${id}`);

  return prisma.lesson.findUnique({
    where: { id },
    select: lessonSelect,
  });
}

export class LessonDAL {

  static async create(title: string, chapterId: string) {
    return prisma.$transaction(async (tx) => {
      const maxPos = await tx.lesson.findFirst({
        where: {
          chapterId,
        },
        select: {
          position: true,
        },
        orderBy: { position: 'desc' },
      });

      const lesson = await tx.lesson.create({
        data: { title, chapterId, position: (maxPos?.position ?? 0) + 1 },
        select: {
          id: true,
          title: true,
          chapterId: true,
          position: true,
        },
      });

      return lesson;
    });
  }

  static async update(id: string, data: LessonConfigDTO) {
    return prisma.$transaction(async (tx) => {
      const lesson = await tx.lesson.update({
        where: { id },
        data,
      });

      return lesson;
    });
  }

  static async findById(id: string) {
    return cachedFindById(id);
  }

  static async updateTitle(id: string, title: string) {
    return prisma.$transaction(async (tx) => {
      return tx.lesson.update({
        where: { id },
        data: { title },
      });
    });
  }

  static async delete(id: string, chapterId: string) {
    return prisma.$transaction(async (tx) => {
      await tx.lesson.delete({ where: { id } });

      const remaining = await tx.lesson.findMany({
        where: { chapterId },
        orderBy: { position: 'asc' },
        select: { id: true },
      });

      await Promise.all(
        remaining.map((lesson, index) =>
          tx.lesson.update({
            where: { id: lesson.id },
            data: { position: index },
          })
        )
      );
    });
  }

  static async updatePosition(lessons: LessonOrderDTO[], chapterId: string) {
    const updates = lessons.map((lesson) =>
      prisma.lesson.update({
        where: { id: lesson.id, chapterId },
        data: { position: lesson.position },
      })
    );

    return await prisma.$transaction(updates);
  }
}
