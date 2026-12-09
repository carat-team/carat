import { Button } from '@/components/ui';
import type { CardStatus, ProductListItem } from '@/types';
import { IconChartBar, IconPencil, IconTrash } from '@tabler/icons-react';
import { Link } from 'wouter';

const STATUS: Record<CardStatus, { label: string; className: string }> = {
  draft: { label: 'Черновик', className: 'bg-amber-50 text-amber-900' },
  on_moderation: { label: 'На модерации', className: 'bg-sky-50 text-sky-900' },
  published: { label: 'Опубликована', className: 'bg-emerald-50 text-emerald-900' },
  rejected: { label: 'Отклонена', className: 'bg-rose-50 text-rose-900' },
};

const linkClass =
  'inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600';

type ProductCatalogProps = {
  products: readonly ProductListItem[];
  onDeleteProduct: (product: ProductListItem) => void;
  deletingId: string | null;
};

export const ProductCatalog = ({ products, onDeleteProduct, deletingId }: ProductCatalogProps) => (
  <ul className="mt-5 grid gap-3">
    {products.map((product) => {
      const name = product.name || 'Без наименования';
      const status = STATUS[product.status];
      return (
        <li
          key={product.id}
          className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-start gap-2">
              <h3 className="font-semibold break-words [overflow-wrap:anywhere]">{name}</h3>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}
              >
                {status.label}
              </span>
            </div>
            <p className="text-sm break-words text-slate-600">
              {product.brand || 'Бренд не указан'}
              {product.gtin && <> · GTIN {product.gtin}</>}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
            <Link
              href={`/product/${product.id}/checks`}
              aria-label={`Результаты проверки: ${name}`}
              className={`${linkClass} bg-primary hover:brightness-95`}
            >
              <IconChartBar aria-hidden="true" />
              Результаты
            </Link>
            <Link
              href={`/product/${product.id}/registration`}
              aria-label={`Открыть карточку: ${name}`}
              className={`${linkClass} border border-slate-200 hover:bg-slate-50`}
            >
              <IconPencil aria-hidden="true" />
              Открыть
            </Link>
            <Button
              variant="outline"
              size="small"
              type="button"
              className="size-10 p-0 text-red-700 hover:bg-red-50"
              title="Удалить карточку"
              aria-label={`Удалить карточку: ${name}`}
              disabled={deletingId !== null}
              onClick={() => onDeleteProduct(product)}
            >
              <IconTrash aria-hidden="true" />
            </Button>
          </div>
        </li>
      );
    })}
  </ul>
);
