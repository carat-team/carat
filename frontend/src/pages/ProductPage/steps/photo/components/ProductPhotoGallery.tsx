import { Card } from '@/components/ui';
import { useFormContext, useWatch } from 'react-hook-form';
import { Link } from 'wouter';
import type { ProductFormValues } from '../../../form/types';
import { perspectiveLabel } from '../constants';
import { StoredPhotoPreview } from './StoredPhotoPreview';

export const ProductPhotoGallery = () => {
  const { control } = useFormContext<ProductFormValues>();
  const photos = useWatch({ control, name: 'photos' });
  const savedPhotos = photos.flatMap(({ stored, perspective }) =>
    stored ? [{ ...stored, label: perspectiveLabel(perspective) }] : [],
  );

  if (savedPhotos.length === 0) return null;

  return (
    <Card as="section" className="mt-4 flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Фотографии товара</h2>
        <Link href="/photos" className="text-sm font-medium text-action hover:underline">
          Открыть шаг «Фото»
        </Link>
      </div>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fill,minmax(7rem,9rem))]">
        {savedPhotos.map(({ productId, id, label }) => (
          <li key={id} className="min-w-0">
            <StoredPhotoPreview productId={productId} photoId={id} label={label} variant="tile" />
          </li>
        ))}
      </ul>
    </Card>
  );
};
