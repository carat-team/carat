import { listProducts, productErrorMessage } from '@/api/products';
import { Button, Card, Container } from '@/components/ui';
import type { CardStatus, ProductListItem } from '@/types';
import { IconArrowRight, IconPlus } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useLocation } from 'wouter';

const PRODUCT_GROUP = 'Парфюмерия';

const STATUS_LABELS: Record<CardStatus, string> = {
  draft: 'Черновик',
  on_moderation: 'На модерации',
  published: 'Опубликована',
  rejected: 'Отклонена',
};

type CatalogState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; products: ProductListItem[] };

export const ProductListPage = () => {
  const [, navigate] = useLocation();
  const [catalog, setCatalog] = useState<CatalogState>({ status: 'loading' });
  const [request, setRequest] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    listProducts(controller.signal)
      .then((products) => {
        if (!controller.signal.aborted) setCatalog({ status: 'ready', products });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setCatalog({
            status: 'error',
            message: productErrorMessage(error, 'Не удалось загрузить карточки.'),
          });
        }
      });

    return () => controller.abort();
  }, [request]);

  const retry = () => {
    setCatalog({ status: 'loading' });
    setRequest((previous) => previous + 1);
  };

  return (
    <main className="flex-1 min-h-0 overflow-y-auto">
      <Container className="py-7">
        <div className="mb-14 flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-col gap-2">
            <h1 className="text-3xl font-semibold leading-tight">Товары</h1>

            <p className="text-sm text-slate-500">
              Создание и редактирование карточек парфюмерной продукции.
            </p>
          </div>

          <Button onClick={() => navigate('/product/new/registration')} className="font-semibold">
            <IconPlus />
            Добавить товар
          </Button>
        </div>

        <Card as="section">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold uppercase">Карточки товаров</h2>

            {catalog.status === 'ready' && (
              <span className="text-xs text-slate-500">Всего: {catalog.products.length}</span>
            )}
          </div>

          {catalog.status === 'loading' && (
            <p role="status" className="mt-8 text-sm text-slate-500">
              Загрузка карточек…
            </p>
          )}
          {catalog.status === 'error' && (
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <p role="alert" className="text-sm text-red-700">
                {catalog.message}
              </p>
              <Button variant="outline" size="small" onClick={retry}>
                Повторить
              </Button>
            </div>
          )}
          {catalog.status === 'ready' && catalog.products.length === 0 && (
            <p className="mt-8 text-sm text-slate-500">Карточек пока нет.</p>
          )}
          {catalog.status === 'ready' && catalog.products.length > 0 && (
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
                  {catalog.products.map((product) => (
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
                        <Button
                          variant="outline"
                          size="small"
                          onClick={() => navigate(`/product/${product.id}/registration`)}
                          className="mx-auto"
                        >
                          Открыть
                          <IconArrowRight size={16} />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </Container>
    </main>
  );
};
