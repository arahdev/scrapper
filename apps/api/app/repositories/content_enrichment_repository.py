from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.config import settings
from app.db import db_connection
from app.features.shared.platforms import PlatformName

SAVE_RESULT_PARAM_COUNT = 18
PROCESSING_STALE_INTERVAL = "30 minutes"


def _content_enrichment_candidate_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    candidate = {
        "id": int(row[0]),
        "caption_clean": str(row[1]),
        "published_at": row[2],
    }
    if len(row) > 3 and row[3]:
        candidate["geo_context"] = row[3]
    return candidate


def count_pending_content_enrichment_candidates(*, platform: PlatformName) -> int:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select count(*)
                from social_contents c
                left join social_content_enrichments e
                  on e.social_content_id = c.id
                where c.platform = %s
                  and c.caption_clean is not null
                  and btrim(c.caption_clean) <> ''
                  and (
                    e.id is null
                    or e.enrichment_status in ('PENDING', 'FAILED')
                    or (
                      e.enrichment_status = 'PROCESSING'
                      and e.updated_at < now() - %s::interval
                    )
                  )
                """,
                (platform, PROCESSING_STALE_INTERVAL),
            )
            row = cursor.fetchone()
    return int(row[0] or 0)


def claim_content_enrichment_candidates(
    *,
    platform: PlatformName,
    provider: str,
    prompt_version: str,
    model_name: str,
    limit: int,
    exclude_content_ids: list[int] | None = None,
) -> list[dict[str, Any]]:
    if limit <= 0:
        return []

    now = datetime.now(UTC)
    excluded_ids = exclude_content_ids or []
    with db_connection() as connection:
        with connection.cursor() as cursor:
            config_id = _ensure_content_enrichment_config(
                cursor,
                provider=provider,
                model_name=model_name,
                prompt_version=prompt_version,
                now=now,
            )
            cursor.execute(
                """
                with candidates as (
                    select c.id, c.caption_clean, c.published_at, c.created_at,
                           to_jsonb(ta) -> 'geo_context' as geo_context
                    from social_contents c
                    left join social_target_accounts ta
                      on ta.id = c.target_account_id
                     and ta.platform = c.platform
                    left join social_content_enrichments e
                      on e.social_content_id = c.id
                    where c.platform = %s
                      and c.caption_clean is not null
                      and btrim(c.caption_clean) <> ''
                      and not (c.id = any(%s::bigint[]))
                      and (
                        e.id is null
                        or e.enrichment_status in ('PENDING', 'FAILED')
                        or (
                          e.enrichment_status = 'PROCESSING'
                          and e.updated_at < now() - %s::interval
                        )
                      )
                    order by coalesce(c.published_at, c.created_at) desc, c.id desc
                    limit %s
                    for update of c skip locked
                ),
                claimed as (
                    insert into social_content_enrichments (
                        social_content_id, config_id, enrichment_status, created_at, updated_at
                    )
                    select id, %s, 'PROCESSING', %s, %s
                    from candidates
                    on conflict (social_content_id) do update
                    set enrichment_status = 'PROCESSING',
                        config_id = excluded.config_id,
                        error_message = null,
                        processed_at = null,
                        updated_at = excluded.updated_at
                    where social_content_enrichments.enrichment_status in ('PENDING', 'FAILED')
                       or (
                         social_content_enrichments.enrichment_status = 'PROCESSING'
                         and social_content_enrichments.updated_at < now() - %s::interval
                       )
                    returning social_content_id
                )
                select c.id, c.caption_clean, c.published_at, c.geo_context
                from candidates c
                join claimed on claimed.social_content_id = c.id
                order by coalesce(c.published_at, c.created_at) desc, c.id desc
                """,
                (
                    platform,
                    excluded_ids,
                    PROCESSING_STALE_INTERVAL,
                    limit,
                    config_id,
                    now,
                    now,
                    PROCESSING_STALE_INTERVAL,
                ),
            )
            rows = cursor.fetchall()
        connection.commit()
    return [_content_enrichment_candidate_from_row(row) for row in rows]


def list_content_enrichment_candidates(
    *,
    platform: PlatformName,
    provider: str,
    prompt_version: str,
    model_name: str,
    limit: int,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select c.id, c.caption_clean, c.published_at,
                       to_jsonb(ta) -> 'geo_context' as geo_context
                from social_contents c
                left join social_target_accounts ta
                  on ta.id = c.target_account_id
                 and ta.platform = c.platform
                left join social_content_enrichments e
                  on e.social_content_id = c.id
                where c.platform = %s
                  and c.caption_clean is not null
                  and btrim(c.caption_clean) <> ''
                  and (
                    e.id is null
                    or e.enrichment_status in ('PENDING', 'FAILED')
                    or (
                      e.enrichment_status = 'PROCESSING'
                      and e.updated_at < now() - %s::interval
                    )
                  )
                order by coalesce(c.published_at, c.created_at) desc, c.id desc
                limit %s
                """,
                (platform, PROCESSING_STALE_INTERVAL, limit),
            )
            rows = cursor.fetchall()
    return [_content_enrichment_candidate_from_row(row) for row in rows]


