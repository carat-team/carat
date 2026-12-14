import type { CheckResult } from '@/api/products';

export const CHECK_STATUS_LABELS: Record<CheckResult['status'], string> = {
  PASS: 'Пройдена',
  WARNING: 'Предупреждение',
  REVIEW: 'Требует внимания',
  NOT_CHECKED: 'Не проверено',
  ERROR: 'Ошибка',
};

export const CHECK_FIELD_LABELS: Record<string, string> = {
  fullName: 'Наименование',
  tnVedCode: 'Группа ТН ВЭД',
  tnVedCode10: 'Код ТН ВЭД',
  gtin: 'GTIN',
  brand: 'Бренд',
  country: 'Страна производства',
  perfumeryType: 'Тип парфюмерии',
  volume: 'Объём',
  packageType: 'Тип упаковки',
  packMaterial: 'Материал упаковки',
  standardNumber: 'Технические регламенты',
  photos: 'Фотографии',
};

export const CHECK_DATE_FORMAT = new Intl.DateTimeFormat('ru-RU', {
  dateStyle: 'medium',
  timeStyle: 'medium',
});
