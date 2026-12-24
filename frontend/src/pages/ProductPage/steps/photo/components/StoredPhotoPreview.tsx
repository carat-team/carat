import { productsApi } from '@/api/products';
import { useEffect, useState } from 'react';

type StoredPhotoPreviewProps = {
  productId: string;
  photoId: string;
  label: string;
  variant?: 'row' | 'tile';
};

export const StoredPhotoPreview = ({
  productId,
  photoId,
  label,
  variant = 'row',
}: StoredPhotoPreviewProps) => {
  const [previewUrl, setPreviewUrl] = useState('');
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = '';

    productsApi
      .getPhotoContent(productId, photoId, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });

    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [productId, photoId]);

  if (variant === 'tile') {
    return (
      <figure className="overflow-hidden rounded-md border border-gray-200">
        <div className="grid aspect-square place-items-center bg-slate-50 p-2 text-center text-xs text-slate-500">
          {previewUrl ? (
            <img src={previewUrl} alt={label} className="h-full w-full object-contain" />
          ) : (
            <span>{failed ? 'Превью недоступно' : 'Загрузка фото…'}</span>
          )}
        </div>
        <figcaption className="px-2 py-1.5 text-xs text-secondary">{label}</figcaption>
      </figure>
    );
  }

  return (
    <div className="flex h-12 items-center gap-3 rounded-md border border-gray-200 bg-white px-2">
      {previewUrl && (
        <img src={previewUrl} alt={label} className="size-9 shrink-0 rounded-sm object-cover" />
      )}
      <span className="text-sm">{failed ? 'Превью недоступно' : 'Фото сохранено'}</span>
    </div>
  );
};
