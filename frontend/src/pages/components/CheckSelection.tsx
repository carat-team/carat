import { productsApi } from '@/api/products';
import { Button, Card } from '@/components/ui';
import type { Nullable } from '@/types/common';
import { IconChevronDown, IconPlayerPlay } from '@tabler/icons-react';
import { useEffect, useId, useState } from 'react';
import { useController, useForm } from 'react-hook-form';
import { CHECK_LABELS } from './checkResults.constants';

type CheckSelectionProps = {
  running: boolean;
  loadingHistory: boolean;
  onRun: (checkIds: string[]) => Promise<void>;
};

export const CheckSelection = ({ running, loadingHistory, onRun }: CheckSelectionProps) => {
  const [available, setAvailable] = useState<Nullable<string[]>>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const panelId = useId();
  const { control, handleSubmit, reset } = useForm<{ checkIds: string[] }>({
    defaultValues: { checkIds: [] },
  });

  const {
    field: { value: selected, onChange },
  } = useController({
    control,
    name: 'checkIds',
    rules: { validate: (ids) => ids.length > 0 },
  });

  useEffect(() => {
    const controller = new AbortController();
    productsApi
      .getCheckIds(controller.signal)
      .then((checkIds) => {
        if (controller.signal.aborted) return;
        reset({ checkIds });
        setAvailable(checkIds);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [attempt, reset]);

  if (failed) {
    return (
      <Card className="flex flex-wrap items-center gap-3">
        <p role="alert">Не удалось загрузить список проверок.</p>
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setFailed(false);
            setAttempt((value) => value + 1);
          }}
        >
          Повторить
        </Button>
      </Card>
    );
  }
  if (!available) return <p role="status">Загрузка списка проверок…</p>;
  if (!available.length) return <Card role="status">Нет доступных проверок.</Card>;

  const allSelected = selected.length === available.length;
  const toggleCheck = (id: string) => {
    onChange(selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id]);
  };

  return (
    <Card as="form" onSubmit={handleSubmit(({ checkIds }) => onRun(checkIds))}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          className="flex cursor-pointer items-center gap-2 font-semibold"
          aria-expanded={expanded}
          aria-controls={panelId}
          onClick={() => setExpanded(!expanded)}
        >
          Выбор проверок
          <span
            className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium"
            aria-live="polite"
          >
            {selected.length} из {available.length}
          </span>
          <IconChevronDown aria-hidden="true" className={expanded ? 'rotate-180' : ''} />
        </button>
        <Button
          type="submit"
          className="px-5"
          disabled={running || loadingHistory || !selected.length}
        >
          <IconPlayerPlay aria-hidden="true" />
          {running ? 'Выполняются проверки…' : 'Запустить проверки'}
        </Button>
      </div>
      <fieldset
        id={panelId}
        hidden={!expanded}
        disabled={running}
        className="mt-4 min-w-0 border-t border-slate-200 pt-3"
      >
        <legend className="sr-only">Проверки для запуска</legend>
        <button
          type="button"
          className="cursor-pointer text-sm font-medium text-sky-700 hover:underline disabled:opacity-50"
          onClick={() => onChange(allSelected ? [] : available)}
        >
          {allSelected ? 'Снять все' : 'Выбрать все'}
        </button>
        <div className="mt-2 grid gap-x-4 sm:grid-cols-2 lg:grid-cols-3">
          {available.map((id) => (
            <label
              key={id}
              className="flex cursor-pointer items-center gap-2 py-2 text-sm wrap-anywhere"
            >
              <input
                type="checkbox"
                className="accent-action size-4 shrink-0"
                checked={selected.includes(id)}
                onChange={() => toggleCheck(id)}
              />
              {CHECK_LABELS[id] ?? id}
            </label>
          ))}
        </div>
      </fieldset>
      {!selected.length && (
        <p className="mt-2 text-sm text-red-700" role="alert">
          Выберите хотя бы одну проверку.
        </p>
      )}
    </Card>
  );
};
