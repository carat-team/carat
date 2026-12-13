import type { SelectOption } from '@/components/ui';

export const PERFUMERY_TYPE_OPTIONS: SelectOption[] = [
  { value: 'Духи', label: 'Духи' },
  { value: 'Парфюмерная вода', label: 'Парфюмерная вода' },
  { value: 'Туалетная вода', label: 'Туалетная вода' },
];

export const COUNTRY_OPTIONS: SelectOption[] = [
  { value: 'RU', label: 'Россия · RU' },
  { value: 'FR', label: 'Франция · FR' },
];

export const VOLUME_UNIT_OPTIONS: SelectOption[] = [
  { value: 'мл', label: 'мл' },
  { value: 'л', label: 'л' },
  { value: 'г', label: 'г' },
];

export const PACKAGE_TYPE_OPTIONS: SelectOption[] = [
  { value: 'Флакон', label: 'ФЛАКОН' },
  { value: 'Коробка', label: 'КОРОБКА' },
];

export const PACKAGE_MATERIAL_OPTIONS: SelectOption[] = [
  { value: 'Стекло', label: 'СТЕКЛО' },
  { value: 'Пластик', label: 'ПЛАСТИК' },
];

export const STANDARD_OPTIONS: SelectOption[] = [
  { value: 'ТР ТС 009/2011', label: 'ТР ТС 009/2011' },
];
