import { Button, Card, Container } from '@/components/ui';
import { IconCheck } from '@tabler/icons-react';
import { useHistoryState } from 'wouter/use-browser-location';
import { Link, useLocation } from 'wouter';

type DraftSavedPageProps = {
  productId?: string;
};

export const DraftSavedPage = ({ productId }: DraftSavedPageProps) => {
  const [, navigate] = useLocation();
  const state = useHistoryState<unknown>();
  const productName =
    state &&
    typeof state === 'object' &&
    'draftProductName' in state &&
    typeof state.draftProductName === 'string'
      ? state.draftProductName || 'Без наименования'
      : 'Наименование недоступно';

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
              <dd className="font-medium wrap-break-word">{productName}</dd>
            </div>
            <div>
              <dt className="mb-2 text-2xs font-medium text-slate-500 uppercase">Статус</dt>
              <dd className="font-medium">
                {state &&
                typeof state === 'object' &&
                'statusLabel' in state &&
                typeof state.statusLabel === 'string' ? (
                  state.statusLabel
                ) : (
                  <Link className="text-action underline" href="/">
                    Посмотреть в каталоге
                  </Link>
                )}
              </dd>
            </div>
          </dl>
        )}

        <div className="flex flex-col justify-center gap-3 sm:flex-row sm:flex-wrap">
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
          {productId && (
            <Button
              type="button"
              variant="outline"
              className="sm:w-56"
              onClick={() => navigate(`/product/${productId}/checks`)}
            >
              Перейти к проверкам
            </Button>
          )}
        </div>
      </Card>
    </Container>
  );
};
