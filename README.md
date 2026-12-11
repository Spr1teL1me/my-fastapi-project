# ToDo и Short URL на FastAPI

Два независимых сервиса. Каждый создаёт таблицу SQLite при запуске и предоставляет документацию Swagger UI.

| Сервис | Каталог | Swagger UI | База данных |
|---|---|---|---|
| ToDo | `todo_app/` | <http://localhost:8000/docs> | `data/todo.sqlite3` |
| Short URL | `shorturl_app/` | <http://localhost:8001/docs> | `data/shorturl.sqlite3` |

Переменная окружения `DATA_DIR` позволяет указать другой каталог для SQLite. В контейнерах используется `/app/data`.

## Запуск локально

Из корня проекта установите зависимости в виртуальное окружение Python 3.12.

```bash
python -m venv .venv
```

Для активации в PowerShell выполните `.\.venv\Scripts\Activate.ps1`, в Bash - `source .venv/bin/activate`. Затем установите зависимости.

```bash
python -m pip install -r todo_app/requirements.txt -r shorturl_app/requirements.txt
```

Запустите команды в двух терминалах с активированным окружением.

```bash
python -m uvicorn main:app --app-dir todo_app --port 8000
```

```bash
python -m uvicorn main:app --app-dir shorturl_app --port 8001
```

Команда `python verify.py` запускает оба приложения на свободных локальных портах и проверяет CRUD, валидацию, редирект, JSON со сведениями о ссылке и сохранение данных при повторном запуске Uvicorn. Проверка использует временные базы SQLite.

## Запуск через Docker

```bash
docker build -t todo-service:latest todo_app/
docker build -t shorturl-service:latest shorturl_app/

docker volume create todo_data
docker volume create shorturl_data

docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
```

## Проверка API

| Метод и путь | Результат |
|---|---|
| `POST /items` | `201`, задача с присвоенным ID. Поле `title` обязательно, `description` по умолчанию `null`, `completed` по умолчанию `false`. |
| `GET /items` | `200`, список задач. |
| `GET /items/{item_id}` | `200`, задача по ID. |
| `PUT /items/{item_id}` | `200`, полная замена полей задачи с сохранением ID. Поля принимаются по тем же правилам, что и при создании. |
| `DELETE /items/{item_id}` | `204`, задача удалена. |
| `POST /shorten` | `201`, JSON с `short_id` и абсолютным `short_url`. Принимаются абсолютные URL с `http` или `https`. |
| `GET /{short_id}` | `307`, редирект на полный URL. |
| `GET /stats/{short_id}` | `200`, JSON с `short_id` и `full_url`. |

Отсутствующая задача или ссылка возвращает `404`. Некорректное тело запроса возвращает `422`.

Примеры рассчитаны на Bash. В PowerShell те же запросы можно выполнить через Swagger UI.

```bash
curl -sS -X POST http://localhost:8000/items -H 'Content-Type: application/json' -d '{"title":"First task"}'
curl -sS http://localhost:8000/items
curl -sS -X POST http://localhost:8001/shorten -H 'Content-Type: application/json' -d '{"url":"https://example.com/long/path"}'

# Подставьте значение short_id из ответа POST /shorten.
short_id='ID_FROM_RESPONSE'
curl -i "http://localhost:8001/$short_id"
curl -sS "http://localhost:8001/stats/$short_id"
```

После запуска в Docker перезапустите контейнеры и повторите запросы с тем же `short_id`. В списке должна остаться созданная задача, а короткая ссылка должна по-прежнему перенаправлять на полный URL.

```bash
docker restart todo-service shorturl-service
curl --retry 5 --retry-connrefused -sS http://localhost:8000/items
curl --retry 5 --retry-connrefused -i "http://localhost:8001/$short_id"
curl -sS "http://localhost:8001/stats/$short_id"
```

## Публикация на Docker Hub

Создайте публичные репозитории образов `todo-service` и `shorturl-service` в своём аккаунте Docker Hub. В Bash замените `your-dockerhub-login` на логин.

```bash
hub_login='your-dockerhub-login'
docker login
docker build -t "$hub_login/todo-service:latest" todo_app/
docker build -t "$hub_login/shorturl-service:latest" shorturl_app/
docker push "$hub_login/todo-service:latest"
docker push "$hub_login/shorturl-service:latest"
```

Готовые образы для Linux x86-64 доступны на Docker Hub. Запустите их на хосте с Docker Engine.

- [`spritelime/todo-service:latest`](https://hub.docker.com/r/spritelime/todo-service)
- [`spritelime/shorturl-service:latest`](https://hub.docker.com/r/spritelime/shorturl-service)

```bash
docker volume create todo_data
docker volume create shorturl_data
docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data spritelime/todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data spritelime/shorturl-service:latest
```
