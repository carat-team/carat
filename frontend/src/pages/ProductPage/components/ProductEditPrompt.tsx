import { Button } from '@/components/ui';
import { IconPencil } from '@tabler/icons-react';
import { useId, useRef } from 'react';
import { STATUS_LABELS } from '../../components/constants';
import { EDIT_WARNINGS } from '../constants';

type ProductEditPromptProps = {
  status: keyof typeof EDIT_WARNINGS;
  onConfirm: () => void;
};

export const ProductEditPrompt = ({ status, onConfirm }: ProductEditPromptProps) => {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const descriptionId = useId();

  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-slate-600">{STATUS_LABELS[status]} · Режим просмотра</p>
      <Button
        type="button"
        variant="outline"
        size="small"
        onClick={() => dialog.current?.showModal()}
      >
        <IconPencil size={16} aria-hidden="true" />
        Редактировать
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        className="m-auto w-11/12 max-w-md rounded-xl bg-white p-6 text-foreground shadow-xl backdrop:bg-slate-900/40"
      >
        <h2 id={titleId} className="text-xl font-semibold">
          Редактировать карточку?
        </h2>
        <p id={descriptionId} className="mt-3 text-sm leading-relaxed text-slate-600">
          {EDIT_WARNINGS[status]}
        </p>
        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            size="small"
            variant="outline"
            onClick={() => dialog.current?.close()}
          >
            Отмена
          </Button>
          <Button
            type="button"
            size="small"
            onClick={() => {
              dialog.current?.close();
              onConfirm();
            }}
          >
            Продолжить редактирование
          </Button>
        </div>
      </dialog>
    </div>
  );
};
