"""Build the reproducible perfumery volume research notebook."""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NOTEBOOK_PATH = HERE / "perfumery_volume_research.ipynb"


def markdown(source: str) -> dict[str, object]:
    return {"cell_type": "markdown", "metadata": {}, "source": source.strip() + "\n"}


def code(source: str) -> dict[str, object]:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": source.strip() + "\n",
    }


cells = [
    markdown(
        """
# Проверка объёма парфюмерии: baseline и алгоритм CARAT

## 1. Цель исследования

Проверка определяет, противоречит ли количество в полном наименовании товара структурированному атрибуту объёма.
Положительный класс для будущей оценки качества - подтверждённое противоречие.

Используемые поля:

- `Полное наименование товара (2478)`;
- `Заявленный объем (2716)`;
- `Тип (2716)` - единица измерения;
- `Код товара` и Excel-строка - только для воспроизводимой идентификации.

`PASS` означает подтверждённое алгоритмом совпадение, `WARNING` - найденное противоречие, `REVIEW` - недостаточно
оснований для автоматического решения, `NOT_CHECKED` - объём не найден или отсутствуют входные данные. Поэтому
`NOT_CHECKED` нельзя считать совпадением.

В исследовании сравниваются простой baseline, действующий алгоритм CARAT и консервативная политика для наборов.
Консервативная политика не изменяет рабочий алгоритм: она отправляет рассчитанные наборы на ручную проверку,
поскольку доступные данные не объясняют, относится атрибут к одному флакону или ко всему набору.
"""
    ),
    code(
        """
from __future__ import annotations

import json
import os
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
import pandas as pd
from IPython.display import Markdown, display

%matplotlib inline

NOTEBOOK_DIR = Path.cwd()
REPO_ROOT = NOTEBOOK_DIR.parents[2]
ALGORITHMS_SRC = REPO_ROOT / "algorithms" / "src"
if str(ALGORITHMS_SRC) not in sys.path:
    sys.path.insert(0, str(ALGORITHMS_SRC))
if str(NOTEBOOK_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOK_DIR))

from research import (
    METHODS,
    NAME_COLUMN,
    PRODUCT_CODE_COLUMN,
    SEED,
    UNIT_COLUMN,
    VALUE_COLUMN,
    audit_catalog,
    benchmark_methods,
    confirmed_mask,
    coverage_table,
    dataframe_sha256,
    evaluate_all,
    label_review_table,
    mass_analysis_table,
    mass_scope_mask,
    preliminary_quality_from_labels,
    prepare_manual_sample,
    quality_from_labels,
    read_catalog,
    read_label_dataset,
    source_sha256,
    validate_label_dataset,
)

np.random.seed(SEED)
DATA_ENV = "CARAT_VOLUME_XLSX"
LABELS_ENV = "CARAT_VOLUME_LABELS"
EXPECTED_SOURCE_SHA256 = "b61beb88700415d53b9159f519eadff852a17b26ec58b4064dc943c9a43a48bd"
EXPECTED_LABELS_SHA256 = "7111e30fd2f97ceb618317bc9cc5780ac6cb255bf68aeee4d8f69b4bb689c614"
EXPECTED_SPLIT_SHA256 = "5d3f75dc598c3b72a89b04b38afb9da67059cbfe1989779a60cc26b3702d941f"
if not os.environ.get(DATA_ENV):
    raise FileNotFoundError(
        f"Укажите исходную XLSX через переменную {DATA_ENV}. Исходные данные не хранятся в Git."
    )
DATA_XLSX = Path(os.environ[DATA_ENV]).resolve()
if not os.environ.get(LABELS_ENV):
    raise FileNotFoundError(
        f"Укажите использованную разметку через переменную {LABELS_ENV}. "
        "Пустой шаблон не воспроизводит опубликованные результаты."
    )
LABELS_CSV = Path(os.environ[LABELS_ENV]).resolve()
OUTPUT_DIR = NOTEBOOK_DIR / "outputs"
RESULTS_DIR = NOTEBOOK_DIR / "results"
OUTPUT_DIR.mkdir(exist_ok=True)
RESULTS_DIR.mkdir(exist_ok=True)

environment = pd.DataFrame(
    [
        ("Дата запуска UTC", datetime.now(UTC).isoformat()),
        ("Random seed", SEED),
        ("Python", sys.version.split()[0]),
        ("pandas", pd.__version__),
        ("NumPy", np.__version__),
        ("matplotlib", matplotlib.__version__),
        ("openpyxl", openpyxl.__version__),
        ("ОС", platform.platform()),
    ],
    columns=["Параметр", "Значение"],
)
display(environment)
"""
    ),
    markdown(
        """
## 2. Источник и аудит данных

Исходная книга читается без изменения. В отчёте фиксируются имя, размер и SHA-256. Количество строк относится к
фактически прочитанному листу. Результаты старого алгоритма не используются как эталонная разметка.

Аудит отдельно считает пропуски, дубли входной тройки, русские и латинские единицы, десятичные точки и запятые,
несколько количеств, наборы, массу, посторонние числа и некорректные атрибуты.
"""
    ),
    code(
        """
source_info = {
    "file_name": DATA_XLSX.name,
    "size_bytes": DATA_XLSX.stat().st_size,
    "sha256": source_sha256(DATA_XLSX),
}
if source_info["sha256"] != EXPECTED_SOURCE_SHA256:
    raise ValueError(
        f"SHA-256 исходной XLSX не совпадает: {source_info['sha256']} != {EXPECTED_SOURCE_SHA256}"
    )
frame = read_catalog(DATA_XLSX)
source_info["rows"] = len(frame)
source_info["columns"] = list(frame.columns)
display(pd.DataFrame([source_info]))
display(frame.head(5))
"""
    ),
    markdown(
        """
## 3. Сравниваемые методы

### A. Простой baseline

Baseline извлекает одно явно записанное скалярное количество с поддерживаемой единицей, нормализует `л` в `мл`
и сравнивает с положительным скалярным атрибутом. Наборы, несколько количеств, масса, неизвестная единица и
некорректный атрибут направляются на ручную проверку. Если объём не найден, результат `NOT_CHECKED`.

### B. Текущий алгоритм CARAT

Используется неизменённый `carat_algorithms.text.volume.checker.check_volume`. Он поддерживает русские и латинские
единицы, дробные значения, составные значения атрибута, наборы, явные суммы, несколько количеств, массу,
неполные единицы и известные неоднозначные записи.

### C. Консервативная политика наборов

Найден конкретный риск: текущий алгоритм рассчитывает суммарный объём набора, но источник не определяет семантику
атрибута 2716 для набора. Поэтому экспериментальная политика сохраняет все решения текущего алгоритма, кроме
`VOLUME_SET_MATCH` и `VOLUME_SET_MISMATCH`, которые переводит в `REVIEW`. Без ручной разметки это нельзя называть
улучшением качества; можно оценить только изменение покрытия и маршрутизации.
"""
    ),
    code(
        """
predictions = evaluate_all(frame)
row_audit, audit_summary = audit_catalog(frame, predictions)
coverage = coverage_table(predictions)
display(audit_summary)
display(coverage)

status_rows = []
reason_rows = []
for method in METHODS:
    status_counts = predictions[f"{method}_status"].value_counts(dropna=False)
    status_rows.extend(
        {"method": method, "status": status, "count": int(count)}
        for status, count in status_counts.items()
    )
    reason_counts = predictions[f"{method}_rule"].value_counts(dropna=False)
    reason_rows.extend(
        {"method": method, "rule": rule, "count": int(count)}
        for rule, count in reason_counts.items()
    )
status_distribution = pd.DataFrame(status_rows)
reason_distribution = pd.DataFrame(reason_rows)
display(status_distribution)
display(reason_distribution.sort_values(["method", "count"], ascending=[True, False]).head(40))
"""
    ),
    markdown(
        """
## 4. Покрытие и причины отказа

Автоматическое решение - только `PASS` или `WARNING`. `REVIEW` и `NOT_CHECKED` показываются отдельно и не
исчезают из знаменателя. Эти графики описывают поведение методов на каталоге, но не качество: для precision,
recall и F1 нужна независимая ручная разметка.
"""
    ),
    code(
        """
coverage_plot = coverage.set_index("method")[[
    "automatic_share", "manual_review_share", "not_checked_share"
]]
coverage_plot.plot(kind="bar", stacked=True, figsize=(9, 4), color=["#4C78A8", "#F2CF5B", "#BAB0AC"])
plt.title("Покрытие и отказ от автоматического решения")
plt.xlabel("Метод")
plt.ylabel("Доля строк")
plt.ylim(0, 1)
plt.xticks(rotation=0)
plt.legend(["Автоматически", "Ручная проверка", "Не проверено"])
plt.tight_layout()
plt.show()

not_decided = reason_distribution.loc[
    reason_distribution["rule"].str.contains("NOT_FOUND|MISSING|INVALID|UNKNOWN|AMBIGUOUS|MULTIPLE|DIMENSION|SET")
]
for method in METHODS:
    subset = not_decided.loc[not_decided["method"] == method].nlargest(10, "count")
    if subset.empty:
        continue
    subset.plot(kind="barh", x="rule", y="count", legend=False, figsize=(9, 4))
    plt.title(f"Основные причины REVIEW и NOT_CHECKED: {method}")
    plt.xlabel("Число строк")
    plt.ylabel("Причина")
    plt.gca().invert_yaxis()
    plt.tight_layout()
    plt.show()
"""
    ),
    markdown(
        """
## 5. Производительность

Все методы получают одинаковые первые 10 000 строк уже загруженного DataFrame. Измеряется полный вызов проверки
имени и атрибута, но не чтение XLSX. Каждый метод выполняется пять раз. Сравнение относится к текущему компьютеру
и не переносится на сервер без повторного измерения.
"""
    ),
    code(
        """
benchmark = benchmark_methods(frame, repeats=5, batch_size=10_000)
benchmark_summary = benchmark.groupby("method", as_index=False).agg(
    repetitions=("repeat", "count"),
    processed_rows_per_repeat=("processed_rows", "first"),
    median_seconds=("seconds", "median"),
    min_seconds=("seconds", "min"),
    max_seconds=("seconds", "max"),
    median_ms_per_row=("milliseconds_per_row", "median"),
)
display(benchmark)
display(benchmark_summary)
benchmark_summary.plot(kind="bar", x="method", y="median_ms_per_row", legend=False, figsize=(8, 4))
plt.title("Медианное время обработки одной строки")
plt.xlabel("Метод")
plt.ylabel("мс на строку")
plt.xticks(rotation=0)
plt.tight_layout()
plt.show()
"""
    ),
    markdown(
        """
## 6. Выборка и предварительная разметка

Подходящей независимой ручной разметки в доступных материалах не найдено. Создаётся воспроизводимая выборка из
300 уникальных сочетаний имени, значения и единицы. Она включает обычные строки, кандидаты на противоречие,
наборы, несколько количеств, массу, некорректные атрибуты, `REVIEW` и `NOT_CHECKED`.

Файл `manual_labels.csv` не содержит предсказаний. Текущие метки в нём предварительно предложены ИИ и не
являются независимой ручной разметкой. Все они имеют `human_confirmed=False`. Человек проверяет:

- `gold_label`: `contradiction`, `consistent`, `ambiguous` или `insufficient_data`;
- `gold_comment`: обоснование решения;
- `human_confirmed`, `reviewer`, `reviewed_at`.

Предсказания, причина отбора и split хранятся отдельно в `sample_predictions.csv`. Дубли одной входной тройки
получают общий `split_group`; группа не может попасть одновременно в validation и test. Validation разрешено
использовать для разработки правил. Test открывается только для окончательной оценки и не используется для
изменения правил после просмотра результатов. Существующий файл разметки никогда не перезаписывается.

### Методология и ограничения

Основная бинарная оценка относится к объёму. Строки с единицами массы `г`, `мг` и `кг` из неё исключаются и
анализируются отдельно. Это выбранная область исследования, а не согласованное уточнение требований R5. Массу и
объём нельзя переводить друг в друга без плотности.

Метки предложены ИИ и сохраняют `human_confirmed=False`; независимого подтверждения человеком нет. Поэтому
precision, recall и F1 являются предварительной оценкой. В бинарные метрики входят только `contradiction` и
`consistent`; `ambiguous` и `insufficient_data` учитываются отдельно. Выборка обогащена сложными случаями и не
оценивает распространённость ошибок во всём каталоге. Validation используется для разработки, test только для
оценки. Алгоритмы и метки по результатам test не меняются. Семантика атрибута объёма для наборов отдельно не
подтверждена. Benchmark относится к текущему компьютеру.
"""
    ),
    code(
        """
labels_template, sample_predictions = prepare_manual_sample(frame, predictions, row_audit, sample_size=300)
labels_path = LABELS_CSV
labels_hash_before = source_sha256(labels_path)
if labels_hash_before != EXPECTED_LABELS_SHA256:
    raise ValueError(
        f"SHA-256 разметки не совпадает: {labels_hash_before} != {EXPECTED_LABELS_SHA256}"
    )
labels = read_label_dataset(labels_path)
sample_predictions_path = OUTPUT_DIR / "sample_predictions.csv"
sample_predictions.to_csv(sample_predictions_path, index=False, encoding="utf-8-sig")
split_sha256 = dataframe_sha256(
    sample_predictions, ["sample_id", "split", "split_group"]
)
if split_sha256 != EXPECTED_SPLIT_SHA256:
    raise ValueError(
        f"SHA-256 split не совпадает: {split_sha256} != {EXPECTED_SPLIT_SHA256}"
    )
label_audit = validate_label_dataset(labels, labels_template, sample_predictions)
label_review = label_review_table(labels, sample_predictions)
label_distribution = (
    label_review.groupby(["split", "gold_label", "volume_scope"], as_index=False).size()
)
display(label_audit)
display(label_distribution)
display(sample_predictions.groupby(["stratum", "split"], as_index=False).size())
print("Строк в разметке:", len(labels))
print("Уникальных sample_id:", labels["sample_id"].nunique())
print("SHA-256 разметки до расчётов:", labels_hash_before)
"""
    ),
    markdown(
        """
## 7. Метрики качества и confusion matrix

Основные метрики рассчитаны для объёма без строк с массой. Положительное предсказание - `WARNING`. Статусы
`REVIEW` и `NOT_CHECKED` не удаляются: для истинного противоречия они учитываются как FN, а для `consistent` как
TN, потому что метод не выдал предупреждение. Чтобы отказ от автоматического решения не выглядел равным `PASS`,
рядом с precision, recall и F1 показаны автоматическое покрытие и отдельные доли `REVIEW` и `NOT_CHECKED`.
"""
    ),
    code(
        """
preliminary_quality = preliminary_quality_from_labels(labels, sample_predictions)
final_quality = quality_from_labels(labels, sample_predictions)
mass_analysis = mass_analysis_table(labels, sample_predictions)
is_confirmed = confirmed_mask(labels)
confirmed_labels = labels.loc[is_confirmed]
excluded_counts = (
    label_review.loc[
        label_review["gold_label"].isin({"ambiguous", "insufficient_data"})
        | label_review["is_mass_scope"]
    ]
    .groupby(["split", "gold_label", "volume_scope"], as_index=False)
    .size()
)

print("Подтверждённых человеком строк:", len(confirmed_labels))
display(excluded_counts)
display(preliminary_quality[[
    "split", "method", "n", "TP", "FP", "FN", "TN", "precision", "recall", "f1",
    "automatic_decisions", "automatic_share", "manual_review", "manual_review_share",
    "not_checked", "not_checked_share",
]])

if not preliminary_quality.empty:
    figure, axes = plt.subplots(2, 1, figsize=(13, 9), sharex=True)
    metric_index = preliminary_quality.set_index(["split", "method"])
    metric_index[["precision", "recall", "f1", "automatic_share"]].plot(
        kind="bar", ax=axes[0]
    )
    axes[0].set_title("Предварительные метрики объёма и автоматическое покрытие")
    axes[0].set_ylabel("Доля")
    axes[0].set_ylim(0, 1.05)
    axes[0].legend(loc="lower left", ncol=4)
    metric_index[[
        "automatic_share", "manual_review_share", "not_checked_share"
    ]].plot(kind="bar", stacked=True, ax=axes[1], color=["#4C78A8", "#F2CF5B", "#BAB0AC"])
    axes[1].set_title("Маршрутизация решений на той же бинарной выборке")
    axes[1].set_xlabel("Split и метод")
    axes[1].set_ylabel("Доля")
    axes[1].set_ylim(0, 1.05)
    axes[1].legend(loc="lower left", ncol=3)
    plt.xticks(rotation=25, ha="right")
    plt.tight_layout()
    plt.show()

if final_quality.empty:
    display(Markdown(
        "**Окончательные метрики качества не рассчитаны:** строк с `human_confirmed=True` нет. "
        "Предварительные метрики выше основаны на метках ИИ и не заменяют ручную проверку."
    ))
else:
    display(final_quality)
    final_quality.set_index(["scope_policy", "split", "method"])[
        ["precision", "recall", "f1", "automatic_share"]
    ].plot(kind="bar", figsize=(13, 5))
    plt.title("Качество выявления подтверждённых противоречий")
    plt.xlabel("Метод")
    plt.ylabel("Значение метрики")
    plt.ylim(0, 1.05)
    plt.xticks(rotation=0)
    plt.tight_layout()
    plt.show()
    for row in final_quality.itertuples(index=False):
        matrix = np.array([[row.TN, row.FP], [row.FN, row.TP]])
        figure, axis = plt.subplots(figsize=(4, 4))
        axis.imshow(matrix, cmap="Blues")
        for row_index in range(2):
            for column_index in range(2):
                axis.text(column_index, row_index, matrix[row_index, column_index], ha="center", va="center")
        axis.set_title(f"Confusion matrix: {row.split}, {row.method}, n={row.n}")
        axis.set_xticks([0, 1], ["нет противоречия", "противоречие"])
        axis.set_yticks([0, 1], ["consistent", "contradiction"])
        axis.set_xlabel("Предсказание")
        axis.set_ylabel("Эталон")
        plt.tight_layout()
        plt.show()
"""
    ),
    markdown(
        """
## 8. Примеры расхождений и сложных случаев

Таблицы ниже показывают расхождения методов и спорные категории. FP и FN, рассчитанные по предварительным меткам,
также являются предварительными. Они не доказывают ошибку алгоритма до подтверждения человеком.
"""
    ),
    code(
        """
comparison_columns = [
    "excel_row", PRODUCT_CODE_COLUMN, NAME_COLUMN, VALUE_COLUMN, UNIT_COLUMN,
    "baseline_status", "baseline_rule", "current_status", "current_rule",
    "conservative_status", "conservative_rule",
]
method_disagreement = predictions.loc[
    (predictions["baseline_status"] != predictions["current_status"])
    | (predictions["current_status"] != predictions["conservative_status"])
]
display(method_disagreement[comparison_columns].head(40))

for category in ("has_decimal_comma", "has_decimal_point", "has_set_marker", "has_multiple_amounts", "has_mass", "has_number_without_supported_amount", "invalid_declared"):
    examples = predictions.loc[row_audit[category], comparison_columns].head(10)
    print(f"Категория {category}: {int(row_audit[category].sum())} строк")
    display(examples)

display(Markdown("**Случаи с массой, исключённые из основной бинарной оценки объёма:**"))
display(mass_analysis)
display(label_review.loc[label_review["is_mass_scope"]].head(30))
display(Markdown("**Предварительно неоднозначные случаи для ручной проверки:**"))
display(label_review.loc[label_review["gold_label"] == "ambiguous"].head(30))

if not preliminary_quality.empty:
    merged_errors = labels.merge(sample_predictions, on="sample_id", validate="one_to_one")
    merged_errors = merged_errors.loc[~is_confirmed]
    merged_errors = merged_errors.loc[~mass_scope_mask(merged_errors)]
    for split_name in ("validation", "test"):
        split_errors = merged_errors.loc[merged_errors["split"] == split_name]
        for method in METHODS:
            predicted_positive = split_errors[f"{method}_status"] == "WARNING"
            false_positive = split_errors.loc[
                (split_errors["gold_label"] == "consistent") & predicted_positive
            ]
            false_negative = split_errors.loc[
                (split_errors["gold_label"] == "contradiction") & ~predicted_positive
            ]
            print(
                f"Предварительная оценка объёма, {split_name}, {method}: "
                f"FP={len(false_positive)}, FN={len(false_negative)}"
            )
            display(false_positive.head(20))
            display(false_negative.head(20))
"""
    ),
    markdown(
        """
## 9. Сохранение результатов

CSV с карточками сохраняются только локально в `outputs/` и игнорируются Git. В `results/summary.json` нет
исходных названий товаров. Он содержит метаданные источника, аудит, покрытие, benchmark, предварительные метрики
по меткам ИИ и отдельное поле для окончательных метрик по подтверждённым строкам.
"""
    ),
    code(
        """
coverage.to_csv(OUTPUT_DIR / "method_coverage.csv", index=False, encoding="utf-8-sig")
status_distribution.to_csv(OUTPUT_DIR / "status_distribution.csv", index=False, encoding="utf-8-sig")
reason_distribution.to_csv(OUTPUT_DIR / "reason_distribution.csv", index=False, encoding="utf-8-sig")
audit_summary.to_csv(OUTPUT_DIR / "data_audit.csv", index=False, encoding="utf-8-sig")
benchmark.to_csv(OUTPUT_DIR / "benchmark_runs.csv", index=False, encoding="utf-8-sig")
predictions.to_csv(OUTPUT_DIR / "catalog_method_comparison.csv", index=False, encoding="utf-8-sig")
label_audit.to_csv(OUTPUT_DIR / "label_audit.csv", index=False, encoding="utf-8-sig")
label_distribution.to_csv(OUTPUT_DIR / "label_distribution.csv", index=False, encoding="utf-8-sig")
label_review.to_csv(OUTPUT_DIR / "preliminary_label_review.csv", index=False, encoding="utf-8-sig")
if not preliminary_quality.empty:
    preliminary_quality.to_csv(
        OUTPUT_DIR / "preliminary_quality_metrics.csv", index=False, encoding="utf-8-sig"
    )
if not final_quality.empty:
    final_quality.to_csv(OUTPUT_DIR / "quality_metrics.csv", index=False, encoding="utf-8-sig")

summary = {
    "research_version": 4,
    "seed": SEED,
    "source": source_info,
    "methods": list(METHODS),
    "data_audit": audit_summary.to_dict(orient="records"),
    "coverage": coverage.to_dict(orient="records"),
    "benchmark": benchmark_summary.to_dict(orient="records"),
    "manual_sample_rows": len(labels),
    "manual_labels_sha256": source_sha256(labels_path),
    "sample_predictions_sha256": source_sha256(sample_predictions_path),
    "split_sha256": split_sha256,
    "environment": environment.set_index("Параметр")["Значение"].to_dict(),
    "preliminary_label_provenance": "Метки предложены ИИ, human_confirmed=False",
    "label_audit": label_audit.to_dict(orient="records"),
    "label_distribution": label_distribution.to_dict(orient="records"),
    "excluded_label_counts": excluded_counts.to_dict(orient="records"),
    "mass_analysis_excluded_from_volume_metrics": mass_analysis.to_dict(orient="records"),
    "confirmed_labels": int(is_confirmed.sum()),
    "preliminary_quality_metrics_ai_proposed": preliminary_quality.to_dict(orient="records"),
    "final_quality_metrics_human_confirmed": final_quality.to_dict(orient="records"),
    "study_scope": {
        "primary_metrics": "volume_only_excludes_mass",
        "mass_policy": (
            "Случаи с г, мг и кг исключены из основных метрик и разобраны отдельно; "
            "это область исследования, а не согласованное уточнение R5"
        ),
    },
    "limitations": [
        "Метки предложены ИИ, human_confirmed=False; независимого подтверждения человеком нет",
        "Обогащённая выборка не оценивает частоту ошибок всего каталога",
        "Семантика атрибута объёма для наборов не подтверждена",
        "Benchmark относится только к текущему компьютеру",
    ],
}
(RESULTS_DIR / "summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
)

assert labels["sample_id"].is_unique
assert sample_predictions["sample_id"].is_unique
assert set(labels["sample_id"]) == set(sample_predictions["sample_id"])
assert source_sha256(labels_path) == labels_hash_before
assert int(coverage["rows"].nunique()) == 1
assert int(coverage["rows"].iloc[0]) == len(frame)
print("Финальные проверки согласованности выполнены.")
"""
    ),
    markdown(
        """
## 10. Вывод

Baseline и текущий алгоритм содержательно различаются. Baseline принимает автоматическое решение только для
одного явно указанного скалярного объёма. Текущий алгоритм дополнительно обрабатывает наборы, суммы, неполные
единицы, разные размерности и неоднозначные записи. Консервативная политика показывает цену отказа от
автоматического решения для наборов, но без ручной разметки нельзя утверждать, что она точнее.

Precision, recall и F1 показаны вместе с автоматическим покрытием, `REVIEW` и `NOT_CHECKED`. Это предварительная
оценка по меткам ИИ: все 300 строк имеют `human_confirmed=False`. Основные метрики относятся к объёму; 22 случая
с массой исключены и разобраны отдельно. Такой выбор задаёт область исследования и не уточняет требования R5.

После дополнительного разбора 15 предварительных меток изменены на `insufficient_data`, а два набора из
validation - на `contradiction`. Эти два набора дали baseline и консервативной политике по два FN: recall 0,9333
и F1 0,9655. Текущий алгоритм распознал оба противоречия: recall и F1 равны 1,0 на этой предварительной выборке.
Метрики test не изменились. Разделение validation/test сохранено, алгоритмы по результатам test не менялись.
"""
    ),
]

notebook = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {"name": "python", "version": "3.12"},
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

for cell_index, cell in enumerate(notebook["cells"]):
    cell["id"] = f"carat-volume-{cell_index:02d}"

NOTEBOOK_PATH.write_text(
    json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8"
)
print(NOTEBOOK_PATH)
