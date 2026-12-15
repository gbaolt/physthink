import { describe, expect, it, vi } from 'vitest';

vi.mock('server-only', () => ({}));

const { CourseEnrollmentStatusSchema, CoursePreviewSchema } =
  await import('./dto');
const { ChapterSchema } = await import('../chapter/dto');
const { PublicLessonSchema } = await import('../lesson/dto');

const lesson = {
  id: 'lesson-1',
  title: 'Newton’s first law',
  position: 1,
  content: '# Inertia',
  thumbnail: '/inertia.png',
  video: '/inertia.mp4',
};

describe('course outlines and lesson bodies', () => {
  it('strips lesson bodies and enrollment status from public course previews', () => {
    const preview = CoursePreviewSchema.parse({
      id: 'course-1',
      title: 'Mechanics',
      description: 'An introduction to motion',
      thumbnail: '/mechanics.png',
      level: 'Beginner',
      duration: 2,
      slug: 'mechanics',
      category: 'Physics',
      readme: '# Mechanics',
      isEnrolled: true,
      chapters: [{ id: 'chapter-1', title: 'Motion', lessons: [lesson] }],
    });

    expect(preview).not.toHaveProperty('isEnrolled');
    expect(preview.chapters[0].lessons).toEqual([
      { id: lesson.id, title: lesson.title },
    ]);
  });

  it('keeps lesson ordering but strips bodies from admin chapter outlines', () => {
    const chapter = ChapterSchema.parse({
      id: 'chapter-1',
      title: 'Motion',
      position: 1,
      lessons: [lesson],
    });

    expect(chapter.lessons).toEqual([
      { id: lesson.id, title: lesson.title, position: lesson.position },
    ]);
  });

  it('validates full single-lesson payloads with their chapter title', () => {
    const payload = { ...lesson, chapterTitle: 'Motion' };
    expect(PublicLessonSchema.parse(payload)).toEqual(payload);
    expect(PublicLessonSchema.safeParse(lesson).success).toBe(false);
  });

  it('allows lessons without optional media or content', () => {
    const payload = {
      ...lesson,
      content: null,
      thumbnail: null,
      video: null,
      chapterTitle: 'Motion',
    };

    expect(PublicLessonSchema.parse(payload)).toEqual(payload);
    expect(
      PublicLessonSchema.safeParse({ ...payload, content: 123 }).success
    ).toBe(false);
  });

  it('requires an explicit enrollment status in the separate response', () => {
    expect(CourseEnrollmentStatusSchema.parse({ isEnrolled: false })).toEqual({
      isEnrolled: false,
    });
    expect(CourseEnrollmentStatusSchema.safeParse({}).success).toBe(false);
  });
});
