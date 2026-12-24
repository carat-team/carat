import type { ProductVolume } from '@/types';
import type { Nullable } from '@/types/common';

export type ProductFormPhoto = {
  file: Nullable<File>;
  perspective: string;
  packageId: string;
  stored?: { productId: string; id: string };
};

// UI form values. An empty volume input is represented by null.
export type ProductFormValues = {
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
  photos: ProductFormPhoto[];
};