def mark_content_enrichments_processing(
    *,
    content_ids: list[int],
    provider: str,
    model_name: str,
    prompt_version: str,
) -> None:
    if not content_ids:
        return

    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            config_id = _ensure_content_enrichment_config(
                cursor,
                provider=provider,
                model_name=model_name,
                prompt_version=prompt_version,
                now=now,
            )
            cursor.executemany(
                """
                insert into social_content_enrichments (
                    social_content_id, config_id, enrichment_status, created_at, updated_at
                ) values (
                    %s, %s, 'PROCESSING', %s, %s
                )
                on conflict (social_content_id) do update
                set enrichment_status = 'PROCESSING',
                    config_id = excluded.config_id,
                    error_message = null,
                    processed_at = null,
                    updated_at = excluded.updated_at
                where social_content_enrichments.enrichment_status in ('PENDING', 'FAILED')
                   or (
                     social_content_enrichments.enrichment_status = 'PROCESSING'
                     and social_content_enrichments.updated_at < now() - %s::interval
                   )
                """,
                [
                    (
                        content_id,
                        config_id,
                        now,
                        now,
                        PROCESSING_STALE_INTERVAL,
                    )
                    for content_id in content_ids
                ],
            )
        connection.commit()


def save_content_enrichment_results(
    *,
    results: list[dict[str, Any]],
    provider: str,
    model_name: str,
    prompt_version: str,
    input_text_hashes: dict[int, str],
    input_token_count: int | dict[int, int | None] | None = None,
    output_token_count: int | dict[int, int | None] | None = None,
) -> None:
    if not results:
        return

    now = datetime.now(UTC)
    rows = []
    with db_connection() as connection:
        with connection.cursor() as cursor:
            config_id = _ensure_content_enrichment_config(
                cursor,
                provider=provider,
                model_name=model_name,
                prompt_version=prompt_version,
                now=now,
            )
            for result in results:
                content_id = int(result["id"])
                should_enrich = bool(result["should_enrich"])
                status = "DONE" if should_enrich else "SKIPPED"
                rows.append(
                    (
                        content_id,
                        config_id,
                        should_enrich,
                        result.get("skip_reason"),
                        result.get("primary_topic"),
                        result.get("subtopic"),
                        result.get("main_entity"),
                        result.get("main_event"),
                        result.get("location"),
                        result.get("location_context"),
                        result.get("event_date"),
                        status,
                        input_text_hashes.get(content_id),
                        _token_count_for_content(input_token_count, content_id),
                        _token_count_for_content(output_token_count, content_id),
                        now,
                        now,
                        now,
                    )
                )

            _validate_executemany_param_lengths(
                rows,
                expected_count=SAVE_RESULT_PARAM_COUNT,
                query_name="save_content_enrichment_results",
            )

            cursor.executemany(
                """
                insert into social_content_enrichments (
                    social_content_id, config_id, should_enrich, skip_reason, primary_topic,
                    subtopic, main_entity, main_event, location, location_context, event_date, enrichment_status,
                    input_text_hash, input_token_count, output_token_count,
                    processed_at, created_at, updated_at
                ) values (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                on conflict (social_content_id) do update
                set should_enrich = excluded.should_enrich,
                    config_id = excluded.config_id,
                    skip_reason = excluded.skip_reason,
                    primary_topic = excluded.primary_topic,
                    subtopic = excluded.subtopic,
                    main_entity = excluded.main_entity,
                    main_event = excluded.main_event,
                    location = excluded.location,
                    location_context = excluded.location_context,
                    event_date = excluded.event_date,
                    enrichment_status = excluded.enrichment_status,
                    input_text_hash = excluded.input_text_hash,
                    input_token_count = excluded.input_token_count,
                    output_token_count = excluded.output_token_count,
                    error_message = null,
                    processed_at = excluded.processed_at,
                    updated_at = excluded.updated_at
                """,
                rows,
            )
            enriched_content_ids = [
                int(result["id"])
                for result in results
                if bool(result["should_enrich"]) and result.get("primary_topic") and result.get("subtopic")
            ]
            if enriched_content_ids:
                cursor.executemany(
                    """
                    insert into social_content_embeddings (
                        social_content_id, embedding_status, embedding_model, embedding_version,
                        created_at, updated_at
                    ) values (
                        %s, 'PENDING', %s, %s,
                        now(), now()
                    )
                    on conflict (social_content_id, embedding_model, embedding_version) do update
                    set embedding_status = 'PENDING',
                        error_message = null,
                        updated_at = excluded.updated_at
                    where social_content_embeddings.embedding_status in ('PENDING', 'FAILED')
                    """,
                    [
                        (
                            content_id,
                            settings.issue_detection_embedding_model,
                            settings.issue_detection_embedding_version,
                        )
                        for content_id in enriched_content_ids
                    ],
                )
                cursor.executemany(
                    """
                    insert into social_content_issue_assignments (
                        social_content_id, assignment_version, assignment_status, created_at, updated_at
                    ) values (
                        %s, %s, 'PENDING', now(), now()
                    )
                    on conflict (social_content_id, assignment_version) do update
                    set updated_at = excluded.updated_at
                    where social_content_issue_assignments.assignment_status <> 'ASSIGNED'
                      and social_content_issue_assignments.issue_id is null
                    """,
                    [
                        (content_id, settings.issue_detection_assignment_version)
                        for content_id in enriched_content_ids
                    ],
                )
        connection.commit()


