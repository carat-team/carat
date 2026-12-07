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

export type ProductResponse = { id: string; attributes: Partial<ProductAttributes> };
