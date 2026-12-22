import { productErrorMessage, productsApi, type ProductStatusChange } from '@/api/products';
import type { ProductListItem } from '@/types';
import { IconChevronDown } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { STATUS_LABELS } from './constants';
import { PRODUCT_STATUS_DEFINITIONS, STATUS_DATE_FORMAT } from './productCatalog.constants';

type ProductStatusHistoryProps = {
  product: ProductListItem;
};

type HistoryState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; changes: ProductStatusChange[] };

export const ProductStatusHistory = ({ product }: ProductStatusHistoryProps) => {
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState<HistoryState>({ status: 'loading' });
  const changes = history.status === 'ready' ? history.changes : [];
  const current = PRODUCT_STATUS_DEFINITIONS[changes[0]?.toStatus ?? product.status];

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    productsApi
      .getStatusHistory(product.id, controller.signal)
      .then((entries) => {
        if (!controller.signal.aborted) {
          setHistory({ status: 'ready', changes: [...entries].reverse() });
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setHistory({
            status: 'error',
            message: productErrorMessage(
              error,
              'Не удалось загрузить историю статусов. Откройте её ещё раз.',
            ),
          });
        }
      });
    return () => controller.abort();
  }, [open, product.id]);

  return (
    <details
      className="group min-w-0"
      onToggle={(event) => {
        if (event.currentTarget.open) setHistory({ status: 'loading' });
        setOpen(event.currentTarget.open);
      }}
    >
      <summary
        className={`flex w-fit cursor-pointer list-none items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${current.className}`}
      >
        <span className="sr-only">
          История статусов товара {product.name || 'Без наименования'}.{' '}
        </span>
        {current.label}
        <IconChevronDown aria-hidden="true" size={14} className="group-open:rotate-180" />
      </summary>
      <div className="mt-2 space-y-2 rounded-md bg-slate-50 p-3 text-sm">
        <h4 className="font-medium">История статусов</h4>
        {history.status === 'loading' && <p role="status">Загрузка…</p>}
        {history.status === 'error' && (
          <p role="alert" className="text-red-700">
            {history.message}
          </p>
        )}
        {history.status === 'ready' && !changes.length && <p>История пока пуста.</p>}
        <ol className="max-h-56 space-y-2 overflow-y-auto overscroll-contain pr-5">
          {changes.map((change) => (
            <li key={change.id} className="flex flex-col gap-0.5">
              <span>
                {change.fromStatus && STATUS_LABELS[change.fromStatus] + ' / '}
                {STATUS_LABELS[change.toStatus]}
              </span>
              <time className="text-xs text-slate-500" dateTime={change.createdAt}>
                {STATUS_DATE_FORMAT.format(new Date(change.createdAt))}
              </time>
            </li>
          ))}
        </ol>
      </div>
    </details>
  );
};
