// TODO: Review this contract against the completed step forms.

import type { ProductVolume } from '@/types';
import type { Nullable } from '@/types/common';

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
  photos: {
    file: Nullable<File>;
    perspective: string;
    packageId: string;
  }[];
};

// Each step receives its form slice. onChange supplies a shallow partial update.
export type ProductStepProps<Values> = {
  values: Readonly<Values>;
  onChange: (patch: Partial<Values>) => void;
  disabled?: boolean;
};

export type RegistrationStepProps = ProductStepProps<
  Pick<ProductFormValues, 'fullName' | 'tnVedCode' | 'tnVedCode10' | 'gtin' | 'brand'>
>;

export type InfoStepProps = ProductStepProps<
  Pick<
    ProductFormValues,
    'country' | 'perfumeryType' | 'volume' | 'packageType' | 'packMaterial' | 'standardNumber'
  >
>;

export type PhotosStepProps = ProductStepProps<Pick<ProductFormValues, 'photos'>>;
