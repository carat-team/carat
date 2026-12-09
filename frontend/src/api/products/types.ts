import type { ProductVolumeUnit } from '@/types';

export type ProductAttributes = {
  fullName: string;
  tnVedCode: string;
  tnVedCode10: string;
  gtin: string;
  brand: string;
  country: string[];
  perfumeryType: string;
  volume: { value: number; unit: ProductVolumeUnit };
  packageType: string;
  packMaterial: string;
  standardNumber: string[];
};

type ProductChanges = { [Key in keyof ProductAttributes]?: ProductAttributes[Key] | null };
export type ProductRequestData = { attributes: ProductChanges };

export type ProductPhotoResponse = {
  id: string;
  url: string;
  perspective: string;
  packageId: string | null;
};

export type ProductResponse = {
  id: string;
  attributes: Partial<ProductAttributes>;
  photos: ProductPhotoResponse[];
};

export type CheckStatus = 'PASS' | 'WARNING' | 'REVIEW' | 'NOT_CHECKED' | 'ERROR';

export interface CheckResult {
  check_id: string;
  status: CheckStatus;
  reason_code: string;
  explanation: string;
  field_refs: string[];
  algorithm_version: number;
}

export interface CheckRun {
  id: string;
  checkedAt: string;
  product: { attributes: Partial<ProductAttributes>; photos: Pick<ProductPhotoResponse, 'id'>[] };
  results: CheckResult[];
  resultsByField: Record<string, CheckResult[]>;
}
