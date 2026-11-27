# Manual API verification checklist

Import `Task API.postman_collection.json` into Postman. Start the API and Docker Postgres first. Set the collection variable `baseUrl` if the server is not at `http://127.0.0.1:8000/api`.

- Create, list, retrieve, update, and delete a task; confirm delete returns 204.
- Try blank title/description, a non-boolean `completed`, an unsupported priority, and `2026-02-30`; confirm the standard 400 error shape.
- Try an unknown task ID on retrieve/update/delete and confirm the standard 404 shape.
- Send the same create request twice with the same `Idempotency-Key`; confirm response IDs match and only one row exists. Reuse the key with a changed body; expect 422.
- Create a task from text with tomorrow and monthly/1st phrases; inspect `tasks.ai.parse_task_text` in the debugger. Repeat with a key and confirm the parser is not called again.
- Temporarily make the parser return a blank title and separately a wrong type; expect 502 and verify no row was inserted.
- Create/list subtasks, try adding a child to a child, and confirm the request is rejected. Delete the parent and verify cascade deletion in the DB client.
- Run breakdown twice with one key; verify one set of children in the DB. Change the body with that key and expect 422. Temporarily return one valid and one invalid candidate and confirm none were inserted.
- Combine filters, search, ordering, and pagination in one list request, for example `?priority=high&search=rent&ordering=-due_date&page=1`.

The included collection provides runnable core requests and leaves path IDs as collection variables for convenient adjustment. The temporary malformed parser/breakdown cases are best exercised by editing the isolated functions while running the debugger.
