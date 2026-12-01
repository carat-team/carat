import { productErrorMessage, productsApi } from '@/api/products';
import { Button, Card, Container } from '@/components/ui';
import type { ProductListItem } from '@/types';
import { IconPlus } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useLocation } from 'wouter';
import { ProductTable } from './components/ProductTable';

type CatalogState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; products: ProductListItem[] };

export const ProductListPage = () => {
  const [, navigate] = useLocation();
  const [catalog, setCatalog] = useState<CatalogState>({ status: 'loading' });
  const [request, setRequest] = useState(0);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState('');

  useEffect(() => {
    const controller = new AbortController();

    productsApi
      .listProducts(controller.signal)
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

  const deleteProduct = async (product: ProductListItem) => {
    const name = product.name || 'Без наименования';
    if (!window.confirm(`Удалить карточку «${name}» вместе с её фотографиями и историей проверок?`))
      return;

    setDeletingId(product.id);
    setDeleteError('');
    try {
      await productsApi.deleteProduct(product.id);
      setCatalog((current) =>
        current.status === 'ready'
          ? { ...current, products: current.products.filter(({ id }) => id !== product.id) }
          : current,
      );
    } catch (error) {
      setDeleteError(productErrorMessage(error, 'Не удалось удалить карточку.'));
    } finally {
      setDeletingId(null);
    }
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
          {deleteError && (
            <p role="alert" className="mt-4 text-sm text-red-700">
              {deleteError}
            </p>
          )}
          {catalog.status === 'ready' && catalog.products.length === 0 && (
            <p className="mt-8 text-sm text-slate-500">Карточек пока нет.</p>
          )}
          {catalog.status === 'ready' && catalog.products.length > 0 && (
            <ProductTable
              products={catalog.products}
              deletingId={deletingId}
              onDeleteProduct={deleteProduct}
              onOpenProduct={(id) => navigate(`/product/${id}/registration`)}
            />
          )}
        </Card>
      </Container>
    </main>
  );
};
