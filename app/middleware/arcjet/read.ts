import { createArcjetSecurityMiddleware } from './standard';

export const readSecurityMiddleware = createArcjetSecurityMiddleware({
  interval: '1m',
  max: 180,
  message: 'Too many requests. Please try again later.',
});
