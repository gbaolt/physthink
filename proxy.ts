import { NextRequest, NextResponse } from 'next/server';
import { getServerSession } from './lib/session';

const NO_STORE_CACHE_CONTROL = 'private, no-store, no-cache, must-revalidate';

function redirectNoStore(url: URL) {
  const response = NextResponse.redirect(url);
  response.headers.set('Cache-Control', NO_STORE_CACHE_CONTROL);
  return response;
}

export async function proxy(request: NextRequest) {
  const pathname = request.nextUrl.pathname;

  // Protected routes - require authentication
  const protectedRoutes = ['/courses', '/dashboard', '/admin'];
  const isProtectedRoute = protectedRoutes.some((route) =>
    pathname.startsWith(route)
  );

  // Auth routes - redirect to home if already logged in
  const authRoutes = ['/login'];
  const isAuthRoute = authRoutes.some((route) => pathname.startsWith(route));

  if (!isProtectedRoute && !isAuthRoute) {
    return NextResponse.next();
  }

  const sessionData = await getServerSession();
  const session = sessionData?.session;
  const user = sessionData?.user;

  const adminRoutes = ['/admin'];
  const isAdminRoute = adminRoutes.some((route) => pathname.startsWith(route));

  // Redirect unauthenticated users from protected routes to login
  if (isProtectedRoute && !session) {
    const url = new URL('/login', request.url);
    url.searchParams.set('callbackURL', pathname);
    return redirectNoStore(url);
  }

  // Redirect logged-in users away from auth pages
  if (isAuthRoute && session) {
    const callbackURL = request.nextUrl.searchParams.get('callbackURL');
    const redirectUrl =
      callbackURL &&
      callbackURL.startsWith('/') &&
      !callbackURL.startsWith('//')
        ? callbackURL
        : '/';
    return redirectNoStore(new URL(redirectUrl, request.url));
  }

  // Redirect non-admin users away from admin routes
  if (isAdminRoute && user?.role !== 'admin') {
    return redirectNoStore(new URL('/', request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ['/((?!api|rpc|_next/static|_next/image|favicon.ico).*)'],
};
