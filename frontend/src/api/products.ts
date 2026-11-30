import type { ProductListItem, ProductVolume } from '@/types';
import { isAxiosError } from 'axios';
import { apiClient } from './client';

export type ProductAttributes = {
  fullName: string;
  tnVedCode: string;
  tnVedCode10: string;
  gtin: string;
  brand: string;
  country: string[];
  perfumeryType: string;
  volume: ProductVolume;
  packageType: string;
  packMaterial: string;
  standardNumber: string[];
};

type ProductChanges = { [Key in keyof ProductAttributes]?: ProductAttributes[Key] | null };
type ProductResponse = { id: string; attributes: Partial<ProductAttributes> };

export const listProducts = async (signal: AbortSignal) =>
  (await apiClient.get<ProductListItem[]>('/api/products', { signal })).data;

export const getProduct = async (id: string, signal: AbortSignal) =>
  (await apiClient.get<ProductResponse>(`/api/products/${encodeURIComponent(id)}`, { signal }))
    .data;

export const saveProduct = async (id: string | undefined, attributes: ProductChanges) => {
  const body = { attributes };
  const response = id
    ? await apiClient.patch<ProductResponse>(`/api/products/${encodeURIComponent(id)}`, body)
    : await apiClient.post<ProductResponse>('/api/products', body);
  return response.data;
};

export const productErrorMessage = (error: unknown, fallback: string) => {
  if (!isAxiosError<{ fields?: Record<string, string> }>(error)) return fallback;
  const fields = error.response?.data.fields;
  return fields ? Object.values(fields).join(' ') || fallback : fallback;
};
