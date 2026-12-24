import { productsApi } from '@/api/products';
import type { UseFormSetValue } from 'react-hook-form';
import { photoToForm } from './attributes';
import type { ProductFormValues } from './types';

export const savePhotos = async (
  productId: string,
  photos: ProductFormValues['photos'],
  knownPhotoIds: Set<string>,
  setValue: UseFormSetValue<ProductFormValues>,
) => {
  // Only remove photos seen in this form, never additions from a concurrent edit.
  const retainedIds = new Set(photos.map((photo) => photo.stored?.id));
  const removedIds = [...knownPhotoIds].filter((id) => !retainedIds.has(id));
  let changed = false;
  for (const [index, photo] of photos.entries()) {
    if (photo.stored || !photo.file) continue;
    const added = await productsApi.uploadPhoto(
      productId,
      photo.file,
      photo.perspective,
      photo.packageId,
    );
    // Record each success immediately so a retry skips this file.
    changed = true;
    knownPhotoIds.add(added.id);
    setValue(`photos.${index}`, photoToForm(productId, added));
  }

  for (const id of removedIds) {
    await productsApi.deletePhoto(productId, id);
    changed = true;
    knownPhotoIds.delete(id);
  }
  return changed;
};
