from app.features.extraction_configs.schemas import ExtractionConfigResponse


def build_extraction_profile_payload(
    extraction_config: ExtractionConfigResponse,
) -> dict[str, object]:
    return {
        "name": extraction_config.name,
        "extraction_mode": extraction_config.extraction_mode,
        "candidate_selector": extraction_config.candidate_selector,
        "next_button_selector": extraction_config.next_button_selector,
        "columns": [column.model_dump() for column in extraction_config.columns],
    }
