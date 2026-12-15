import arcjet, {
  detectBot,
  publicArcjet,
  shield,
  slidingWindow,
} from '@/lib/arcjet';
import { base } from '@/app/middleware';
import { User } from '@/lib/auth';

const shieldRule = shield({ mode: 'LIVE' });
const botRule = detectBot({
  mode: 'LIVE',
  allow: ['CATEGORY:SEARCH_ENGINE', 'CATEGORY:PREVIEW', 'CATEGORY:MONITOR'],
});

interface RateLimitOptions {
  interval: string;
  max: number;
  message: string;
}

export function createArcjetSecurityMiddleware(rateLimit?: RateLimitOptions) {
  const withStandardRules = (client: typeof arcjet) => {
    const baseClient = client.withRule(shieldRule).withRule(botRule);
    return rateLimit
      ? baseClient.withRule(
          slidingWindow({
            mode: 'LIVE',
            interval: rateLimit.interval,
            max: rateLimit.max,
          })
        )
      : baseClient;
  };

  const authClient = withStandardRules(arcjet);
  const publicClient = withStandardRules(publicArcjet);

  return base
    .$context<{ request?: Request; user?: User }>()
    .middleware(async ({ context, next, errors }) => {
      if (!context.request) {
        return next();
      }

      const client = context.user ? authClient : publicClient;
      const decision = await client.protect(context.request, {
        userId: context.user?.id ?? '',
      });

      if (decision.isDenied()) {
        if (decision.reason.isRateLimit()) {
          throw errors.RATE_LIMITED({
            message:
              rateLimit?.message ?? 'Too many requests. Please try again later.',
          });
        }

        if (decision.reason.isBot()) {
          throw errors.FORBIDDEN({
            message: 'Automated traffic blocked.',
          });
        }

        if (decision.reason.isShield()) {
          throw errors.FORBIDDEN({
            message: 'Request blocked by security policy.',
          });
        }

        throw errors.FORBIDDEN({
          message: 'Request blocked!',
        });
      }

      return next();
    });
}

export const standardSecurityMiddleware = createArcjetSecurityMiddleware();
