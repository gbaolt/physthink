import { base } from '@/app/middleware';
import { auth } from '@/lib/auth';
import { getServerSession } from '@/lib/session';
import { ORPCError } from '@orpc/server';

function createAdminMiddleware(disableCookieCache: boolean) {
  return base.middleware(async ({ context, next }) => {
    const sessionData =
      !disableCookieCache && !context.request
        ? await getServerSession()
        : await auth.api.getSession({
            headers: context.headers,
            ...(disableCookieCache
              ? { query: { disableCookieCache: true } }
              : {}),
          });

    if (!sessionData?.session || !sessionData?.user) {
      throw new ORPCError('UNAUTHORIZED');
    }

    if (sessionData.user.role !== 'admin') {
      throw new ORPCError('FORBIDDEN', {
        message: 'Admin access required',
      });
    }

    return next({
      context: {
        session: sessionData.session,
        user: sessionData.user,
      },
    });
  });
}

export const adminMiddleware = createAdminMiddleware(true);
export const adminReadMiddleware = createAdminMiddleware(false);

export const admin = base.use(adminMiddleware);
export const adminRead = base.use(adminReadMiddleware);
