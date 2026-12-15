import { describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';

const getServerSessionMock = vi.fn();

vi.mock('./lib/session', () => ({
  getServerSession: () => getServerSessionMock(),
}));

import { proxy } from './proxy';
import nextConfig from './next.config';

describe('auth proxy caching and redirects', () => {
  it('redirects unauthenticated requests to /courses with no-store Cache-Control', async () => {
    getServerSessionMock.mockResolvedValueOnce(null);

    const req = new NextRequest('https://example.com/courses');
    const res = await proxy(req);

    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toBe(
      'https://example.com/login?callbackURL=%2Fcourses'
    );
    expect(res.headers.get('cache-control')).toBe(
      'private, no-store, no-cache, must-revalidate'
    );
  });

  it('redirects authenticated requests away from /login with no-store Cache-Control', async () => {
    getServerSessionMock.mockResolvedValueOnce({
      session: { id: 'sess_1' },
      user: { id: 'user_1', role: 'user' },
    });

    const req = new NextRequest(
      'https://example.com/login?callbackURL=%2Fcourses'
    );
    const res = await proxy(req);

    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toBe('https://example.com/courses');
    expect(res.headers.get('cache-control')).toBe(
      'private, no-store, no-cache, must-revalidate'
    );
  });

  it('redirects non-admin requests from /admin with no-store Cache-Control', async () => {
    getServerSessionMock.mockResolvedValueOnce({
      session: { id: 'sess_1' },
      user: { id: 'user_1', role: 'user' },
    });

    const req = new NextRequest('https://example.com/admin');
    const res = await proxy(req);

    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toBe('https://example.com/');
    expect(res.headers.get('cache-control')).toBe(
      'private, no-store, no-cache, must-revalidate'
    );
  });

  it('allows authenticated requests to /courses through', async () => {
    getServerSessionMock.mockResolvedValueOnce({
      session: { id: 'sess_1' },
      user: { id: 'user_1', role: 'user' },
    });

    const req = new NextRequest('https://example.com/courses');
    const res = await proxy(req);

    expect(res.status).toBe(200);
    expect(res.headers.get('location')).toBeNull();
  });

  it('skips session lookup on public routes like /', async () => {
    getServerSessionMock.mockClear();

    const req = new NextRequest('https://example.com/');
    const res = await proxy(req);

    expect(res.status).toBe(200);
    expect(getServerSessionMock).not.toHaveBeenCalled();
  });
});

describe('next.config auth caching safety', () => {
  it('enables bounded client router caching for dynamic routes', () => {
    expect(nextConfig.experimental?.staleTimes?.dynamic).toBe(300);
  });

  it('does not apply public or CDN Cache-Control headers globally to all routes', async () => {
    const headerRules = (await nextConfig.headers?.()) ?? [];
    const globalRule = headerRules.find((rule) => rule.source === '/:path*');
    const cacheControlHeader = globalRule?.headers.find(
      (h) => h.key.toLowerCase() === 'cache-control'
    );

    expect(cacheControlHeader).toBeUndefined();
  });

  it('applies private no-store Cache-Control to auth API routes', async () => {
    const headerRules = (await nextConfig.headers?.()) ?? [];
    const authApiRule = headerRules.find(
      (item) => item.source === '/api/auth/:path*'
    );
    const cacheControl = authApiRule?.headers.find(
      (h) => h.key.toLowerCase() === 'cache-control'
    );
    expect(cacheControl?.value).toBe(
      'private, no-store, no-cache, must-revalidate'
    );
  });
});
