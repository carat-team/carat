import type { ProductAttributes, ProductPhotoResponse } from '@/api/products';
import type { ProductFormPhoto, ProductFormValues } from './types';

export const photoToForm = (productId: string, photo: ProductPhotoResponse): ProductFormPhoto => ({
  file: null,
  perspective: photo.perspective,
  packageId: photo.packageId ?? '',
  stored: { productId, id: photo.id },
});

export const attributesToForm = (
  attributes: Partial<ProductAttributes>,
  photos: ProductFormPhoto[] = [],
): ProductFormValues => ({
  fullName: attributes.fullName ?? '',
  tnVedCode: attributes.tnVedCode ?? '3303',
  tnVedCode10: attributes.tnVedCode10 ?? '',
  gtin: attributes.gtin ?? '',
  brand: attributes.brand ?? '',
  country: attributes.country ?? [],
  perfumeryType: attributes.perfumeryType ?? '',
  volume: attributes.volume ?? { value: null, unit: 'мл' },
  packageType: attributes.packageType ?? '',
  packMaterial: attributes.packMaterial ?? '',
  standardNumber: attributes.standardNumber ?? [],
  photos,
});

export const formToAttributes = ({
  fullName,
  tnVedCode,
  tnVedCode10,
  gtin,
  brand,
  country,
  perfumeryType,
  volume,
  packageType,
  packMaterial,
  standardNumber,
}: ProductFormValues) => ({
  fullName: fullName.trim() || null,
  tnVedCode: tnVedCode || '3303',
  tnVedCode10: tnVedCode10 || null,
  gtin: gtin.trim() || null,
  brand: brand.trim() || null,
  country: country.length ? country : null,
  perfumeryType: perfumeryType || null,
  volume: volume.value === null ? null : { value: volume.value, unit: volume.unit },
  packageType: packageType || null,
  packMaterial: packMaterial || null,
  standardNumber: standardNumber.length ? standardNumber : null,
});