def _token_count_for_content(
    token_count: int | dict[int, int | None] | None,
    content_id: int,
) -> int | None:
    if isinstance(token_count, dict):
        return token_count.get(content_id)
    return token_count


def _validate_executemany_param_lengths(
    rows: list[tuple[Any, ...]],
    *,
    expected_count: int,
    query_name: str,
) -> None:
    for index, row in enumerate(rows):
        if len(row) != expected_count:
            raise ValueError(
                f"{query_name} row {index} expected {expected_count} parameters, got {len(row)}."
            )


def mark_content_enrichments_failed(
    *,
    content_ids: list[int],
    provider: str,
    model_name: str,
    prompt_version: str,
    error_message: str,
) -> None:
    if not content_ids:
        return

    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            config_id = _ensure_content_enrichment_config(
                cursor,
                provider=provider,
                model_name=model_name,
                prompt_version=prompt_version,
                now=now,
            )
            cursor.executemany(
                """
                insert into social_content_enrichments (
                    social_content_id, config_id, enrichment_status, error_message,
                    created_at, updated_at
                ) values (
                    %s, %s, 'FAILED', %s, %s, %s
                )
                on conflict (social_content_id) do update
                set enrichment_status = 'FAILED',
                    config_id = excluded.config_id,
                    error_message = excluded.error_message,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        content_id,
                        config_id,
                        error_message[:2_000],
                        now,
                        now,
                    )
                    for content_id in content_ids
                ],
            )
        connection.commit()


def mark_content_enrichments_pending(
    *,
    content_ids: list[int],
    provider: str,
    model_name: str,
    prompt_version: str,
    error_message: str,
) -> None:
    if not content_ids:
        return

    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            config_id = _ensure_content_enrichment_config(
                cursor,
                provider=provider,
                model_name=model_name,
                prompt_version=prompt_version,
                now=now,
            )
            cursor.executemany(
                """
                insert into social_content_enrichments (
                    social_content_id, config_id, enrichment_status, error_message,
                    created_at, updated_at
                ) values (
                    %s, %s, 'PENDING', %s, %s, %s
                )
                on conflict (social_content_id) do update
                set enrichment_status = 'PENDING',
                    config_id = excluded.config_id,
                    error_message = excluded.error_message,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        content_id,
                        config_id,
                        error_message[:2_000],
                        now,
                        now,
                    )
                    for content_id in content_ids
                ],
            )
        connection.commit()


