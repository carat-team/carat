import type { ProductVolumeUnit } from '@/types';
import type { Nullable } from '@/types/common';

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

type ProductChanges = { [Key in keyof ProductAttributes]?: Nullable<ProductAttributes[Key]> };
export type ProductRequestData = { attributes: ProductChanges };

export type ProductResponse = { id: string; attributes: Partial<ProductAttributes> };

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
  product: { attributes: Partial<ProductAttributes>; photos: { id: string }[] };
  results: CheckResult[];
  resultsByField: Record<string, CheckResult[]>;
}
