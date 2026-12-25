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

Каталог импортируется из локальных файлов при запуске. Для K-beauty нужны `data/external/kbeauty_2024_2026/{sources,features}.csv`. Для Sephora нужны `data/labeled/products_labeled_v3.csv` и `data/interim/ingredient_features.csv`. Для разбивки отзывов по типу кожи используется `data/interim/reviews_by_skin_type.csv`, для анализа отзывов — `data/interim/reviews_clean.parquet`. Данные не входят в Git. При отсутствии всех каталогов импорт останавливается.

## Структура

| Каталог | Назначение |
| --- | --- |
| `frontend/` | **Сайт:** интерфейс React и его тесты |
| `src/` | **Код Python:** API сайта, модели, обработка данных |
| `data/` | **Данные,** исключены из Git |
| `models/` | **Сохранённые модели** |
| `notebooks/` | **Ноутбуки** по порядку: подготовка данных, новые товары, графики |
| `reports/` | **Результаты:** метрики, отчёты, графики |
| `docs/` | Правила оценки и сценарии рекомендаций |
| `scripts/` | Отдельные команды: пример рекомендаций, проверка v6 на сайте |
| `tests/` | Тесты Python |
| `archive/` | Не используется сейчас: листы ручной разметки, просмотр MLflow |
| `backups/` | Локальные копии, исключены из Git |

### Где что искать

| Нужно | Где |
| --- | --- |
| API сайта | `src/demo_api.py`, `accounts.py`, `library_api.py`, `live_import.py`, `store.py`, `review_cache.py`, `product_snapshot.py` |
| Обучение модели v6 | `src/models/train_nlp.py`, прогноз — `src/models/predict_nlp.py` |
| Признаки и разбор состава | `src/features/`, `src/preprocessing/` |
| Похожие товары и корзина | `src/recommender/` |
| Сбор данных из магазинов | `src/data_collection/` |
| Новые товары (этап 7) | код `src/new_products/`, данные `data/new_products/`, отчёты `reports/new_products/` |
| Метрики v6 | [reports/nlp_verdict.md](reports/nlp_verdict.md) |

### Данные

| Каталог | Содержимое |
| --- | --- |
| `data/raw/`, `data/processed/` | Исходные файлы |
| `data/interim/` | Очищенные отзывы и составы Sephora |
| `data/labeled/` | Товары Sephora с вердиктом. v4 — для обучения, v3 — для сайта |
| `data/external/` | 500 товаров K-beauty |
| `data/new_products/` | Новые товары: `collected/` — собранные файлы, `scores/` — оценки моделей, `no_reviews/` — товары без отзывов |

### Модели

| Файл | Назначение |
| --- | --- |
| `models/v6/` | Основная модель, её использует сайт |
| `models/unified_v3_2.joblib` | Запасная модель только по составу, для `predict_nlp.py` |
| `models/v6_no_count_simple/` | Без числа отзывов, для новых товаров |
| `models/v6_no_count/` | Более ранний вариант, заменён предыдущим |

## Модели и данные

Веб-API использует `models/v6/nlp_verdict.joblib` вместе с текстами отзывов. Загружайте только доверенные совместимые файлы joblib. Оценка v6 — в [отчёте](reports/nlp_verdict.md).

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
