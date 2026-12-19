import { PRODUCT_GROUP } from './constants';
import type { ProductListItem } from '@/types';
import { IconChartBar, IconPencil } from '@tabler/icons-react';
import { Link } from 'wouter';
import { PRODUCT_ACTION_LINK_CLASS, PRODUCT_STATUS_DEFINITIONS } from './productCatalog.constants';

type ProductCatalogProps = {
  products: readonly ProductListItem[];
};

export const ProductCatalog = ({ products }: ProductCatalogProps) => (
  <ul className="mt-5 grid gap-3">
    {products.map((product) => {
      const name = product.name || 'Без наименования';
      const status = PRODUCT_STATUS_DEFINITIONS[product.status];
      return (
        <li
          key={product.id}
          className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-start gap-2">
              <h3 className="font-semibold wrap-anywhere">{name}</h3>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}
              >
                {status.label}
              </span>
            </div>
            <p className="text-sm wrap-anywhere text-slate-600">
              Товарная группа: {PRODUCT_GROUP} · Бренд: {product.brand || 'не указан'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
            <Link
              href={`/product/${product.id}/checks`}
              aria-label={`Результаты проверки: ${name}`}
              className={`${PRODUCT_ACTION_LINK_CLASS} bg-primary hover:brightness-95`}
            >
              <IconChartBar aria-hidden="true" />
              Результаты
            </Link>
            <Link
              href={`/product/${product.id}/registration`}
              aria-label={`Открыть карточку: ${name}`}
              className={`${PRODUCT_ACTION_LINK_CLASS} border border-slate-200 hover:bg-slate-50`}
            >
              <IconPencil aria-hidden="true" />
              Открыть
            </Link>
          </div>
        </li>
      );
    })}
  </ul>
);
