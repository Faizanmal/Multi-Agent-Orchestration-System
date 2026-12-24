from rest_framework import serializers

from .models import (
    VisualWorkflow,
    WorkflowExecution,
    WorkflowNode,
    WorkflowTemplate,
    WorkflowVersion,
)


class WorkflowTemplateSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True
    )

    class Meta:
        model = WorkflowTemplate
        fields = "__all__"
        read_only_fields = ("id", "usage_count", "rating", "created_at", "updated_at")


class WorkflowNodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkflowNode
        fields = "__all__"
        read_only_fields = ("id", "created_at")


class VisualWorkflowSerializer(serializers.ModelSerializer):
    workflow_nodes = WorkflowNodeSerializer(many=True, read_only=True)
    template_name = serializers.CharField(source="template.name", read_only=True)
    user_username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = VisualWorkflow
        fields = "__all__"
        read_only_fields = (
            "id",
            "user",
            "execution_count",
            "last_executed",
            "created_at",
            "updated_at",
            "version",
            "draft_revision",
            "published_version",
        )


class WorkflowExecutionSerializer(serializers.ModelSerializer):
    workflow_name = serializers.CharField(source="workflow.name", read_only=True)
    input_data = serializers.SerializerMethodField()
    output_data = serializers.SerializerMethodField()
    error_message = serializers.SerializerMethodField()
    display_status = serializers.SerializerMethodField()

    @staticmethod
    def _sanitize(value):
        from orchestration_contracts.provenance import scrub

        return scrub(value)

    def get_input_data(self, obj):
        return self._sanitize(obj.input_data)

    def get_output_data(self, obj):
        return self._sanitize(obj.output_data)

    def get_error_message(self, obj):
        return self._sanitize(obj.error_message)

    def get_display_status(self, obj):
        if obj.status == "failed" and obj.error_category == "policy":
            return "failed_policy"
        if obj.status == "failed" and obj.error_category == "transient":
            return "failed_transient"
        return obj.status

    class Meta:
        model = WorkflowExecution
        fields = "__all__"
        read_only_fields = (
            "id",
            "created_at",
            "workflow_version",
            "risk_level",
            "error_category",
            "stop_reason",
            "approved_actions",
            "executed_actions",
        )


class WorkflowVersionSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True
    )

    class Meta:
        model = WorkflowVersion
        fields = "__all__"
        read_only_fields = ("id", "created_at")
