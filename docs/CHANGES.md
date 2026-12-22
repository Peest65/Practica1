# Журнал изменений (docs/CHANGES.md)

## Добавленные и изменённые компоненты
1. **Схема БД (`app.py` -> `init_db`)**: таблицы `polls`, `poll_options`, `poll_votes` с внешними ключами и каскадным удалением (`ON DELETE CASCADE`), ограничение `UNIQUE (poll_id, voter_nick)`.
2. **Валидация (`app.py` -> `validate_options`)**: проверка 2–4 непустых вариантов и отсутствия дубликатов без учёта регистра.
3. **Маршруты модуля опросов (`app.py`)**: `POST /posts/create`, `POST /polls/<id>/vote`, `POST /polls/<id>/edit`, `POST /polls/<id>/delete`.
4. **Шаблон интерфейса (`templates/index.html`)**: формы входа, публикации с опросом, голосования, редактирования и удаления опроса.
