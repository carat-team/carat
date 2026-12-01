import { Button } from '@/components/ui';
import type { CardStatus, ProductListItem } from '@/types';
import { Link } from 'wouter';
import { IconArrowRight } from '@tabler/icons-react';

const PRODUCT_GROUP = 'Парфюмерия';

const STATUS_LABELS: Record<CardStatus, string> = {
  draft: 'Черновик',
  on_moderation: 'На модерации',
  published: 'Опубликована',
  rejected: 'Отклонена',
};

type ProductTableProps = {
  products: readonly ProductListItem[];
  onOpenProduct: (id: string) => void;
  onDeleteProduct: (product: ProductListItem) => void;
  deletingId: string | null;
};

export const ProductTable = ({
  products,
  onOpenProduct,
  onDeleteProduct,
  deletingId,
}: ProductTableProps) => (
  <div className="mt-8 overflow-x-auto">
    <table className="w-full min-w-[760px] border-separate border-spacing-0">
      <thead>
        <tr className="bg-slate-100 text-xs font-semibold text-slate-500 *:p-4">
          <th className="rounded-l-md text-left">НАИМЕНОВАНИЕ</th>

          <th className="text-left">ГРУППА</th>

          <th className="text-left">БРЕНД</th>

          <th className="text-center">СТАТУС</th>

          <th className="rounded-r-md text-center">ДЕЙСТВИЕ</th>
        </tr>
      </thead>

      <tbody>
        {products.map((product) => (
          <tr key={product.id} className="*:border-b *:border-gray-200 *:px-4 *:py-6">
            <td className="text-sm font-medium">{product.name || 'Без наименования'}</td>

            <td className="text-sm">{PRODUCT_GROUP}</td>

            <td className="text-sm">{product.brand || 'Не указан'}</td>

            <td>
              {/* TODO: Extract a reusable status badge. */}
              <div className="flex mx-auto w-[110px] justify-center rounded-full bg-yellow-100 px-4 py-2 text-xs font-medium">
                {STATUS_LABELS[product.status]}
              </div>
            </td>

            <td>
              <div className="flex flex-wrap items-center justify-center gap-2">
                <Button variant="outline" size="small" onClick={() => onOpenProduct(product.id)}>
                  Открыть
                  <IconArrowRight size={16} />
                </Button>
                <Link
                  href={`/product/${product.id}/checks`}
                  className="rounded-md px-3 py-2 text-sm text-action hover:underline"
                >
                  Проверки
                </Link>
                <Button
                  variant="outline"
                  size="small"
                  className="text-red-700"
                  disabled={deletingId !== null}
                  onClick={() => onDeleteProduct(product)}
                >
                  {deletingId === product.id ? 'Удаление…' : 'Удалить'}
                </Button>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);
