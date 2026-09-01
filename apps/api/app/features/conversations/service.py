from __future__ import annotations

from app.features.analytics import service as analytics_service
from app.features.conversations import repository
from app.features.conversations.polarization import calculate_polarization_score, polarization_level
from app.features.conversations.schemas import (
    ConversationHighlights,
    ConversationListItem,
    ConversationListResponse,
    ConversationSummary,
    FastestSentimentShift,
)
from app.features.portal.schemas import PortalQuery
from app.features.shared.privacy import mask_username


def list_conversations(
    query: PortalQuery,
    *,
    page: int,
    page_size: int,
    sort: str,
) -> ConversationListResponse:
    filters = analytics_service.resolve_filters(_analytics_query(query))
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    payload = repository.list_conversations(filters, page=page, page_size=page_size, sort=sort)

    return ConversationListResponse(
        filters=filters,
        summary=ConversationSummary(**repository.get_conversation_summary(filters)),
        highlights=ConversationHighlights(
            most_discussed=_conversation_item(repository.get_highlight_conversation(filters, sort="most_discussed")),
            most_negative=_conversation_item(repository.get_highlight_conversation(filters, sort="most_negative")),
            most_positive=_conversation_item(repository.get_highlight_conversation(filters, sort="most_positive")),
            most_polarized=_conversation_item(repository.get_highlight_conversation(filters, sort="most_polarized")),
            fastest_sentiment_shift=FastestSentimentShift(**_fastest_shift_payload(repository.get_fastest_sentiment_shift(filters))),
        ),
        sentiment_distribution=repository.get_sentiment_distribution(filters),
        emotion_distribution=repository.get_emotion_distribution(filters),
        sentiment_trend=repository.get_sentiment_trend(filters),
        items=[_conversation_item(item) for item in payload["items"]],
        page=payload["page"],
        page_size=payload["page_size"],
        total_items=payload["total_items"],
        total_pages=payload["total_pages"],
    )


def _analytics_query(query: PortalQuery):
    from app.features.analytics.schemas import AnalyticsQuery

    return AnalyticsQuery(
        date_from=query.date_from,
        date_to=query.date_to,
        platform=query.platform,
        topic=query.topic,
        entity=query.entity,
        location=query.location,
        search=query.search,
    )


def _conversation_item(item: dict | None) -> ConversationListItem | None:
    if item is None:
        return None
    sentiment = item.get("sentiment") or {}
    positive = int(sentiment.get("positive") or 0)
    negative = int(sentiment.get("negative") or 0)
    neutral = int(sentiment.get("neutral") or 0)
    score = calculate_polarization_score(positive=positive, negative=negative, neutral=neutral)
    return ConversationListItem(
        **{
            **item,
            "source": mask_username(item.get("source")),
            "polarization_score": score,
            "polarization_level": polarization_level(score),
        }
    )


def _fastest_shift_payload(payload: dict) -> dict:
    if not payload.get("available"):
        return payload
    return {
        **payload,
        "source": mask_username(payload.get("source")),
    }
