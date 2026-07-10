from app.features.pipeline.schemas import PipelineActionRequest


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

    integer_values = [
        payload.crawl_settings.max_scroll,
        payload.crawl_settings.stop_after_no_new_items,
        payload.initial_limits.max_posts,
        payload.incremental_limits.max_posts,
    ]
    float_values = [
        payload.crawl_settings.min_delay,
        payload.crawl_settings.max_delay,
    ]
    if any(value <= 0 for value in integer_values):
        raise ValueError("Limit harus angka lebih dari 0.")
    if any(value <= 0 for value in float_values):
        raise ValueError("Limit harus angka lebih dari 0.")
    if payload.crawl_settings.max_delay < payload.crawl_settings.min_delay:
        raise ValueError("Jeda max harus lebih besar atau sama dengan jeda min.")

    if require_specific_target and payload.target_scope != "specific_target":
        raise ValueError("Run Once hanya boleh memakai specific_target.")
    if require_specific_target and payload.target_account_id is None:
        raise ValueError("Pilih registered target account untuk Run Once.")
