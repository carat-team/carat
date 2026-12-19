import type { CardStatus, ProductVolumeUnit } from '@/types';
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

export type ProductPhotoResponse = {
  id: string;
  perspective: string;
  packageId: Nullable<string>;
};

export type ProductStatusChange = {
  id: string;
  productId: string;
  fromStatus: Nullable<CardStatus>;
  toStatus: CardStatus;
  submissionId: Nullable<string>;
  actorId: Nullable<string>;
  comment: Nullable<string>;
  createdAt: string;
};

export type ProductResponse = {
  status: CardStatus;
  moderationId: Nullable<string>;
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
  product: { attributes: Partial<ProductAttributes>; photos: { id: string }[] };
  results: CheckResult[];
  resultsByField: Record<string, CheckResult[]>;
}
