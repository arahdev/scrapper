from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260724_0053"
down_revision = "20260724_0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_platforms
            add column if not exists platform_code varchar(20)
        """
    )
    op.execute(
        """
        update social_platforms
        set platform_code = case lower(name)
            when 'instagram' then 'IG'
            when 'facebook' then 'FB'
            when 'youtube' then 'YT'
            when 'tiktok' then 'TT'
            when 'twitter' then 'X'
            when 'threads' then 'TH'
            else platform_code
        end
        where coalesce(platform_code, '') = ''
           or lower(name) in ('instagram', 'facebook', 'youtube', 'tiktok', 'twitter', 'threads')
        """
    )
    op.execute(
        """
        update social_platforms
        set platform_code = upper(left(regexp_replace(coalesce(display_name, name), '[^A-Za-z0-9]+', '', 'g'), 2))
        where coalesce(platform_code, '') = ''
        """
    )
    op.execute(
        """
        alter table if exists social_platforms
            alter column platform_code set not null
        """
    )
    op.execute(
        """
        create unique index if not exists idx_social_platforms_platform_code
        on social_platforms (platform_code)
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop constraint if exists social_contents_platform_external_id_key
        """
    )
    op.execute(
        """
        update social_contents c
        set external_id = concat(sp.platform_code, '-', c.shortcode)
        from social_platforms sp
        where sp.name = c.platform
          and coalesce(c.shortcode, '') <> ''
        """
    )
    op.execute(
        """
        update social_comments sc
        set comment_external_id = case
            when sc.comment_external_id like concat(sp.platform_code, '-%') then sc.comment_external_id
            when c.target_account_id is not null
                 and sc.comment_external_id like concat(c.target_account_id::text, '-%')
            then concat(
                sp.platform_code,
                '-',
                substring(sc.comment_external_id from char_length(c.target_account_id::text) + 2)
            )
            else concat(sp.platform_code, '-', sc.comment_external_id)
        end
        from social_contents c
        join social_platforms sp on sp.name = c.platform
        where c.id = sc.content_id
          and coalesce(sc.comment_external_id, '') <> ''
        """
    )
    op.execute(
        """
        create temporary table social_content_dedup_map on commit drop as
        with ranked as (
            select
                id,
                platform,
                external_id,
                min(id) over (partition by platform, external_id) as canonical_id
            from social_contents
            where coalesce(external_id, '') <> ''
        )
        select id as duplicate_id, canonical_id
        from ranked
        where id <> canonical_id
        """
    )
    op.execute(
        """
        insert into social_comments (
            platform, content_id, social_user_id, comment_external_id, parent_comment_id, username,
            comment_text, like_count, reply_count, commented_at, created_at, updated_at,
            comment_url, username_picture_url
        )
        select
            sc.platform,
            dm.canonical_id,
            sc.social_user_id,
            sc.comment_external_id,
            sc.parent_comment_id,
            sc.username,
            sc.comment_text,
            sc.like_count,
            sc.reply_count,
            sc.commented_at,
            sc.created_at,
            sc.updated_at,
            sc.comment_url,
            sc.username_picture_url
        from social_comments sc
        join social_content_dedup_map dm on dm.duplicate_id = sc.content_id
        on conflict (content_id, comment_external_id) do update
        set social_user_id = coalesce(excluded.social_user_id, social_comments.social_user_id),
            parent_comment_id = coalesce(excluded.parent_comment_id, social_comments.parent_comment_id),
            username = coalesce(excluded.username, social_comments.username),
            username_picture_url = coalesce(excluded.username_picture_url, social_comments.username_picture_url),
            comment_text = coalesce(excluded.comment_text, social_comments.comment_text),
            like_count = coalesce(excluded.like_count, social_comments.like_count),
            reply_count = coalesce(excluded.reply_count, social_comments.reply_count),
            commented_at = coalesce(excluded.commented_at, social_comments.commented_at),
            comment_url = coalesce(excluded.comment_url, social_comments.comment_url),
            updated_at = greatest(excluded.updated_at, social_comments.updated_at)
        """
    )
    op.execute(
        """
        insert into social_content_enrichments (
            social_content_id, should_enrich, skip_reason, primary_topic, subtopic,
            enrichment_status, input_text_hash, input_token_count, output_token_count,
            error_message, processed_at, created_at, updated_at, config_id
        )
        select
            dm.canonical_id,
            case
                when e.enrichment_status = 'SKIPPED' then false
                when e.enrichment_status = 'DONE' then true
                else e.should_enrich
            end as normalized_should_enrich,
            case
                when e.enrichment_status = 'DONE' then null
                when e.enrichment_status = 'SKIPPED' then coalesce(e.skip_reason, 'OTHER')
                else e.skip_reason
            end as normalized_skip_reason,
            case
                when e.enrichment_status = 'SKIPPED' then null
                else e.primary_topic
            end as normalized_primary_topic,
            case
                when e.enrichment_status = 'SKIPPED' then null
                else e.subtopic
            end as normalized_subtopic,
            case
                when e.enrichment_status = 'DONE'
                     and e.primary_topic is not null
                     and e.subtopic is not null
                then 'DONE'
                when e.enrichment_status = 'SKIPPED'
                then 'SKIPPED'
                else e.enrichment_status
            end as normalized_enrichment_status,
            e.input_text_hash,
            e.input_token_count,
            e.output_token_count,
            e.error_message,
            e.processed_at,
            e.created_at,
            e.updated_at,
            e.config_id
        from social_content_enrichments e
        join social_content_dedup_map dm on dm.duplicate_id = e.social_content_id
        on conflict (social_content_id, config_id) do update
        set should_enrich = case
                when excluded.enrichment_status = 'SKIPPED' then false
                when excluded.enrichment_status = 'DONE' then true
                else coalesce(excluded.should_enrich, social_content_enrichments.should_enrich)
            end,
            skip_reason = case
                when excluded.enrichment_status = 'DONE' then null
                when excluded.enrichment_status = 'SKIPPED'
                then coalesce(excluded.skip_reason, social_content_enrichments.skip_reason, 'OTHER')
                else coalesce(excluded.skip_reason, social_content_enrichments.skip_reason)
            end,
            primary_topic = case
                when excluded.enrichment_status = 'SKIPPED' then null
                else coalesce(excluded.primary_topic, social_content_enrichments.primary_topic)
            end,
            subtopic = case
                when excluded.enrichment_status = 'SKIPPED' then null
                else coalesce(excluded.subtopic, social_content_enrichments.subtopic)
            end,
            enrichment_status = case
                when excluded.enrichment_status = 'DONE'
                     and coalesce(excluded.primary_topic, social_content_enrichments.primary_topic) is not null
                     and coalesce(excluded.subtopic, social_content_enrichments.subtopic) is not null
                then 'DONE'
                when excluded.enrichment_status = 'SKIPPED'
                then 'SKIPPED'
                else excluded.enrichment_status
            end,
            input_text_hash = coalesce(excluded.input_text_hash, social_content_enrichments.input_text_hash),
            input_token_count = coalesce(excluded.input_token_count, social_content_enrichments.input_token_count),
            output_token_count = coalesce(excluded.output_token_count, social_content_enrichments.output_token_count),
            error_message = coalesce(excluded.error_message, social_content_enrichments.error_message),
            processed_at = coalesce(excluded.processed_at, social_content_enrichments.processed_at),
            updated_at = greatest(excluded.updated_at, social_content_enrichments.updated_at)
        """
    )
    op.execute(
        """
        insert into social_content_embeddings (
            social_content_id, embedding_status, embedding_model, embedding_version,
            embedding, error_message, processed_at, created_at, updated_at
        )
        select
            dm.canonical_id,
            e.embedding_status,
            e.embedding_model,
            e.embedding_version,
            e.embedding,
            e.error_message,
            e.processed_at,
            e.created_at,
            e.updated_at
        from social_content_embeddings e
        join social_content_dedup_map dm on dm.duplicate_id = e.social_content_id
        on conflict (social_content_id, embedding_model, embedding_version) do update
        set embedding_status = excluded.embedding_status,
            embedding = coalesce(excluded.embedding, social_content_embeddings.embedding),
            error_message = coalesce(excluded.error_message, social_content_embeddings.error_message),
            processed_at = coalesce(excluded.processed_at, social_content_embeddings.processed_at),
            updated_at = greatest(excluded.updated_at, social_content_embeddings.updated_at)
        """
    )
    op.execute(
        """
        insert into social_content_issue_assignments (
            social_content_id, assignment_version, assignment_status, issue_id, similarity,
            cluster_id, assigned_at, created_at, updated_at, cluster_probability,
            cluster_outlier_score, similarity_source, event_consistency_status,
            event_consistency_reasons
        )
        select
            dm.canonical_id,
            a.assignment_version,
            a.assignment_status,
            a.issue_id,
            a.similarity,
            a.cluster_id,
            a.assigned_at,
            a.created_at,
            a.updated_at,
            a.cluster_probability,
            a.cluster_outlier_score,
            a.similarity_source,
            a.event_consistency_status,
            a.event_consistency_reasons
        from social_content_issue_assignments a
        join social_content_dedup_map dm on dm.duplicate_id = a.social_content_id
        on conflict (social_content_id, assignment_version) do update
        set assignment_status = excluded.assignment_status,
            issue_id = coalesce(excluded.issue_id, social_content_issue_assignments.issue_id),
            similarity = coalesce(excluded.similarity, social_content_issue_assignments.similarity),
            cluster_id = coalesce(excluded.cluster_id, social_content_issue_assignments.cluster_id),
            assigned_at = coalesce(excluded.assigned_at, social_content_issue_assignments.assigned_at),
            cluster_probability = coalesce(
                excluded.cluster_probability,
                social_content_issue_assignments.cluster_probability
            ),
            cluster_outlier_score = coalesce(
                excluded.cluster_outlier_score,
                social_content_issue_assignments.cluster_outlier_score
            ),
            similarity_source = coalesce(
                excluded.similarity_source,
                social_content_issue_assignments.similarity_source
            ),
            event_consistency_status = coalesce(
                excluded.event_consistency_status,
                social_content_issue_assignments.event_consistency_status
            ),
            event_consistency_reasons = coalesce(
                excluded.event_consistency_reasons,
                social_content_issue_assignments.event_consistency_reasons
            ),
            updated_at = greatest(excluded.updated_at, social_content_issue_assignments.updated_at)
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1
                from information_schema.columns
                where table_name = 'content_crawl_jobs'
                  and column_name = 'content_id'
            ) then
                update content_crawl_jobs j
                set content_id = dm.canonical_id
                from social_content_dedup_map dm
                where j.content_id = dm.duplicate_id;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        delete from social_comments
        where content_id in (select duplicate_id from social_content_dedup_map)
        """
    )
    op.execute(
        """
        delete from social_content_enrichments
        where social_content_id in (select duplicate_id from social_content_dedup_map)
        """
    )
    op.execute(
        """
        delete from social_content_embeddings
        where social_content_id in (select duplicate_id from social_content_dedup_map)
        """
    )
    op.execute(
        """
        delete from social_content_issue_assignments
        where social_content_id in (select duplicate_id from social_content_dedup_map)
        """
    )
    op.execute(
        """
        delete from social_contents
        where id in (select duplicate_id from social_content_dedup_map)
        """
    )
    op.execute(
        """
        alter table social_contents
            add constraint social_contents_platform_external_id_key unique (platform, external_id)
        """
    )


def downgrade() -> None:
    raise NotImplementedError("Downgrade for platform-based external IDs is not supported.")
