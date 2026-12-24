import type { CheckResult } from '@/api/products';
import { CHECK_FIELD_LABELS, CHECK_LABELS, CHECK_STATUS_LABELS } from './checkResults.constants';

type CheckResultsProps = {
  results: CheckResult[];
  resultsByField?: Record<string, CheckResult[]>;
};

export const CheckResults = ({ results, resultsByField }: CheckResultsProps) => {
  const groups = resultsByField
    ? Object.entries(resultsByField).map(([field, checks]) => ({
        id: field,
        title: CHECK_FIELD_LABELS[field] ?? field,
        checks,
      }))
    : [];
  const otherChecks = resultsByField
    ? results.filter((result) => result.field_refs.length === 0)
    : results;

  if (otherChecks.length > 0) {
    groups.push({
      id: '',
      title: resultsByField ? 'Проверки без привязки к полю' : 'Результаты запуска',
      checks: otherChecks,
    });
  }

  return (
    <div className="space-y-5">
      {results.length === 0 && <p className="text-sm text-slate-500">Результатов пока нет.</p>}
      {groups.map(({ id, title, checks }) => (
        <section key={id} className="rounded-md border border-slate-200 p-4">
          <h2 className="mb-2 font-semibold">{title}</h2>
          {checks.length === 0 && (
            <p className="text-sm text-slate-500">Для этого поля нет результатов.</p>
          )}
          <ul className="divide-y divide-slate-200">
            {checks.map((check) => (
              <li key={check.check_id} className="space-y-1 py-2 text-sm">
                <p className="font-medium">
                  {CHECK_STATUS_LABELS[check.status]} ·{' '}
                  {CHECK_LABELS[check.check_id] ?? check.check_id}
                </p>
                <p>{check.explanation}</p>
                {!resultsByField && check.field_refs.length > 0 && (
                  <p className="text-xs text-slate-500">
                    Поля:{' '}
                    {check.field_refs.map((field) => CHECK_FIELD_LABELS[field] ?? field).join(', ')}
                  </p>
                )}
                <p className="text-xs wrap-anywhere text-slate-500">
                  {check.check_id} · {check.reason_code}
                </p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
};
