import { createArcjetSecurityMiddleware } from './standard';

export const heavyWriteSecurityMiddleware = createArcjetSecurityMiddleware({
  interval: '1m',
  max: 5,
  message: 'Too many requests. Please try again later.',
});
