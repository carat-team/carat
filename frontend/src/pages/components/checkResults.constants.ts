import type { CheckResult } from '@/api/products';

export const CHECK_LABELS: Record<string, string> = {
  gtin_format: 'Формат GTIN',
  brand_value: 'Корректность бренда',
  trademark_consistency: 'Бренд в наименовании',
  barcode_on_photo: 'Штрихкод на фото',
  volume_vs_name: 'Объём в наименовании',
  image_quality: 'Качество фото',
  image_origin: 'Происхождение фото',
  generated_photo: 'Признаки генерации фото',
  background: 'Фон на фото',
  perfumery_type: 'Тип парфюмерии',
  name_composition: 'Состав наименования',
  hidden_characters: 'Скрытые символы',
  ai_leakage: 'Следы ответа ИИ в тексте',
};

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
