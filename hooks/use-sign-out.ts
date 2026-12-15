import { useRouter } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { authClient } from '@/lib/auth-client';
import { toast } from 'sonner';

export function useSignOut() {
  const router = useRouter();
  const queryClient = useQueryClient();

  async function handleSignOut() {
    const { error } = await authClient.signOut();

    if (error) {
      toast.error(error.message || 'Something went wrong');
    } else {
      queryClient.clear();
      toast.success('Logged out successfully');
      router.push('/');
      router.refresh();
    }
  }

  return handleSignOut;
}
