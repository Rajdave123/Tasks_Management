# Plain English Task API

A Django REST Framework API for creating and managing tasks. Clients can send structured task data or plain English such as “Remind me to pay rent on the 1st of every month”. The parser is an isolated rule-based function that can later be replaced with an LLM. Tasks support subtasks, breakdown, retry-safe creation, filtering, search, ordering, and pagination.

## Setup

Requirements: Python 3.10+ and a local PostgreSQL server. The project connects to PostgreSQL at `127.0.0.1:5432` by default.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

The defaults use database `task_mgmt`, user `postgres`, host `127.0.0.1`, and port `5432`. If your database has a different owner/login, override the connection details with `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`. Set your local PostgreSQL password in `POSTGRES_PASSWORD` before running migrations. For a real LLM integration, set `LLM_API_KEY` in the environment (for example `$env:LLM_API_KEY="..."` in PowerShell); never commit the key. The current rule-based parser does not require a key. `.env` is ignored by Git; Django does not load `.env` automatically.

## Task fields

`title` and `description` are required and cannot be blank. `completed` is a boolean (default `false`); `due_date` is an optional real `YYYY-MM-DD` date; `priority` is `low`, `medium`, or `high` (default `medium`). Responses also include `id`, optional `recurrence`, optional `parent`, `created_at`, and `updated_at`. Deleting a parent cascades to its subtasks. A subtask cannot have its own subtasks.

## Endpoints

All paths use the `/api` prefix. Example responses are abbreviated only where indicated. Error responses use `{ "error": { "code": "...", "message": "...", "details": [...] } }`; codes and messages are always strings.

### `GET /api/tasks/`

List tasks. Filter, search, ordering, and pagination can be combined. Supported filters: `completed`, `priority`, `due_date`, `parent`; search `title` and `description`; ordering `created_at`, `updated_at`, `due_date`, `priority`, `title` (prefix with `-` for descending). Page size is 10. A valid positive page number beyond the available results returns an empty `results` array; a malformed or nonpositive page returns the standard 400 error shape.

```http
GET /api/tasks/?priority=high&search=rent&ordering=due_date&page=1
```

Returns the standard paginated shape: `{"count":1,"next":null,"previous":null,"results":[{"id":1,"title":"Pay rent","description":"Monthly rent","completed":false,"due_date":"2026-12-01","priority":"high","recurrence":"monthly","parent":null,"created_at":"2026-11-13T10:00:00Z","updated_at":"2026-11-13T10:00:00Z"}]}`.

### `POST /api/tasks/`

Create one task. Optional `Idempotency-Key` header enables safe retries.

```json
{"title":"Pay rent","description":"Monthly rent","completed":false,"due_date":"2026-12-01","priority":"high"}
```

Returns `201 Created` with the task object. Repeating the same key and body replays the original response. Reusing a key with a different method, path, or body returns `422`.

### `GET /api/tasks/{id}/`, `PUT /api/tasks/{id}/`, `PATCH /api/tasks/{id}/`, `DELETE /api/tasks/{id}/`

Retrieve, replace, partially update, or delete a task. Example retrieval:

```http
GET /api/tasks/1/
```

Returns `200` with a task object (same shape as the list result). Replace with `PUT /api/tasks/1/` and a full create body; partially update with `PATCH /api/tasks/1/` and, for example, `{"completed":true}`. Both return `200` with the updated task. Delete with `DELETE /api/tasks/1/`; it returns an empty `204` response and cascades to children. A missing task returns `404` in the standard error shape.

Example validation error (`400`):

```json
{"error":{"code":"VALIDATION_ERROR","message":"Validation failed","details":[{"field":"title","issue":"must not be empty"}]}}
```

Impossible dates such as `2026-02-30` are rejected by Django REST Framework's date field.

### `POST /api/tasks/from-text/`

Request: `{"text":"Remind me to pay rent on the 1st of every month"}` with an optional `Idempotency-Key`. Returns `201` with the same task object shape. For example: `{"id":2,"title":"pay rent","description":"Remind me to pay rent on the 1st of every month","completed":false,"due_date":"2026-12-01","priority":"medium","recurrence":"monthly","parent":null,"created_at":"2026-11-13T10:00:00Z","updated_at":"2026-11-13T10:00:00Z"}`. The current parser infers the next first-of-month due date and `recurrence: "monthly"`.

The replaceable parser contract is `parse_task_text(text, today) -> {"title": str, "description": str, "due_date": date | None, "recurrence": str?}` in `tasks/ai.py`. The returned fields are validated by `TaskSerializer` before saving. Parser exceptions and invalid parser output return a `502` error response and save nothing.

### `GET /api/tasks/{id}/subtasks/`, `POST /api/tasks/{id}/subtasks/`

`GET /api/tasks/1/subtasks/` returns `200` with a JSON array of child task objects (empty if none). `POST /api/tasks/1/subtasks/` accepts task data such as `{"title":"Review bank balance","description":"Before rent payment"}`; the parent is set from the URL. It returns `201` with the created child task object. A subtask cannot be given children (`400`). Deleting the parent deletes all children.

### `POST /api/tasks/{id}/breakdown/`

Send `POST /api/tasks/1/breakdown/` with an optional empty JSON body and optional `Idempotency-Key`. It returns `201` with a JSON array of created child task objects. Children are generated by splitting the task title on “and” or commas, with a simple two-step fallback for an unsplittable title. All candidates are validated before any are saved; invalid output returns `400` and saves none. Successful retries replay the response without creating more rows. A subtask cannot be broken down (`400`).

## Checklist and hardening notes

The AI-generated checklist focused on happy paths and basic field validation. It missed retrying with a changed body under the same idempotency key, invalid dates, bad parser output, unknown task IDs, nested subtasks, and out-of-range pagination. EchoAPI testing also exposed a first-use idempotency bug: a new key's request fingerprint was returned as a string instead of continuing to create the task or subtasks. I separated the fingerprint from the optional replay response, made out-of-range positive pages return an empty paginated result (and malformed page values return `400`), and prevented a task from being its own parent. These edge cases are documented in `postman/README.md`; the parser and breakdown functions can be inspected in a debugger. To simulate bad parser output, temporarily return an empty `title` from `parse_task_text`; the serializer should return `502` and save no task.

## API schema

See [`openapi.yaml`](openapi.yaml) for the hand-written OpenAPI description.
