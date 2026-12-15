import { createAuthClient } from 'better-auth/react';
import {
  emailOTPClient,
  usernameClient,
  adminClient,
} from 'better-auth/client/plugins';

export const authClient = createAuthClient({
  baseURL: process.env.BETTER_AUTH_URL,
  fetchOptions: {
    onError: async (context) => {
      const { response } = context;
      if (response.status === 429) {
        const retryAfter = response.headers.get('X-Retry-After');
        console.log(`Rate limit exceeded. Retry after ${retryAfter} seconds`);
      }
    },
  },
  plugins: [usernameClient(), emailOTPClient(), adminClient()],
});
