import { Card, Input, Select } from '@/components/ui';
import { IconX } from '@tabler/icons-react';
import { Controller, useFormContext } from 'react-hook-form';
import type { ProductFormValues } from '../../form/types';
import {
  COUNTRY_OPTIONS,
  PACKAGE_MATERIAL_OPTIONS,
  PACKAGE_TYPE_OPTIONS,
  PERFUMERY_TYPE_OPTIONS,
  STANDARD_OPTIONS,
  VOLUME_UNIT_OPTIONS,
} from './constants';

const cardTitleClassName = 'text-base font-semibold uppercase text-foreground';

const fieldLabelClassName = 'text-xs font-medium text-secondary';

export const ProductInfoStep = () => {
  const { control } = useFormContext<ProductFormValues>();

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {/* Идентификация товара */}
      <Card className="flex min-h-[280px] flex-col gap-4">
        <h2 className={cardTitleClassName}>Идентификация товара</h2>

        <Controller
          name="country"
          control={control}
          render={({ field }) => (
            <Select
              {...field}
              value={field.value[0] ?? ''}
              onChange={(value) => field.onChange([value])}
              label="Страна производства"
              options={COUNTRY_OPTIONS}
            />
          )}
        />

        <div className="grid grid-cols-[minmax(0,1fr)_140px] gap-3">
          <div className="flex flex-col gap-2">
            <label htmlFor="volume-value" className={fieldLabelClassName}>
              Заявленный объём · значение
            </label>

            <Controller
              name="volume.value"
              control={control}
              render={({ field }) => (
                <Input
                  {...field}
                  id="volume-value"
                  type="number"
                  min={0}
                  step="any"
                  value={field.value ?? ''}
                  onChange={(event) => {
                    const value = event.target.value;
                    field.onChange(value === '' ? null : Number(value));
                  }}
                />
              )}
            />
          </div>

          <Controller
            name="volume.unit"
            control={control}
            render={({ field }) => (
              <Select {...field} label="Единица измерения" options={VOLUME_UNIT_OPTIONS} />
            )}
          />
        </div>
      </Card>

      {/* Потребительские свойства */}
      <Card className="flex min-h-[280px] flex-col gap-4">
        <h2 className={cardTitleClassName}>Потребительские свойства</h2>

        <Controller
          name="perfumeryType"
          control={control}
          render={({ field }) => (
            <Select {...field} label="Тип парфюмерии" options={PERFUMERY_TYPE_OPTIONS} />
          )}
        />

        <p className="text-xs leading-relaxed text-slate-400">
          Демо-варианты: духи, парфюмерная вода, туалетная вода и др.
        </p>
      </Card>

      {/* Информация об упаковке */}
      <Card className="flex min-h-[280px] flex-col gap-4">
        <h2 className={cardTitleClassName}>Информация об упаковке</h2>

        <Controller
          name="packageType"
          control={control}
          render={({ field }) => (
            <Select
              {...field}
              label="Тип упаковки · необязательно"
              options={PACKAGE_TYPE_OPTIONS}
            />
          )}
        />

        <Controller
          name="packMaterial"
          control={control}
          render={({ field }) => (
            <Select
              {...field}
              label="Материал упаковки · необязательно"
              options={PACKAGE_MATERIAL_OPTIONS}
            />
          )}
        />
      </Card>

      {/* Нормативно-сопроводительная документация */}
      <Card className="flex min-h-[280px] flex-col gap-4">
        <h2 className={cardTitleClassName}>Нормативно-сопроводительная документация</h2>

        <Controller
          name="standardNumber"
          control={control}
          render={({ field }) => {
            const selectedStandards = field.value ?? [];

            return (
              <>
                <Select
                  label="Номер технического регламента · необязательно"
                  placeholder="Выбрать регламент"
                  options={STANDARD_OPTIONS}
                  value=""
                  onChange={(value) => {
                    if (!selectedStandards.includes(value)) {
                      field.onChange([...selectedStandards, value]);
                    }
                  }}
                />

                {selectedStandards.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {selectedStandards.map((standard) => (
                      <span
                        key={standard}
                        className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1.5 text-xs text-secondary"
                      >
                        {standard}

                        <button
                          type="button"
                          aria-label={`Удалить ${standard}`}
                          onClick={() =>
                            field.onChange(selectedStandards.filter((item) => item !== standard))
                          }
                          className="cursor-pointer text-slate-500 transition-colors hover:text-red-500"
                        >
                          <IconX size={13} />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <p className="text-xs leading-relaxed text-slate-400">
                  Можно указать несколько регламентов. Поле необязательное.
                </p>
              </>
            );
          }}
        />
      </Card>
    </div>
  );
};
