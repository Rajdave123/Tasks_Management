from rest_framework import serializers
from .models import Task

class StrictBooleanField(serializers.BooleanField):
    def to_internal_value(self, data):
        if not isinstance(data, bool):
            self.fail("invalid", input=data)
        return data

class TaskSerializer(serializers.ModelSerializer):
    completed = StrictBooleanField(required=False, default=False)
    description = serializers.CharField(required=True, allow_blank=False)

    class Meta:
        model = Task
        fields = ["id", "title", "description", "completed", "due_date", "priority", "recurrence", "parent", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("must not be empty")
        return value.strip()

    def validate_description(self, value):
        if not value.strip():
            raise serializers.ValidationError("must not be empty")
        return value

    def validate_parent(self, parent):
        if parent and self.instance and parent.pk == self.instance.pk:
            raise serializers.ValidationError("a task cannot be its own parent")
        if parent and parent.parent_id:
            raise serializers.ValidationError("a subtask cannot have subtasks")
        return parent
