import type { CardStatus } from '@/types';

export const PRODUCT_GROUP_LABEL = 'Парфюмерия';

export const PRODUCT_STATUS_DEFINITIONS: Record<CardStatus, { label: string; className: string }> =
  {
    draft: { label: 'Черновик', className: 'bg-amber-50 text-amber-900' },
    on_moderation: { label: 'На модерации', className: 'bg-sky-50 text-sky-900' },
    published: { label: 'Опубликована', className: 'bg-emerald-50 text-emerald-900' },
    rejected: { label: 'Отклонена', className: 'bg-rose-50 text-rose-900' },
  };

export const PRODUCT_ACTION_LINK_CLASS =
  'inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600';
