# Новые товары для сайта: заметка для Дастана

Здесь готовые данные: 77 новых товаров для каталога и 413 товаров, которые можно показывать как похожие. Сайт, API и Docker не менялись. Подключить данные нужно в коде сайта.

**До публичного запуска нужно разрешение магазинов.** Условия Senti Senti запрещают скрейпинг, условия остальных магазинов не проверены. Отзывы для 77 товаров собраны с других площадок, их источник в данных не записан. Для локальной демонстрации на защите используйте данные только локально, без открытой ссылки.

## Что в архиве

| Файл | Зачем |
| --- | --- |
| `data/new_products/site/catalog.json` | 77 товаров с экспериментальным вердиктом |
| `data/new_products/site/similar.json` | 413 товаров без вердикта, с составом и ценой |
| `data/new_products/site/alternatives.json` | Для каждого товара до трёх похожих из этих 413 |
| `models/v6_no_count_simple/nlp_verdict.joblib` | Простая модель, если сайт будет сам оценивать товары с 10–17 отзывами. Для 77 товаров вердикты уже посчитаны |
| `reports/new_products/dlya_dastana.md` | Эта заметка |

Распакуйте архив в папку `HypeDecoder`, пути сохранятся. Существующие файлы он не перезаписывает.

Текстов отзывов в файлах нет.

## Магазины

| Магазин (`source`) | Каталог, 77 | Похожие, 413 |
| --- | ---: | ---: |
| Senti Senti | 64 | 272 |
| Korean Skincare | 13 | 139 |
| Skincare by Alana | 0 | 1 |
| Peach & Lily | 0 | 1 |

Чтобы скрыть магазин, отфильтруйте товары по `source`. Без Senti Senti останется 13 товаров в каталоге и 141 похожий.

## Как показывать

**77 товаров каталога.** Вердикт в поле `verdict`: 61 Worth it и 16 Mixed or Overhyped. Рядом нужна пометка «экспериментально, точность не измерена». Две версии модели разошлись на 22 товарах из 77. Не предлагайте эти товары как проверенную замену Worth it.

**413 похожих товаров.** `verdict` пустой. Подпись: «похожий состав, недостаточно отзывов». Нельзя писать, что они лучше или что это Worth it.

**Порядок в альтернативах:** сначала товары Sephora с вердиктом Worth it, как сейчас, затем отдельным блоком похожие новые товары.

## Поля

Товары в `catalog.json` и `similar.json` имеют те же поля, что и в `src/product_snapshot.py`, и дополнительные:

- `url`: страница товара в магазине
- `verdict_status`: `experimental` или `not_enough_reviews`
- `review_count`: сколько отзывов собрано
- `probability_flagged`: вероятность Mixed or Overhyped, только в каталоге
- `verdict_stability`: доля повторных выборок отзывов с тем же вердиктом, только в каталоге. У 19 товаров она ниже 0,9
- `ingredients_incomplete`: в списке состава санскрина нет UV-фильтра. Таких 4, в альтернативы они не попали

В `alternatives.json` ключ — `id` товара, который смотрит пользователь. Значение — до трёх записей: `id` из `similar.json`, `overlap` (доля общих ингредиентов), `match_level`, `shared`, `price`, `price_change` (минус значит дешевле).

```python
import json
from pathlib import Path

SITE = Path("data/new_products/site")
HIDDEN_SHOPS = set()  # например {"Senti Senti"}
similar = {p["id"]: p for p in json.loads((SITE / "similar.json").read_text(encoding="utf-8"))}
links = json.loads((SITE / "alternatives.json").read_text(encoding="utf-8"))


def new_similar(product_id):
    return [{**similar[a["id"]], **a} for a in links.get(product_id, [])
            if similar[a["id"]]["source"] not in HIDDEN_SHOPS]
```

## Что поменять в коде сайта

1. `src/store.py`: `active_product` пропускает только `source == "Sephora"`, а импорт берёт товары только из `product_snapshot.build()`. Без изменений 77 товаров не появятся.
2. `src/demo_api.py`, `/api/predict`: для товара из каталога сайт ищет отзывы Sephora. Для 77 товаров он вернёт ошибку 422. Берите готовый вердикт из `catalog.json`.
3. `src/demo_api.py`, `/alternatives`: анализ с версией, отличной от v6, даёт ошибку 409. Это затронет товары, оценённые простой моделью. Сюда же добавьте `new_similar(...)`.
4. `src/library_api.py`: `display_label` превращает Mixed or Overhyped в Overhyped. Для честного показа это нужно убрать.
5. `frontend/src/Alternatives.tsx`: у новых товаров нет `worth`, `positive` и `rating`. Показывайте для них пометку вместо процентов. У 70 из 413 не указан объём.

## Чего ожидать

- Похожий новый товар есть у 280 из 1 621 товара Sephora на сайте и у 74 из 77 новых.
- Из 929 товаров Sephora, которые v6 на сайте относит к Mixed or Overhyped, он есть у 156. Близкое совпадение (от 0,30) только у 9, у остальных частичное (от 0,20).
- У остальных новый блок не показывайте.
- Цены Sephora исторические, цены новых товаров собраны 24 декабря 2026 года, часть пересчитана из евро по среднему курсу. Разница в цене примерная, объёмы могут отличаться.
- У 77 товаров цена и объём взяты с площадки, где собраны отзывы. По ссылке магазина цена другая, иногда и объём.

## Что должно быть у вас уже

Эти файлы Git не передаёт, потому что папка `data/` в `.gitignore`. Если сайт у вас уже запускался с каталогом Sephora и альтернативами, они есть:

- `data/labeled/products_labeled_v3.csv`
- `data/interim/ingredient_features.csv`
- `data/interim/reviews_by_skin_type.csv`
- `data/interim/reviews_clean.parquet` (214 МБ)
- `data/processed/product_info.csv` (без него альтернатив Sephora не будет)

Три файла из `data/new_products/site/` Git тоже не передаст, поэтому они в архиве. Модель Git не игнорирует, но её ещё не закоммитили.

`data/interim/cv_folds_v2.csv` в проекте у Арсена нет. Сайт без него работает, но не исключает варианты одного товара по группе.

## Код, изменённый сегодня

Сайт загружает пять изменённых файлов: `src/features/category_rubrics.py`, `src/features/formula_patterns.py`, `src/models/train_v4.py`, `src/preprocessing/ingredients_parser.py`, `src/recommender/similarity.py`. Это упрощение кода, для сайта оно **не обязательно**. Версия с GitHub даёт те же прогнозы обеих моделей на пробном товаре, тот же разбор всех 4 092 составов и то же сходство.

Не копируйте эти пять файлов отдельно. С ними связаны `src/models/train_nlp.py`, `src/models/predict_nlp.py` и `src/recommender/evidence.py`, поэтому все восемь должны прийти вместе через Git.

## Что не отправлять

- `.env` с паролями и ключами
- `data/new_products/collected/` с текстами собранных отзывов
- `archive/` с листами разметки, там тоже тексты отзывов
- `backups/` и `.cache/`
- `models/v6_no_count/`, это старый вариант

Пересобрать файлы: `python3 -m src.new_products.site_data` из папки `HypeDecoder`.
