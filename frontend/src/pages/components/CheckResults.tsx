import type { CheckResult } from '@/api/products';

const STATUS_LABELS: Record<CheckResult['status'], string> = {
  PASS: 'Пройдена',
  WARNING: 'Предупреждение',
  REVIEW: 'Требует внимания',
  NOT_CHECKED: 'Не проверено',
  ERROR: 'Ошибка',
};

const FIELD_LABELS: Record<string, string> = {
  fullName: 'Наименование',
  tnVedCode: 'Группа ТН ВЭД',
  tnVedCode10: 'Код ТН ВЭД',
  gtin: 'GTIN',
  brand: 'Бренд',
  country: 'Страна производства',
  perfumeryType: 'Тип парфюмерии',
  volume: 'Объём',
  packageType: 'Тип упаковки',
  packMaterial: 'Материал упаковки',
  standardNumber: 'Технические регламенты',
  photos: 'Фотографии',
};

type CheckResultsProps = {
  results: CheckResult[];
  resultsByField?: Record<string, CheckResult[]>;
};

export const CheckResults = ({ results, resultsByField }: CheckResultsProps) => {
  const groups = resultsByField
    ? Object.entries(resultsByField).map(([field, checks]) => ({
        id: field,
        title: FIELD_LABELS[field] ?? field,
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
                  {STATUS_LABELS[check.status]} · {check.check_id}
                </p>
                <p>{check.explanation}</p>
                {!resultsByField && check.field_refs.length > 0 && (
                  <p className="text-xs text-slate-500">
                    Поля: {check.field_refs.map((field) => FIELD_LABELS[field] ?? field).join(', ')}
                  </p>
                )}
                <p className="text-xs text-slate-500">{check.reason_code}</p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
};
