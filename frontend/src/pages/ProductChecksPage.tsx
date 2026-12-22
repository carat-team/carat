import type { Nullable } from '@/types/common';
import { productErrorMessage, productsApi, type CheckResult, type CheckRun } from '@/api/products';
import { Button, Card, Container } from '@/components/ui';
import { useEffect, useState } from 'react';
import { IconArrowLeft, IconFileDescription, IconPlayerPlay } from '@tabler/icons-react';
import { useLocation } from 'wouter';
import { ProductModeration } from './components/ProductModeration';
import { CheckResults } from './components/CheckResults';

import { CHECK_DATE_FORMAT } from './components/checkResults.constants';

type ProductChecksPageProps = {
  productId: string;
  isAdmin: boolean;
};

export const ProductChecksPage = ({ productId, isAdmin }: ProductChecksPageProps) => {
  const [, navigate] = useLocation();
  const [history, setHistory] = useState<Nullable<CheckRun[]>>(null);
  const [selectedId, setSelectedId] = useState('');
  const [latestResults, setLatestResults] = useState<Nullable<CheckResult[]>>(null);
  const [running, setRunning] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    productsApi
      .getCheckHistory(productId, controller.signal)
      .then((runs) => {
        if (!controller.signal.aborted) setHistory(runs);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setHistory([]);
        setErrorMessage(productErrorMessage(error, 'Не удалось загрузить историю проверок.'));
      });
    return () => controller.abort();
  }, [productId]);

  const runChecks = async () => {
    setRunning(true);
    setErrorMessage('');
    try {
      const results = await productsApi.runChecks(productId);
      setLatestResults(results);
      setSelectedId('');
      try {
        const runs = await productsApi.getCheckHistory(productId);
        setHistory(runs);
        if (runs.length > 0) setLatestResults(null);
      } catch {
        setErrorMessage('Результаты получены, но историю не удалось обновить.');
      }
    } catch (error) {
      setErrorMessage(productErrorMessage(error, 'Не удалось запустить проверку карточки.'));
    } finally {
      setRunning(false);
    }
  };

  const selectedRun = history?.find(({ id }) => id === selectedId) ?? history?.[0];
  const title = selectedRun?.product.attributes.fullName;
  const results = latestResults ?? selectedRun?.results;
  const checkedPhotoCount = latestResults ? undefined : selectedRun?.product.photos?.length;

  return (
    <main className="min-h-0 flex-1 overflow-y-auto">
      <Container className="flex flex-col gap-5 py-7">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <h1 className="text-3xl font-semibold">Проверки карточки</h1>
            {title && <p className="text-sm wrap-anywhere text-slate-500">{title}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              className="px-4 hover:bg-slate-50"
              onClick={() => navigate('/')}
            >
              <IconArrowLeft size={18} aria-hidden="true" />
              Каталог
            </Button>
            <Button
              type="button"
              variant="outline"
              className="px-4 hover:bg-slate-50"
              onClick={() => navigate(`/product/${productId}/registration`)}
            >
              <IconFileDescription size={18} aria-hidden="true" />
              Открыть карточку
            </Button>
            <Button
              type="button"
              className="px-5"
              onClick={runChecks}
              disabled={running || history === null}
            >
              <IconPlayerPlay size={18} aria-hidden="true" />
              {running ? 'Выполняются проверки…' : 'Запустить проверки'}
            </Button>
          </div>
        </div>
        <ProductModeration isAdmin={isAdmin} productId={productId} running={running} />

        <Card className="flex flex-col gap-4">
          {history === null && <p role="status">Загрузка истории…</p>}
          {running && <p role="status">Проверяем сохранённую карточку…</p>}
          {errorMessage && (
            <p role="alert" className="text-sm text-red-700">
              {errorMessage}
            </p>
          )}
          {history?.length === 0 && !results && !errorMessage && (
            <p className="text-sm text-slate-500">У этой карточки пока нет проверок.</p>
          )}
          {history && history.length > 0 && (
            <label className="flex flex-wrap items-center gap-2 text-sm">
              История запусков
              <select
                className="rounded-md border border-slate-200 p-2"
                disabled={running}
                value={latestResults ? '' : (selectedRun?.id ?? '')}
                onChange={(event) => {
                  setLatestResults(null);
                  setSelectedId(event.target.value);
                }}
              >
                {latestResults && <option value="">Текущий результат</option>}
                {history.map((run) => (
                  <option key={run.id} value={run.id}>
                    {CHECK_DATE_FORMAT.format(new Date(run.checkedAt))}
                  </option>
                ))}
              </select>
            </label>
          )}
          {checkedPhotoCount !== undefined && (
            <div className="rounded-md bg-slate-50 p-3 text-sm text-slate-700">
              <p>Фото на момент проверки: {checkedPhotoCount}</p>
            </div>
          )}
          {results && (
            <CheckResults
              results={results}
              resultsByField={latestResults ? undefined : selectedRun?.resultsByField}
            />
          )}
        </Card>
      </Container>
    </main>
  );
};
