import { orpc } from '@/lib/orpc';
import { getQueryClient } from '@/lib/query/hydration';
import { ORPCError } from '@orpc/client';
import { notFound } from 'next/navigation';
import { MediaVideo } from '@/components/media-uploader/media-video';
import Image from 'next/image';
import { MarkdownPreview } from '@/components/editor/markdown/preview';
import { Card } from '@/components/ui/card';
import { AspectRatio } from '@/components/ui/aspect-ratio';

export default async function LessonPage({
  params,
}: {
  params: Promise<{ slug: string; lessonId: string }>;
}) {
  const { slug, lessonId } = await params;
  const currentLesson = await getQueryClient()
    .fetchQuery(
      orpc.lesson.getPublic.queryOptions({ input: { slug, lessonId } })
    )
    .catch((error: unknown) => {
      if (error instanceof ORPCError && error.code === 'NOT_FOUND') {
        return notFound();
      }
      throw error;
    });

  const { title, content, thumbnail, video, chapterTitle } = currentLesson;

  return (
    <div className="flex w-full flex-col gap-8 pb-6">
      <div className="w-full">
        <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
        <p className="text-muted-foreground mt-2 text-sm">
          Chapter: {chapterTitle}
        </p>
      </div>

      {video ? (
        <AspectRatio ratio={16 / 9} className="overflow-hidden">
          <MediaVideo src={video} poster={thumbnail ?? undefined} />
        </AspectRatio>
      ) : thumbnail ? (
        <AspectRatio
          ratio={16 / 9}
          className="relative overflow-hidden rounded-xl border shadow-lg"
        >
          <Image
            src={thumbnail}
            alt={`${title} thumbnail`}
            fill
            className="object-cover"
            priority
          />
        </AspectRatio>
      ) : null}

      {content && (
        <Card className="p-6 shadow-sm">
          <MarkdownPreview content={content} />
        </Card>
      )}
    </div>
  );
}
