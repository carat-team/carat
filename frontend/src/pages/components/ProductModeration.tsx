import { productsApi, productErrorMessage, type ProductResponse } from '@/api/products';
import { Button, Card } from '@/components/ui';
import type { Nullable } from '@/types/common';
import { isAxiosError } from 'axios';
import { useEffect, useState } from 'react';
import { ModerationDecisionForm } from './ModerationDecisionForm';
import { PRODUCT_STATUS_DEFINITIONS } from './productCatalog.constants';

type ProductModerationProps = { productId: string; running: boolean; isAdmin: boolean };
type Decision = 'approve' | 'reject';

export const ProductModeration = ({ productId, running, isAdmin }: ProductModerationProps) => {
  const [product, setProduct] = useState<Nullable<ProductResponse>>(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [request, setRequest] = useState(0);
  const [decision, setDecision] = useState<Nullable<Decision>>(null);

  useEffect(() => {
    const controller = new AbortController();
    productsApi
      .getProduct(productId, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) setProduct(response);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('Не удалось получить статус карточки.');
      });
    return () => controller.abort();
  }, [productId, request]);

  if (!product)
    return error ? (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert">{error}</p>
        <Button
          variant="outline"
          type="button"
          onClick={() => {
            setError('');
            setRequest((value) => value + 1);
          }}
        >
          Обновить статус
        </Button>
      </div>
    ) : (
      <p role="status">Загрузка статуса…</p>
    );

  const status = PRODUCT_STATUS_DEFINITIONS[product.status];
  const submissionId = product.status === 'on_moderation' ? product.moderationId : null;
  const disabled = pending || running;

  const cancel = () => {
    setDecision(null);

    setError('');
  };

  const apply = async (action: () => Promise<ProductResponse>) => {
    if (disabled) return;
    setPending(true);
    setError('');
    try {
      const updated = await action();
      setProduct(updated);
      cancel();
    } catch (failure) {
      if (isAxiosError(failure) && [404, 409].includes(failure.response?.status ?? 0)) {
        cancel();
        setProduct(null);
        setError('Карточка изменилась или недоступна. Обновите статус перед повторной попыткой.');
      } else {
        setError(productErrorMessage(failure, 'Не удалось изменить статус. Повторите попытку.'));
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <Card as="section" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-semibold">Статус карточки</h2>
          <span
            role="status"
            className={`rounded-full px-3 py-1 text-xs font-medium ${status.className}`}
          >
            {status.label}
          </span>
        </div>
        {!isAdmin && product.status === 'draft' && (
          <Button
            type="button"
            variant="secondary"
            disabled={disabled}
            onClick={() => apply(() => productsApi.submitProduct(productId))}
          >
            Отправить на модерацию
          </Button>
        )}
        {!isAdmin && submissionId && (
          <Button
            type="button"
            variant="outline"
            disabled={disabled}
            onClick={() => apply(() => productsApi.withdrawProduct(productId, submissionId))}
          >
            Отозвать с модерации
          </Button>
        )}
        {isAdmin && submissionId && !decision && (
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="secondary"
              disabled={disabled}
              onClick={() => setDecision('approve')}
            >
              Одобрить
            </Button>
            <Button
              type="button"
              variant="outline"
              className="text-red-700"
              disabled={disabled}
              onClick={() => setDecision('reject')}
            >
              Отклонить
            </Button>
          </div>
        )}
      </div>
      {decision && submissionId && (
        <ModerationDecisionForm
          decision={decision}
          productName={product.attributes.fullName}
          disabled={disabled}
          onCancel={cancel}
          onConfirm={(reason) =>
            apply(() =>
              decision === 'reject'
                ? productsApi.rejectProduct(productId, submissionId, reason)
                : productsApi.approveProduct(productId, submissionId),
            )
          }
        />
      )}
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
    </Card>
  );
};
