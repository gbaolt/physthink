import { createArcjetSecurityMiddleware } from './standard';

export const writeSecurityMiddleware = createArcjetSecurityMiddleware({
  interval: '1m',
  max: 40,
  message: 'Too many requests. Spam is not allowed.',
});
