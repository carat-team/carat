import { Button } from '@/components/ui';
import { useForm } from 'react-hook-form';
import { MODERATION_REASON_LIMIT } from './constants';

type ModerationDecisionFormProps = {
  decision: 'approve' | 'reject';
  productName?: string;
  disabled: boolean;
  onConfirm: (reason: string) => Promise<void>;
  onCancel: () => void;
};

type DecisionForm = { reason: string };

export const ModerationDecisionForm = ({
  decision,
  productName,
  disabled,
  onConfirm,
  onCancel,
}: ModerationDecisionFormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<DecisionForm>({ defaultValues: { reason: '' } });
  return (
    <form className="space-y-3" onSubmit={handleSubmit(({ reason }) => onConfirm(reason.trim()))}>
      {decision === 'reject' ? (
        <label className="block text-sm">
          Причина отклонения
          <textarea
            className="mt-2 block w-full rounded-md border border-gray-200 p-3"
            rows={3}
            maxLength={MODERATION_REASON_LIMIT}
            disabled={disabled}
            {...register('reason', {
              validate: (value) => !!value.trim() || 'Укажите причину отклонения.',
            })}
          />
        </label>
      ) : (
        <p className="wrap-anywhere">
          Опубликовать карточку товара {productName || 'без наименования'}?
        </p>
      )}
      {errors.reason && (
        <p role="alert" className="text-sm text-red-700">
          {errors.reason.message}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={disabled}>
          {decision === 'reject' ? 'Подтвердить отклонение' : 'Опубликовать'}
        </Button>
        <Button type="button" variant="outline" disabled={disabled} onClick={onCancel}>
          Отмена
        </Button>
      </div>
    </form>
  );
};
