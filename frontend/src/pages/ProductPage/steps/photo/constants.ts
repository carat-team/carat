import type { SelectOption } from '@/components/ui';

export const PERSPECTIVE_OPTIONS: SelectOption[] = [
  { value: 'front', label: 'Вид спереди' },
  { value: 'left', label: 'Вид слева' },
  { value: 'right', label: 'Вид справа' },
  { value: 'back', label: 'Вид сзади' },
];

export const perspectiveLabel = (perspective: string) =>
  PERSPECTIVE_OPTIONS.find(({ value }) => value === perspective)?.label ||
  perspective ||
  'Фотография';

export const CONSUMER_PACKAGE_ID = 'consumer';
export const getPackageOptions = (gtin: string): SelectOption[] => [
  {
    value: CONSUMER_PACKAGE_ID,
    label: gtin ? `Потребительская упаковка (${gtin})` : 'Потребительская упаковка',
  },
];
