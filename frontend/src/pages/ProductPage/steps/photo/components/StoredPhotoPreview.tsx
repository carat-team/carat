import { productsApi } from '@/api/products';
import { useEffect, useState } from 'react';

type StoredPhotoPreviewProps = {
  productId: string;
  photoId: string;
  label: string;
};

export const StoredPhotoPreview = ({ productId, photoId, label }: StoredPhotoPreviewProps) => {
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

  return (
    <div className="flex h-12 items-center gap-3 rounded-md border border-gray-200 bg-white px-2">
      {previewUrl && (
        <img src={previewUrl} alt={label} className="size-9 shrink-0 rounded-sm object-cover" />
      )}
      <span className="text-sm">{failed ? 'Превью недоступно' : 'Фото сохранено'}</span>
    </div>
  );
};
