import { productsApi } from '@/api/products';
import { Button, Card, Container } from '@/components/ui';
import { IconCheck } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useLocation } from 'wouter';

export const DraftSavedPage = ({ productId }: { productId?: string }) => {
  const [, navigate] = useLocation();
  const [product, setProduct] = useState<{ id: string; name: string }>();

  useEffect(() => {
    if (!productId) return;

    const controller = new AbortController();
    productsApi
      .getProduct(productId, controller.signal)
      .then(({ attributes }) => {
        if (!controller.signal.aborted) {
          setProduct({ id: productId, name: attributes.fullName?.trim() || 'Без наименования' });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setProduct({ id: productId, name: 'Не удалось загрузить наименование' });
        }
      });

    return () => controller.abort();
  }, [productId]);

  return (
    <Container as="main" className="max-w-4xl py-8">
      <Card className="flex flex-col gap-6 py-5 sm:px-11">
        <div className="flex flex-col items-center gap-3 pt-3 pb-2 text-center">
          <div className="mb-5 flex size-16 items-center justify-center rounded-full bg-green-100 text-green-800">
            <IconCheck aria-hidden="true" className="scale-150" />
          </div>
          <h1 className="text-xl font-semibold">Карточка товара успешно сохранена</h1>
          <p className="text-sm text-slate-500">
            Данные карточки доступны для дальнейшего редактирования.
          </p>
        </div>

        {productId && (
          <dl className="flex flex-wrap justify-between gap-5 rounded-lg bg-slate-50 p-5 text-sm">
            <div className="min-w-0 flex-1">
              <dt className="mb-2 text-2xs font-medium text-slate-500 uppercase">Товар</dt>
              <dd className="font-medium wrap-break-word" aria-live="polite">
                {product?.id === productId ? product.name : 'Загрузка…'}
              </dd>
            </div>
            <div className="sm:w-24">
              <dt className="mb-2 text-2xs font-medium text-slate-500 uppercase">Статус</dt>
              <dd className="font-medium">Черновик</dd>
            </div>
          </dl>
        )}

        <div className="flex flex-col justify-center gap-3 sm:flex-row">
          <Button type="button" variant="outline" className="sm:w-56" onClick={() => navigate('/')}>
            Вернуться в каталог
          </Button>
          {productId && (
            <Button
              type="button"
              className="sm:w-60"
              onClick={() => navigate(`/product/${productId}/info`)}
            >
              Редактировать карточку
            </Button>
          )}
        </div>
      </Card>
    </Container>
  );
};
