from app.schemas.pipelines import PipelineActionRequest


def validate_pipeline_payload(
    payload: PipelineActionRequest,
    *,
    require_specific_target: bool,
    require_full_pipeline: bool,
) -> None:
    if payload.stage_configs.discover_config_id is None:
        raise ValueError("Config Job 1 wajib dipilih.")
    if require_full_pipeline and payload.stage_configs.caption_config_id is None:
        raise ValueError("Config Job 2 wajib dipilih.")
    if (
        require_full_pipeline
        and payload.stage_configs.comments_enabled
        and payload.stage_configs.comments_config_id is None
    ):
        raise ValueError("Config Job 3 wajib dipilih saat comments aktif.")

    numeric_values = [
        payload.initial_limits.max_scroll,
        payload.initial_limits.stop_after_no_new_items,
        payload.incremental_limits.max_scroll,
        payload.incremental_limits.stop_after_no_new_items,
    ]
    optional_numeric_values = [
        payload.initial_limits.max_posts,
        payload.incremental_limits.max_new_posts,
        payload.incremental_limits.stop_after_existing_items,
    ]
    if any(value <= 0 for value in numeric_values):
        raise ValueError("Limit harus angka lebih dari 0.")
    if any(value is not None and value <= 0 for value in optional_numeric_values):
        raise ValueError("Limit harus angka lebih dari 0.")

    if require_specific_target and payload.target_scope != "specific_target":
        raise ValueError("Run Once hanya boleh memakai specific_target.")
    if require_specific_target and payload.target_account_id is None:
        raise ValueError("Pilih registered target account untuk Run Once.")
