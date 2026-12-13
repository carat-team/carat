import type { ProductListItem } from '@/types';
import { isAxiosError } from 'axios';
import { apiClient } from '../client';
import type { ProductRequestData, ProductResponse } from './types';

export const productsApi = {
  listProducts: async (signal: AbortSignal) => {
    const response = await apiClient.get<ProductListItem[]>('/api/products', { signal });
    return response.data;
  },

  getProduct: async (id: string, signal: AbortSignal) => {
    const response = await apiClient.get<ProductResponse>(
      `/api/products/${encodeURIComponent(id)}`,
      {
        signal,
      },
    );
    return response.data;
  },

  createProduct: async (productData: ProductRequestData) => {
    const response = await apiClient.post<ProductResponse>('/api/products', productData);
    return response.data;
  },

  updateProduct: async (id: string, productData: ProductRequestData) => {
    const response = await apiClient.patch<ProductResponse>(
      `/api/products/${encodeURIComponent(id)}`,
      productData,
    );
    return response.data;
  },
} as const;

export const productErrorMessage = (error: unknown, fallback: string) => {
  if (!isAxiosError<{ fields?: Record<string, string> }>(error)) return fallback;
  const fields = error.response?.data.fields;
  return fields ? Object.values(fields).join(' ') || fallback : fallback;
};
