import axios from 'axios';
import { authSession } from './authSession';

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL,
});

apiClient.interceptors.request.use(async (config) => {
  const token = await authSession.accessToken();
  if (token) config.headers.set('Authorization', `Bearer ${token}`);
  return config;
});

apiClient.interceptors.response.use(undefined, (error: unknown) => {
  if (axios.isAxiosError(error) && error.response?.status === 401) {
    authSession.clearIfCurrent(error.config?.headers.get('Authorization'));
  }
  return Promise.reject(error);
});
