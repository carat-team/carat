import { ProductStatusHistory } from './ProductStatusHistory';
import { PRODUCT_GROUP } from './constants';
import type { ProductListItem } from '@/types';
import { IconChartBar, IconPencil, IconTrash } from '@tabler/icons-react';
import { Link } from 'wouter';
import { PRODUCT_ACTION_LINK_CLASS } from './productCatalog.constants';

type ProductCatalogProps = {
  isAdmin: boolean;
  products: readonly ProductListItem[];
};

export const ProductCatalog = ({ products, isAdmin }: ProductCatalogProps) => (
  <ul className="mt-5 grid gap-3">
    {products.map((product) => {
      const actionLabel =
        isAdmin && product.status === 'on_moderation' ? 'Рассмотреть' : 'Результаты';
      const name = product.name || 'Без наименования';

      return (
        <li
          key={product.id}
          className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-start gap-2">
              <h3 className="font-semibold wrap-anywhere">{name}</h3>
              <ProductStatusHistory product={product} />
            </div>
            <p className="text-sm wrap-anywhere text-slate-600">
              Товарная группа: {PRODUCT_GROUP} · Бренд: {product.brand || 'не указан'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
            <Link
              href={`/product/${product.id}/checks`}
              aria-label={`${actionLabel}: ${name}`}
              className={`${PRODUCT_ACTION_LINK_CLASS} bg-primary hover:brightness-95`}
            >
              <IconChartBar aria-hidden="true" />
              {actionLabel}
            </Link>
            <Link
              href={`/product/${product.id}/registration`}
              aria-label={`Открыть карточку: ${name}`}
              className={`${PRODUCT_ACTION_LINK_CLASS} border border-slate-200 hover:bg-slate-50`}
            >
              <IconPencil aria-hidden="true" />
              Открыть
            </Link>
            <button
              type="button"
              disabled
              title="Удаление карточки пока недоступно"
              aria-label={`Удаление карточки пока недоступно: ${name}`}
              className="grid size-10 cursor-not-allowed place-items-center rounded-md border border-gray-200 text-gray-400"
            >
              <IconTrash size={19} aria-hidden="true" />
            </button>
          </div>
        </li>
      );
    })}
  </ul>
);
