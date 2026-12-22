import type { CardStatus } from '@/types';

import { STATUS_LABELS } from './constants';

export const PRODUCT_STATUS_DEFINITIONS: Record<CardStatus, { label: string; className: string }> =
  {
    draft: { label: STATUS_LABELS.draft, className: 'bg-amber-50 text-amber-900' },
    on_moderation: { label: STATUS_LABELS.on_moderation, className: 'bg-sky-50 text-sky-900' },
    published: { label: STATUS_LABELS.published, className: 'bg-emerald-50 text-emerald-900' },
    rejected: { label: STATUS_LABELS.rejected, className: 'bg-rose-50 text-rose-900' },
  };

export const PRODUCT_ACTION_LINK_CLASS =
  'inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600';

export const STATUS_DATE_FORMAT = new Intl.DateTimeFormat('ru-RU', {
  dateStyle: 'medium',
  timeStyle: 'short',
});
