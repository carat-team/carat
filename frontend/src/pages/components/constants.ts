import type { CardStatus } from '@/types';

export const PRODUCT_GROUP = 'Парфюмерия';

export const STATUS_LABELS: Record<CardStatus, string> = {
  draft: 'Черновик',
  on_moderation: 'На модерации',
  published: 'Опубликована',
  rejected: 'Отклонена',
};

export const MODERATION_REASON_LIMIT = 2000;
