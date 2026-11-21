from rest_framework import serializers

from .models import DataPipeline, DataQualityRule, DataSource, PipelineExecution


class DataPipelineSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataPipeline
        fields = "__all__"
        read_only_fields = [  # noqa: RUF012
            "id",
            "user",
            "status",
            "total_executions",
            "successful_executions",
            "failed_executions",
            "average_duration",
            "last_run_at",
            "next_run_at",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        for field_name in ("source", "destination"):
            source = attrs.get(field_name)
            if source is None and self.instance is not None:
                source = getattr(self.instance, field_name)
            if source is not None and user is not None and source.user_id != user.id:
                raise serializers.ValidationError(
                    {field_name: "Choose a data source owned by your account."}
                )
        return attrs


class DataSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataSource
        fields = "__all__"
        read_only_fields = [  # noqa: RUF012
            "id",
            "user",
            "schema_info",
            "last_sync",
            "status",
            "last_test_at",
            "last_test_success",
            "connection_time",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {"connection_config": {"write_only": True}}  # noqa: RUF012


class DataQualityRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataQualityRule
        fields = "__all__"
        read_only_fields = ["id", "user", "created_at", "updated_at"]  # noqa: RUF012

    def validate_pipeline(self, pipeline):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and pipeline.user_id != user.id:
            raise serializers.ValidationError(
                "Choose a pipeline owned by your account."
            )
        return pipeline


class PipelineExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PipelineExecution
        fields = "__all__"
        read_only_fields = ["id", "started_at", "completed_at"]  # noqa: RUF012
