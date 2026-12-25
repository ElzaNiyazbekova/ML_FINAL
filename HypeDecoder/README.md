# HypeDecoder

Веб-приложение для поиска косметики и анализа состава. Python обслуживает API и модели, React показывает интерфейс, PostgreSQL хранит пользователей и результаты.

## Запуск

Нужен Docker с Compose v2. Из каталога `HypeDecoder`:

```sh
cp .env.example .env
```

Укажите уникальный `POSTGRES_PASSWORD` в `.env`. При повторном запуске существующей базы сохраните прежний пароль.

```sh
docker compose up --build
```

Интерфейс — http://localhost:5186, API — http://localhost:8012/docs. Остановка с сохранением базы — `docker compose down`.

Каталог импортируется из локальных файлов при запуске. Для K-beauty нужны `data/external/kbeauty_2024_2026/{sources,features}.csv`. Для Sephora нужны `data/labeled/products_labeled_v3.csv` и `data/interim/ingredient_features.csv`. Для разбивки отзывов по типу кожи используется `data/interim/reviews_by_skin_type.csv`. Данные не входят в Git. При отсутствии всех каталогов импорт останавливается.

## Структура

| Каталог | Назначение |
| --- | --- |
| `frontend/` | Интерфейс React и его тесты |
| `src/` | API, хранение, обработка данных, модели и рекомендации |
| `models/` | Сохранённые модели |
| `data/` | Локальные данные, исключённые из Git |
| `tests/` | Тесты Python |
| `notebooks/` | Подготовка исторических данных |
| `reports/` | Оценка моделей и описание данных |
| `docs/` | Правила оценки и сценарии рекомендаций |
| `scripts/` | Вспомогательный сбор данных |
| `app/` | Консольный пример рекомендаций |

## Модели и данные

Веб-API по умолчанию использует `models/unified_v3_2.joblib`. Путь можно изменить через `MODEL_PATH` в `.env`. Загружайте только доверенные совместимые файлы joblib. Модель v6 и её оценка находятся в `models/v6/` и [отчёте](reports/nlp_verdict.md). v6 использует тексты отзывов, поэтому её нельзя подставить вместо v3.2 в API без изменения входных данных.

Для обучения и проверки v6 нужны `data/labeled/products_labeled_v2.csv`, `data/labeled/products_labeled_v4.csv` и `data/interim/reviews_clean.parquet`. Команда `python -m src.models.train_nlp` перезаписывает модель v6 и метрики. Подготовка данных описана в `notebooks/02_data_preparation.ipynb`. Исходные CSV для ноутбука нужно получить отдельно.

## Подбор альтернатив на сайте

Сайт показывает до трёх товаров с оценкой Worth it в пределах бюджета. За ними может идти один товар Sephora без оценки с пометкой «Похожий состав, мало отзывов». Для него нужны минимум два общих ингредиента и сходство по индексу Жаккара от 10%. Сходство состава не учитывает концентрации ингредиентов.

## Локальная разработка

Python 3.13 и Node 24. Из `HypeDecoder` с активированным виртуальным окружением:

```sh
python -m pip install -r requirements-demo.txt
docker compose up -d --wait db
python -m src.store
python -m uvicorn src.demo_api:app --port 8012
```

В другом терминале:

```sh
cd frontend
npm ci
npm run dev -- --port 5186
```

Проверки из `HypeDecoder`:

```sh
python -m unittest discover -s tests
cd frontend
node --test *.test.mjs
npm run build
```

Тесты с PostgreSQL запускаются с `RUN_DB_TESTS=1` на подготовленной тестовой базе. Регистрация предназначена для локального демо. Перед публичным размещением нужны HTTPS, проверка email и защита входа от перебора.
