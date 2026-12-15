import { base } from '@/app/middleware';
import { authorized, freshAuthorized } from '@/app/middleware/auth';
import { User } from '@/lib/auth';
import { ORPCError } from '@orpc/server';

const requireAdminRole = base
  .$context<{ user: User }>()
  .middleware(async ({ context, next }) => {
    if (context.user.role !== 'admin') {
      throw new ORPCError('FORBIDDEN', {
        message: 'Admin access required',
      });
    }

    return next();
  });

export const admin = freshAuthorized.use(requireAdminRole);
export const adminRead = authorized.use(requireAdminRole);
