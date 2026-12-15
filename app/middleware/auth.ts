import { base } from '@/app/middleware';
import { auth } from '@/lib/auth';
import { getServerSession } from '@/lib/session';
import { ORPCError } from '@orpc/server';

export const authMiddleware = base.middleware(async ({ context, next }) => {
  const sessionData = context.request
    ? await auth.api.getSession({ headers: context.headers })
    : await getServerSession();

  if (!sessionData?.session || !sessionData?.user) {
    throw new ORPCError('UNAUTHORIZED');
  }

  return next({
    context: {
      session: sessionData.session,
      user: sessionData.user,
    },
  });
});

export const authorized = base.use(authMiddleware);
