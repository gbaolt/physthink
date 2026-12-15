import { base } from '@/app/middleware';
import { auth } from '@/lib/auth';
import { getServerSession } from '@/lib/session';
import { ORPCError } from '@orpc/server';

type SessionContext = {
  headers: Headers;
  request?: Request;
};

export function getContextSession(
  context: SessionContext,
  options?: { disableCookieCache?: boolean }
) {
  const disableCookieCache = options?.disableCookieCache ?? false;
  if (!disableCookieCache && !context.request) {
    return getServerSession();
  }

  return auth.api.getSession({
    headers: context.headers,
    ...(disableCookieCache ? { query: { disableCookieCache: true } } : {}),
  });
}

export function createAuthMiddleware(options?: {
  disableCookieCache?: boolean;
}) {
  return base.middleware(async ({ context, next }) => {
    const sessionData = await getContextSession(context, options);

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
}

export const authMiddleware = createAuthMiddleware();
export const authorized = base.use(authMiddleware);
export const freshAuthorized = base.use(
  createAuthMiddleware({ disableCookieCache: true })
);
