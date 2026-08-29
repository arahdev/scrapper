from __future__ import annotations

from datetime import date
from math import ceil
from typing import Any

from app.db import db_connection
from app.features.shared.platforms import PlatformName


class SocialContentNotFoundError(Exception):
    pass


def list_classified_social_contents(
    *,
    platform: PlatformName,
    page: int,
    page_size: int,
    published_from: date | None = None,
    published_to: date | None = None,
    should_enrich: bool | None = None,
    skip_reason: str | None = None,
    primary_topic: str | None = None,
    subtopic: str | None = None,
    main_entity: str | None = None,
    location: str | None = None,
    keyword: str | None = None,
    author_username: str | None = None,
) -> dict[str, Any]:
    where_sql, params = _build_filter_clause(
        platform=platform,
        published_from=published_from,
        published_to=published_to,
        should_enrich=should_enrich,
        skip_reason=skip_reason,
        primary_topic=primary_topic,
        subtopic=subtopic,
        main_entity=main_entity,
        location=location,
        keyword=keyword,
        author_username=author_username,
    )
    offset = (page - 1) * page_size

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(f"select count(*) { _base_from_sql() } {where_sql}", params)
            total_items = int(cursor.fetchone()[0] or 0)

            cursor.execute(
                f"""
                select
                    c.id,
                    c.platform,
                    c.author_username,
                    c.caption,
                    c.published_at,
                    e.should_enrich,
                    e.skip_reason,
                    e.primary_topic,
                    e.subtopic,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    e.enrichment_status,
                    ass.issue_id,
                    si.name as issue_name,
                    si.issue_scope,
                    si.status as issue_status,
                    ass.assignment_status
                { _base_from_sql() }
                {where_sql}
                order by c.published_at desc nulls last, c.id desc
                limit %s offset %s
                """,
                [*params, page_size, offset],
            )
            rows = cursor.fetchall()

    return {
        "items": [_row_to_list_item(row) for row in rows],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def get_classified_social_content_detail(
    *,
    content_id: int,
    platform: PlatformName,
) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    c.id,
                    c.platform,
                    c.author_username,
                    c.caption,
                    c.published_at,
                    e.should_enrich,
                    e.skip_reason,
                    e.primary_topic,
                    e.subtopic,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    e.enrichment_status,
                    ass.issue_id,
                    si.name as issue_name,
                    si.issue_scope,
                    si.status as issue_status,
                    ass.assignment_status,
                    c.content_url,
                    c.content_type,
                    c.media_type,
                    c.media_url,
                    c.like_count,
                    c.comment_count,
                    c.share_count,
                    c.view_count,
                    c.repost_count,
                    e.model_provider,
                    e.model_name,
                    e.prompt_version,
                    e.raw_response,
                    e.error_message,
                    e.processed_at,
                    e.input_token_count,
                    e.output_token_count,
                    to_jsonb(c) -> 'raw_data' as raw_data
                { _base_from_sql() }
                where c.platform = %s
                  and c.id = %s
                """,
                (platform, content_id),
            )
            row = cursor.fetchone()

    if row is None:
        raise SocialContentNotFoundError("Konten tidak ditemukan atau belum memiliki hasil klasifikasi AI.")
    return _row_to_detail(row)


def _base_from_sql() -> str:
    return """
    from social_contents c
    join lateral (
        select
            e.social_content_id,
            e.should_enrich,
            e.skip_reason,
            e.primary_topic,
            e.subtopic,
            e.main_entity,
            e.main_event,
            e.location,
            e.event_date,
            e.enrichment_status,
            to_jsonb(e) ->> 'raw_response' as raw_response,
            e.error_message,
            e.processed_at,
            e.input_token_count,
            e.output_token_count,
            cfg.model_provider,
            cfg.model_name,
            cfg.prompt_version,
            e.updated_at,
            e.id
        from social_content_enrichments e
        join content_enrichment_configs cfg on cfg.id = e.config_id
        where e.social_content_id = c.id
        order by e.updated_at desc, e.id desc
        limit 1
    ) e on true
    left join lateral (
        select
            a.social_content_id,
            a.issue_id,
            a.assignment_status,
            a.updated_at,
            a.id
        from social_content_issue_assignments a
        where a.social_content_id = c.id
        order by a.updated_at desc, a.id desc
        limit 1
    ) ass on true
    left join social_issues si
      on si.id = ass.issue_id
     and si.status <> 'DELETED'
    """


def _build_filter_clause(
    *,
    platform: PlatformName,
    published_from: date | None,
    published_to: date | None,
    should_enrich: bool | None,
    skip_reason: str | None,
    primary_topic: str | None,
    subtopic: str | None,
    main_entity: str | None,
    location: str | None,
    keyword: str | None,
    author_username: str | None,
) -> tuple[str, list[Any]]:
    clauses = ["c.platform = %s"]
    params: list[Any] = [platform]

    if published_from is not None:
        clauses.append("c.published_at >= %s::date")
        params.append(published_from)
    if published_to is not None:
        clauses.append("c.published_at < (%s::date + interval '1 day')")
        params.append(published_to)
    if should_enrich is not None:
        clauses.append("e.should_enrich = %s")
        params.append(should_enrich)
    if skip_reason:
        clauses.append("e.skip_reason = %s")
        params.append(skip_reason)
    if primary_topic:
        clauses.append("e.primary_topic = %s")
        params.append(primary_topic)
    if subtopic:
        clauses.append("e.subtopic = %s")
        params.append(subtopic)
    if main_entity:
        clauses.append("e.main_entity = %s")
        params.append(main_entity)
    if location:
        clauses.append("e.location = %s")
        params.append(location)
    if keyword:
        keyword_param = f"%{keyword.strip()}%"
        clauses.append("(c.caption ilike %s or c.caption_clean ilike %s)")
        params.extend([keyword_param, keyword_param])
    if author_username:
        cleaned_author = author_username.strip().lstrip("@")
        if cleaned_author.lower() in {"tidak diketahui", "unknown source"}:
            clauses.append("nullif(trim(c.author_username), '') is null")
        else:
            clauses.append("lower(nullif(trim(c.author_username), '')) = lower(%s)")
            params.append(cleaned_author)

    return f"where {' and '.join(clauses)}", params


def _row_to_list_item(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": int(row[0]),
        "platform": row[1],
        "author_username": row[2],
        "caption": row[3],
        "published_at": row[4],
        "should_enrich": row[5],
        "skip_reason": row[6],
        "primary_topic": row[7],
        "subtopic": row[8],
        "main_entity": row[9],
        "main_event": row[10],
        "location": row[11],
        "event_date": row[12],
        "enrichment_status": row[13],
        "issue_id": row[14],
        "issue_name": row[15],
        "issue_scope": row[16],
        "issue_status": row[17],
        "issue_assignment_status": row[18],
    }


def _row_to_detail(row: tuple[Any, ...]) -> dict[str, Any]:
    item = _row_to_list_item(row[:19])
    item.update(
        {
            "content_url": row[19],
            "content_type": row[20],
            "media_type": row[21],
            "media_url": row[22],
            "like_count": row[23],
            "comment_count": row[24],
            "share_count": row[25],
            "view_count": row[26],
            "repost_count": row[27],
            "model_provider": row[28],
            "model_name": row[29],
            "prompt_version": row[30],
            "raw_response": row[31],
            "error_message": row[32],
            "processed_at": row[33],
            "input_token_count": row[34],
            "output_token_count": row[35],
            "raw_data": row[36],
        }
    )
    return item
