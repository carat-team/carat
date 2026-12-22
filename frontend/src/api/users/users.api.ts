import { apiClient } from '../client';
import type { CurrentUser } from './types';

export const usersApi = {
  getCurrentUser: async (signal: AbortSignal) => {
    const response = await apiClient.get<CurrentUser>('/api/users/me', { signal });
    return response.data;
  },
} as const;
