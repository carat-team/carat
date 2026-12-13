# Контракт проверки происхождения фото с бэкендом (Taiga #125)

Детектор из [Taiga #99](https://taiga.nikdor.xyz/project/cogniflex/us/99) подключён в
[PR #38](https://github.com/carat-team/carat/pull/38). `image_origin` уже зарегистрирован
в `algorithms.get_checks()` и вызывается существующим методом проверки карточки.

## Вызов

1. Авторизуйтесь через `Authorization: Bearer <токен>` или настроенный `X-API-Key`.
2. Загрузите фото в `POST /api/products/{product_id}/photos` как `multipart/form-data`
   с полями `file` и `perspective`. Подробнее в [REST API](api.md).
3. Вызовите `POST /api/products/{product_id}/check` без тела и найдите в массиве
   объект с `check_id: "image_origin"`. Бэкенд сам загружает байты сохранённых фото.

```json
{
  "check_id": "image_origin",
  "status": "WARNING",
  "reason_code": "IMAGE_ORIGIN_AI_SIGNAL",
  "explanation": "Фото 1: найдены признаки ИИ-генерации, нужна ручная проверка",
  "field_refs": ["photos"],
  "algorithm_version": 2
}
```

| Статус | Код причины | Что означает |
|---|---|---|
| WARNING | IMAGE_ORIGIN_AI_SIGNAL | Первое фото с сильным сигналом. Порядковый номер начинается с 1. |
| REVIEW | IMAGE_ORIGIN_INCONCLUSIVE | Сильного сигнала нет, происхождение не установлено. |
| REVIEW | IMAGE_ORIGIN_UNSUPPORTED_PHOTO | Есть фото, которое не удалось обработать, а сильный сигнал на доступных фото не найден. |
| NOT_CHECKED | IMAGE_ORIGIN_NO_PHOTOS | Карточка без фото. |
| NOT_CHECKED | IMAGE_ORIGIN_WEIGHTS_MISSING | Готовый файл весов отсутствует. |
| ERROR | CHECK_CRASHED | Ошибка запуска, например повреждённый или подменённый файл весов. |

Бэкенд возвращает один результат на карточку, сохраняет его в истории
`GET /api/products/{product_id}/check/history` и включает в `resultsByField.photos`.
Номер фотографии входит в пояснение. Структурированного массива оценок для отдельных фото
и оценки вероятности в текущем API нет. Предупреждение предназначено для ручной модерации.

## Запуск

Поместите `community-forensics-frontier-int8.onnx` в `<WEIGHTS_DIR>/image_origin/`.
Модель анализирует пиксели и использует один поток CPU. Допустимы неподвижные JPEG, PNG и WebP, до 12 мегапикселей,
с короткой стороной от 224 px и соотношением сторон до 8:1.
Источник и SHA-256 весов указаны в [algorithms/README.md](../algorithms/README.md#photo-origin-taiga-99).

Версия 2 возвращает `WARNING`, если выход модели `logit >= 1.359375`. Это технический порог
детектора. Значение `REVIEW / IMAGE_ORIGIN_INCONCLUSIVE` оставляет происхождение неопределённым.