def get_content_enrichment_summary(
    *,
    platform: PlatformName,
    provider: str,
    prompt_version: str,
    model_name: str,
) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    count(*) filter (
                        where c.caption_clean is not null and btrim(c.caption_clean) <> ''
                    ) as eligible_content_count,
                    count(e.id) filter (where e.enrichment_status = 'PENDING') as pending_count,
                    count(e.id) filter (where e.enrichment_status = 'PROCESSING') as processing_count,
                    count(e.id) filter (where e.enrichment_status = 'DONE') as done_count,
                    count(e.id) filter (where e.enrichment_status = 'SKIPPED') as skipped_count,
                    count(e.id) filter (where e.enrichment_status = 'FAILED') as failed_count
                from social_contents c
                left join lateral (
                    select e.id, e.enrichment_status
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                    order by e.updated_at desc, e.id desc
                    limit 1
                ) e on true
                where c.platform = %s
                """,
                (platform,),
            )
            row = cursor.fetchone()

    return {
        "eligible_content_count": int(row[0] or 0),
        "pending_count": int(row[1] or 0),
        "processing_count": int(row[2] or 0),
        "done_count": int(row[3] or 0),
        "skipped_count": int(row[4] or 0),
        "failed_count": int(row[5] or 0),
    }


def list_recent_content_enrichments(
    *,
    platform: PlatformName,
    provider: str,
    prompt_version: str,
    model_name: str,
    limit: int,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select e.social_content_id, e.enrichment_status, e.should_enrich, e.skip_reason,
                       e.primary_topic, e.subtopic, e.main_entity, e.main_event, e.location, e.location_context,
                       e.event_date,
                       e.error_message, e.processed_at, c.caption_clean,
                       g.status as geo_status,
                       g.canonical_name as geo_canonical_name,
                       g.match_method as geo_match_method,
                       g.match_score as geo_match_score,
                       g.map_resolution as geo_map_resolution,
                       g.coordinate_source as geo_coordinate_source,
                       g.coordinate_accuracy as geo_coordinate_accuracy,
                       g.country as geo_country,
                       g.province as geo_province,
                       g.regency as geo_regency,
                       g.district as geo_district,
                       g.village as geo_village,
                       g.latitude as geo_latitude,
                       g.longitude as geo_longitude,
                       g.normalizer_version as geo_normalizer_version,
                       g.processed_at as geo_processed_at
                from social_contents c
                join lateral (
                    select e.social_content_id, e.enrichment_status, e.should_enrich, e.skip_reason,
                           e.primary_topic, e.subtopic, e.main_entity, e.main_event, e.location,
                           e.location_context, e.event_date,
                           e.error_message, e.processed_at, e.updated_at, e.id
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                    order by e.updated_at desc, e.id desc
                    limit 1
                ) e on true
                left join lateral (
                    select g.status,
                           g.canonical_name,
                           g.match_method,
                           g.match_score,
                           g.map_resolution,
                           g.coordinate_source,
                           g.coordinate_accuracy,
                           g.country,
                           g.province,
                           g.regency,
                           g.district,
                           g.village,
                           g.latitude,
                           g.longitude,
                           g.normalizer_version,
                           g.processed_at
                    from social_content_geo_normalizations g
                    where g.content_enrichment_id = e.id
                    order by g.updated_at desc, g.id desc
                    limit 1
                ) g on true
                where c.platform = %s
                order by e.updated_at desc, e.id desc
                limit %s
                """,
                (platform, limit),
            )
            rows = cursor.fetchall()

    return [
        {
            "social_content_id": int(row[0]),
            "enrichment_status": row[1],
            "should_enrich": row[2],
            "skip_reason": row[3],
            "primary_topic": row[4],
            "subtopic": row[5],
            "main_entity": row[6],
            "main_event": row[7],
            "location": row[8],
            "location_context": row[9],
            "event_date": row[10],
            "error_message": row[11],
            "processed_at": row[12],
            "caption_clean": row[13],
            "geo_normalization": _geo_normalization_from_row(row),
        }
        for row in rows
    ]


def _geo_normalization_from_row(row: tuple[Any, ...]) -> dict[str, Any] | None:
    if len(row) <= 14 or row[14] is None:
        return None
    return {
        "status": row[14],
        "canonical_name": row[15],
        "match_method": row[16],
        "match_score": float(row[17]) if row[17] is not None else None,
        "map_resolution": row[18],
        "coordinate_source": row[19],
        "coordinate_accuracy": row[20],
        "country": row[21],
        "province": row[22],
        "regency": row[23],
        "district": row[24],
        "village": row[25],
        "latitude": float(row[26]) if row[26] is not None else None,
        "longitude": float(row[27]) if row[27] is not None else None,
        "normalizer_version": row[28],
        "processed_at": row[29],
    }


def _ensure_content_enrichment_config(
    cursor: Any,
    *,
    provider: str,
    model_name: str,
    prompt_version: str,
    now: datetime,
) -> int:
    cursor.execute(
        """
        insert into content_enrichment_configs (
            model_provider, model_name, prompt_version, created_at, updated_at
        ) values (
            %s, %s, %s, %s, %s
        )
        on conflict (model_provider, model_name, prompt_version) do update
        set updated_at = excluded.updated_at
        returning id
        """,
        (provider, model_name, prompt_version, now, now),
    )
    row = cursor.fetchone()
    return int(row[0])


def _get_content_enrichment_config_id(
    cursor: Any,
    *,
    provider: str,
    model_name: str,
    prompt_version: str,
) -> int | None:
    cursor.execute(
        """
        select id
        from content_enrichment_configs
        where model_provider = %s
          and model_name = %s
          and prompt_version = %s
        """,
        (provider, model_name, prompt_version),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    return int(row[0])
