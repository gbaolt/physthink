import {
  NavigationMenu,
  NavigationMenuItem,
  NavigationMenuList,
} from '@/components/ui/navigation-menu';
import Link from 'next/link';

export const DesktopNav = ({
  isAuthenticated = false,
}: {
  isAuthenticated?: boolean;
}) => {
  const protectedPrefetch = isAuthenticated ? undefined : false;

  return (
    <NavigationMenu className="hidden md:flex">
      <NavigationMenuList className="gap-2">
        <NavigationMenuItem
          className="hover:bg-muted rounded-md px-2 py-1.5"
          asChild
        >
          <Link href="/">Home</Link>
        </NavigationMenuItem>
        <NavigationMenuItem
          className="hover:bg-muted rounded-md px-2 py-1.5"
          asChild
        >
          <Link href="/courses" prefetch={protectedPrefetch}>
            Courses
          </Link>
        </NavigationMenuItem>
        <NavigationMenuItem
          className="hover:bg-muted rounded-md px-2 py-1.5"
          asChild
        >
          <Link href="/dashboard" prefetch={protectedPrefetch}>
            Dashboard
          </Link>
        </NavigationMenuItem>
      </NavigationMenuList>
    </NavigationMenu>
  );
};
