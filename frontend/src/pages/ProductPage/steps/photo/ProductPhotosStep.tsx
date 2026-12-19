import { Button, Card, Select } from '@/components/ui';
import { IconBackspace, IconPlus } from '@tabler/icons-react';
import { Controller, useFieldArray, useFormContext, useWatch } from 'react-hook-form';
import type { ProductFormValues } from '../../form/types';
import { PhotoFileField } from './components/PhotoFileField';
import { StoredPhotoPreview } from './components/StoredPhotoPreview';
import {
  CONSUMER_PACKAGE_ID,
  getPackageOptions,
  PERSPECTIVE_OPTIONS,
  perspectiveLabel,
} from './constants';

export const ProductPhotosStep = () => {
  const { control, watch } = useFormContext<ProductFormValues>();
  const { fields, append, remove } = useFieldArray({ control, name: 'photos' });

  const photos = useWatch({ control, name: 'photos' });
  const gtin = watch('gtin');
  const packageOptions = getPackageOptions(gtin);

  const addPhoto = () => append({ file: null, perspective: '', packageId: CONSUMER_PACKAGE_ID });

  return (
    <Card className="flex flex-col gap-4">
      <h2 className="text-lg font-semibold uppercase">Фотоконтент</h2>

      <p className="text-sm text-slate-500">
        Добавление и удаление фото применяются при сохранении карточки.
      </p>
      {fields.length === 0 && <p className="text-sm text-slate-500">Фото пока не добавлены.</p>}

      {fields.map((field, index) => {
        const photo = photos[index];
        const stored = photo?.stored;
        return (
          <div
            key={field.id}
            className="grid grid-cols-1 items-end gap-3 md:grid-cols-[1fr_2fr_1.5fr_auto]"
          >
            {stored ? (
              <>
                <div className="flex flex-col gap-2 text-sm">
                  <span className="text-xs font-medium text-secondary">Ракурс</span>
                  <span className="flex min-h-12 items-center wrap-anywhere">
                    {perspectiveLabel(photo.perspective)}
                  </span>
                </div>
                <div className="flex flex-col gap-2 text-sm">
                  <span className="text-xs font-medium text-secondary">Упаковка</span>
                  <span className="flex min-h-12 items-center wrap-anywhere">
                    {packageOptions.find(({ value }) => value === photo.packageId)?.label ||
                      photo.packageId ||
                      'Не указана'}
                  </span>
                </div>
                <StoredPhotoPreview
                  key={stored.id}
                  productId={stored.productId}
                  photoId={stored.id}
                  label={perspectiveLabel(photo.perspective)}
                />
              </>
            ) : (
              <>
                <Controller
                  name={`photos.${index}.perspective`}
                  control={control}
                  render={({ field }) => (
                    <Select {...field} label="Ракурс" options={PERSPECTIVE_OPTIONS} />
                  )}
                />
                <Controller
                  name={`photos.${index}.packageId`}
                  control={control}
                  render={({ field }) => (
                    <Select {...field} label="Упаковка" options={packageOptions} />
                  )}
                />
                <Controller
                  name={`photos.${index}.file`}
                  control={control}
                  render={({ field }) => (
                    <PhotoFileField file={field.value} onChange={field.onChange} />
                  )}
                />
              </>
            )}
            <Button
              type="button"
              variant="outline"
              size="icon"
              aria-label="Удалить фото"
              onClick={() => {
                if (
                  stored &&
                  !window.confirm(
                    'Удалить фото из карточки? Изменение вступит в силу при сохранении.',
                  )
                )
                  return;
                if (photo?.file && !window.confirm('Убрать выбранное фото из формы?')) return;
                remove(index);
              }}
            >
              <IconBackspace />
            </Button>
          </div>
        );
      })}

      <button
        type="button"
        className="flex w-fit cursor-pointer items-center gap-1.5 text-sm text-action"
        onClick={addPhoto}
      >
        <IconPlus />
        Добавить
      </button>
    </Card>
  );
};
