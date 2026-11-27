import json
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import ai
from .errors import error_response, serializer_error_details
from .models import Task
from .serializers import TaskSerializer

# Process-local by design for this exercise. Use shared persistent storage in production.
idempotency_store = {}


def _body_identity(request):
    """Include route identity so one key cannot accidentally replay across endpoints."""
    try:
        body = json.dumps(request.data, sort_keys=True, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        body = str(request.data)
    return f"{request.method}:{request.path}:{body}"


def _idempotent_replay(request):
    key = request.headers.get("Idempotency-Key")
    if not key:
        return None, None, None
    body = _body_identity(request)
    record = idempotency_store.get(key)
    if record is None:
        return key, body, None
    if record["body"] != body:
        return key, body, error_response("IDEMPOTENCY_KEY_REUSED", "Idempotency key was used with a different request", [], 422)
    return key, body, Response(record["response"], status=record["status"])


def _store_response(key, body, response):
    if key:
        idempotency_store[key] = {"body": body, "response": response.data, "status": response.status_code}


def _invalid(serializer, status_code=400):
    return error_response("VALIDATION_ERROR", "Validation failed", serializer_error_details(serializer.errors), status_code)


class TaskViewSet(viewsets.ModelViewSet):
    queryset = Task.objects.all().select_related("parent")
    serializer_class = TaskSerializer
    filterset_fields = ["completed", "priority", "due_date", "parent"]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "updated_at", "due_date", "priority", "title"]
    ordering = ["-created_at"]

    def create(self, request, *args, **kwargs):
        key, body, replay = _idempotent_replay(request)
        if replay is not None:
            return replay
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return _invalid(serializer)
        task = serializer.save()
        response = Response(self.get_serializer(task).data, status=status.HTTP_201_CREATED)
        _store_response(key, body, response)
        return response

    def retrieve(self, request, *args, **kwargs):
        try:
            instance = self.get_object()
        except (Task.DoesNotExist, Http404):
            return error_response("NOT_FOUND", "Not found", [], 404)
        return Response(self.get_serializer(instance).data)

    def update(self, request, *args, **kwargs):
        try:
            instance = self.get_object()
        except (Task.DoesNotExist, Http404):
            return error_response("NOT_FOUND", "Not found", [], 404)
        partial = kwargs.pop("partial", False)
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        if not serializer.is_valid():
            return _invalid(serializer)
        return Response(self.get_serializer(serializer.save()).data)

    def destroy(self, request, *args, **kwargs):
        try:
            instance = self.get_object()
        except (Task.DoesNotExist, Http404):
            return error_response("NOT_FOUND", "Not found", [], 404)
        instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="from-text")
    def from_text(self, request):
        key, body, replay = _idempotent_replay(request)
        if replay is not None:
            return replay
        text = request.data.get("text") if isinstance(request.data, dict) else None
        if not isinstance(text, str) or not text.strip():
            return error_response("VALIDATION_ERROR", "Validation failed", [{"field": "text", "issue": "must not be empty"}], 400)
        try:
            parsed = ai.parse_task_text(text, timezone.localdate())
        except Exception as exc:
            return error_response("PARSER_ERROR", f"Could not parse task text: {exc}", [], 502)
        if not isinstance(parsed, dict):
            return error_response("PARSER_ERROR", "Parser must return an object", [], 502)
        serializer = self.get_serializer(data=parsed)
        if not serializer.is_valid():
            return _invalid(serializer, 502)
        response = Response(self.get_serializer(serializer.save()).data, status=201)
        _store_response(key, body, response)
        return response

    @action(detail=True, methods=["get", "post"], url_path="subtasks")
    def subtasks(self, request, pk=None):
        parent = self.get_object()
        if parent.parent_id:
            return error_response("INVALID_OPERATION", "A subtask cannot have subtasks", [], 400)
        if request.method == "GET":
            queryset = parent.subtasks.all().order_by("created_at")
            return Response(self.get_serializer(queryset, many=True).data)
        if not isinstance(request.data, dict):
            return error_response("VALIDATION_ERROR", "Validation failed", [{"field": "body", "issue": "must be an object"}], 400)
        payload = request.data.copy()
        payload["parent"] = parent.pk
        serializer = self.get_serializer(data=payload)
        if not serializer.is_valid():
            return _invalid(serializer)
        return Response(self.get_serializer(serializer.save()).data, status=201)

    @action(detail=True, methods=["post"], url_path="breakdown")
    def breakdown(self, request, pk=None):
        key, body, replay = _idempotent_replay(request)
        if replay is not None:
            return replay
        task = self.get_object()
        if task.parent_id:
            return error_response("INVALID_OPERATION", "A subtask cannot be broken down", [], 400)
        try:
            items = ai.break_down_task(task)
            if not isinstance(items, list):
                raise TypeError("break_down_task must return a list")
        except Exception as exc:
            return error_response("BREAKDOWN_ERROR", f"Could not break down task: {exc}", [], 502)

        if any(not isinstance(item, dict) for item in items):
            return error_response("VALIDATION_ERROR", "Validation failed", [{"field": "items", "issue": "each item must be an object"}], 400)
        serializers = [self.get_serializer(data={**item, "parent": task.pk}) for item in items]
        problems = []
        for index, serializer in enumerate(serializers):
            if not serializer.is_valid():
                problems.extend({"field": f"items.{index}.{entry['field']}", "issue": entry["issue"]}
                                for entry in serializer_error_details(serializer.errors))
        if problems:
            return error_response("VALIDATION_ERROR", "Validation failed", problems, 400)
        with transaction.atomic():
            created = [serializer.save() for serializer in serializers]
        response = Response(self.get_serializer(created, many=True).data, status=201)
        _store_response(key, body, response)
        return response
