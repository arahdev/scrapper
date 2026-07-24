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
           or lower(name) in (
                'instagram', 'facebook', 'youtube',
                'tiktok', 'twitter', 'threads'
           )
        """
    )

    op.execute(
        """
        update social_platforms
        set platform_code = upper(
            left(
                regexp_replace(
                    coalesce(display_name, name),
                    '[^A-Za-z0-9]+',
                    '',
                    'g'
                ),
                2
            )
        )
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
        where lower(sp.name) = lower(c.platform)
          and nullif(btrim(c.shortcode), '') is not null
        """
    )

    # Empty external IDs must be NULL. PostgreSQL unique constraints allow
    # multiple NULL values, but do not allow duplicate empty strings.
    op.execute(
        """
        update social_contents
        set external_id = null
        where nullif(btrim(coalesce(external_id, '')), '') is null
        """
    )

    op.execute(
        """
        update social_comments sc
        set comment_external_id = case
            when sc.comment_external_id like concat(sp.platform_code, '-%')
                then sc.comment_external_id
            when c.target_account_id is not null
                 and sc.comment_external_id like concat(c.target_account_id::text, '-%')
                then concat(
                    sp.platform_code,
                    '-',
                    substring(
                        sc.comment_external_id
                        from char_length(c.target_account_id::text) + 2
                    )
                )
            else concat(sp.platform_code, '-', sc.comment_external_id)
        end
        from social_contents c
        join social_platforms sp on lower(sp.name) = lower(c.platform)
        where c.id = sc.content_id
          and nullif(btrim(sc.comment_external_id), '') is not null
        """
    )

    # This map contains every member of a duplicate group, including the
    # canonical row itself. Child-table ranking must compare canonical and
    # duplicate records together so a better canonical value cannot be
    # overwritten by a lower-quality duplicate value.
    op.execute(
        """
        create temporary table social_content_member_map on commit drop as
        select
            id as member_id,
            min(id) over (partition by platform, external_id) as canonical_id
        from social_contents
        where external_id is not null
        """
    )

    op.execute(
        """
        create index on social_content_member_map (member_id)
        """
    )

    op.execute(
        """
        create index on social_content_member_map (canonical_id)
        """
    )

    op.execute(
        """
        create temporary table social_content_dedup_map on commit drop as
        select member_id as duplicate_id, canonical_id
        from social_content_member_map
        where member_id <> canonical_id
        """
    )

    op.execute(
        """
        create index on social_content_dedup_map (duplicate_id)
        """
    )

    # Consolidate comments from both canonical and duplicate content rows.
    # The ranking favors the most complete and most recent comment record.
    op.execute(
        """
        with ranked_comments as (
            select
                mm.canonical_id,
                sc.platform,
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
                sc.username_picture_url,
                row_number() over (
                    partition by mm.canonical_id, sc.comment_external_id
                    order by
                        (
                            (sc.comment_text is not null)::int
                            + (sc.username is not null)::int
                            + (sc.social_user_id is not null)::int
                            + (sc.comment_url is not null)::int
                            + (sc.username_picture_url is not null)::int
                        ) desc,
                        sc.commented_at desc nulls last,
                        sc.updated_at desc nulls last,
                        sc.created_at desc nulls last,
                        sc.id desc
                ) as rn
            from social_comments sc
            join social_content_member_map mm
              on mm.member_id = sc.content_id
        )
        insert into social_comments (
            platform,
            content_id,
            social_user_id,
            comment_external_id,
            parent_comment_id,
            username,
            comment_text,
            like_count,
            reply_count,
            commented_at,
            created_at,
            updated_at,
            comment_url,
            username_picture_url
        )
        select
            rc.platform,
            rc.canonical_id,
            rc.social_user_id,
            rc.comment_external_id,
            rc.parent_comment_id,
            rc.username,
            rc.comment_text,
            rc.like_count,
            rc.reply_count,
            rc.commented_at,
            rc.created_at,
            rc.updated_at,
            rc.comment_url,
            rc.username_picture_url
        from ranked_comments rc
        where rc.rn = 1
        on conflict (content_id, comment_external_id) do update
        set platform = excluded.platform,
            social_user_id = excluded.social_user_id,
            parent_comment_id = excluded.parent_comment_id,
            username = excluded.username,
            username_picture_url = excluded.username_picture_url,
            comment_text = excluded.comment_text,
            like_count = excluded.like_count,
            reply_count = excluded.reply_count,
            commented_at = excluded.commented_at,
            comment_url = excluded.comment_url,
            updated_at = greatest(
                excluded.updated_at,
                social_comments.updated_at
            )
        """
    )

    # Map every old comment ID to the retained comment ID, then repair reply
    # references before duplicate comments are deleted.
    op.execute(
        """
        create temporary table social_comment_rekey_map on commit drop as
        select
            old_comment.id as old_comment_id,
            retained_comment.id as retained_comment_id
        from social_comments old_comment
        join social_content_member_map mm
          on mm.member_id = old_comment.content_id
        join social_comments retained_comment
          on retained_comment.content_id = mm.canonical_id
         and retained_comment.comment_external_id
             is not distinct from old_comment.comment_external_id
        where old_comment.id <> retained_comment.id
        """
    )

    op.execute(
        """
        create index on social_comment_rekey_map (old_comment_id)
        """
    )

    op.execute(
        """
        update social_comments child
        set parent_comment_id = crm.retained_comment_id
        from social_comment_rekey_map crm
        where child.parent_comment_id = crm.old_comment_id
        """
    )

    # Consolidate enrichment records. Since canonical and duplicate records
    # are ranked together, the selected row can safely replace the target row.
    op.execute(
        """
        with normalized_enrichments as (
            select
                mm.canonical_id,
                e.id,
                e.config_id,
                case
                    when e.enrichment_status = 'SKIPPED' then false
                    when e.enrichment_status = 'DONE' then true
                    else e.should_enrich
                end as should_enrich,
                case
                    when e.enrichment_status = 'DONE' then null
                    when e.enrichment_status = 'SKIPPED'
                        then coalesce(e.skip_reason, 'OTHER')
                    else e.skip_reason
                end as skip_reason,
                case
                    when e.enrichment_status = 'SKIPPED' then null
                    else e.primary_topic
                end as primary_topic,
                case
                    when e.enrichment_status = 'SKIPPED' then null
                    else e.subtopic
                end as subtopic,
                case
                    when e.enrichment_status = 'DONE'
                         and e.primary_topic is not null
                         and e.subtopic is not null
                        then 'DONE'
                    when e.enrichment_status = 'SKIPPED'
                        then 'SKIPPED'
                    else e.enrichment_status
                end as enrichment_status,
                e.input_text_hash,
                e.input_token_count,
                e.output_token_count,
                e.error_message,
                e.processed_at,
                e.created_at,
                e.updated_at
            from social_content_enrichments e
            join social_content_member_map mm
              on mm.member_id = e.social_content_id
        ),
        ranked_enrichments as (
            select
                ne.*,
                row_number() over (
                    partition by ne.canonical_id, ne.config_id
                    order by
                        case
                            when ne.enrichment_status = 'DONE'
                                 and ne.primary_topic is not null
                                 and ne.subtopic is not null then 1
                            when ne.enrichment_status = 'SKIPPED' then 2
                            when ne.enrichment_status = 'PROCESSING' then 3
                            when ne.enrichment_status = 'PENDING' then 4
                            else 5
                        end,
                        ne.processed_at desc nulls last,
                        ne.updated_at desc nulls last,
                        ne.created_at desc nulls last,
                        ne.id desc
                ) as rn
            from normalized_enrichments ne
        )
        insert into social_content_enrichments (
            social_content_id,
            should_enrich,
            skip_reason,
            primary_topic,
            subtopic,
            enrichment_status,
            input_text_hash,
            input_token_count,
            output_token_count,
            error_message,
            processed_at,
            created_at,
            updated_at,
            config_id
        )
        select
            re.canonical_id,
            re.should_enrich,
            re.skip_reason,
            re.primary_topic,
            re.subtopic,
            re.enrichment_status,
            re.input_text_hash,
            re.input_token_count,
            re.output_token_count,
            re.error_message,
            re.processed_at,
            re.created_at,
            re.updated_at,
            re.config_id
        from ranked_enrichments re
        where re.rn = 1
        on conflict (social_content_id, config_id) do update
        set should_enrich = excluded.should_enrich,
            skip_reason = excluded.skip_reason,
            primary_topic = excluded.primary_topic,
            subtopic = excluded.subtopic,
            enrichment_status = excluded.enrichment_status,
            input_text_hash = excluded.input_text_hash,
            input_token_count = excluded.input_token_count,
            output_token_count = excluded.output_token_count,
            error_message = excluded.error_message,
            processed_at = excluded.processed_at,
            updated_at = greatest(
                excluded.updated_at,
                social_content_enrichments.updated_at
            )
        """
    )

    # Consolidate embeddings while ensuring a completed vector always wins
    # over processing, pending, or failed records.
    op.execute(
        """
        with ranked_embeddings as (
            select
                mm.canonical_id,
                e.embedding_status,
                e.embedding_model,
                e.embedding_version,
                e.embedding,
                e.error_message,
                e.processed_at,
                e.created_at,
                e.updated_at,
                row_number() over (
                    partition by
                        mm.canonical_id,
                        e.embedding_model,
                        e.embedding_version
                    order by
                        case
                            when e.embedding_status = 'COMPLETED'
                                 and e.embedding is not null then 1
                            when e.embedding is not null then 2
                            when e.embedding_status = 'PROCESSING' then 3
                            when e.embedding_status = 'PENDING' then 4
                            else 5
                        end,
                        e.processed_at desc nulls last,
                        e.updated_at desc nulls last,
                        e.created_at desc nulls last,
                        e.id desc
                ) as rn
            from social_content_embeddings e
            join social_content_member_map mm
              on mm.member_id = e.social_content_id
        )
        insert into social_content_embeddings (
            social_content_id,
            embedding_status,
            embedding_model,
            embedding_version,
            embedding,
            error_message,
            processed_at,
            created_at,
            updated_at
        )
        select
            re.canonical_id,
            re.embedding_status,
            re.embedding_model,
            re.embedding_version,
            re.embedding,
            re.error_message,
            re.processed_at,
            re.created_at,
            re.updated_at
        from ranked_embeddings re
        where re.rn = 1
        on conflict (
            social_content_id,
            embedding_model,
            embedding_version
        ) do update
        set embedding_status = excluded.embedding_status,
            embedding = excluded.embedding,
            error_message = excluded.error_message,
            processed_at = excluded.processed_at,
            updated_at = greatest(
                excluded.updated_at,
                social_content_embeddings.updated_at
            )
        """
    )

    # Consolidate issue assignments while ensuring a valid ASSIGNED record
    # cannot be downgraded by a duplicate PENDING/LOW_CONFIDENCE record.
    op.execute(
        """
        with ranked_assignments as (
            select
                mm.canonical_id,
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
                a.event_consistency_reasons,
                row_number() over (
                    partition by mm.canonical_id, a.assignment_version
                    order by
                        case
                            when a.assignment_status = 'ASSIGNED'
                                 and a.issue_id is not null then 1
                            when a.assignment_status = 'LOW_CONFIDENCE' then 2
                            when a.assignment_status = 'PENDING' then 3
                            else 4
                        end,
                        a.assigned_at desc nulls last,
                        a.updated_at desc nulls last,
                        a.created_at desc nulls last,
                        a.id desc
                ) as rn
            from social_content_issue_assignments a
            join social_content_member_map mm
              on mm.member_id = a.social_content_id
        )
        insert into social_content_issue_assignments (
            social_content_id,
            assignment_version,
            assignment_status,
            issue_id,
            similarity,
            cluster_id,
            assigned_at,
            created_at,
            updated_at,
            cluster_probability,
            cluster_outlier_score,
            similarity_source,
            event_consistency_status,
            event_consistency_reasons
        )
        select
            ra.canonical_id,
            ra.assignment_version,
            ra.assignment_status,
            ra.issue_id,
            ra.similarity,
            ra.cluster_id,
            ra.assigned_at,
            ra.created_at,
            ra.updated_at,
            ra.cluster_probability,
            ra.cluster_outlier_score,
            ra.similarity_source,
            ra.event_consistency_status,
            ra.event_consistency_reasons
        from ranked_assignments ra
        where ra.rn = 1
        on conflict (social_content_id, assignment_version) do update
        set assignment_status = excluded.assignment_status,
            issue_id = excluded.issue_id,
            similarity = excluded.similarity,
            cluster_id = excluded.cluster_id,
            assigned_at = excluded.assigned_at,
            cluster_probability = excluded.cluster_probability,
            cluster_outlier_score = excluded.cluster_outlier_score,
            similarity_source = excluded.similarity_source,
            event_consistency_status = excluded.event_consistency_status,
            event_consistency_reasons = excluded.event_consistency_reasons,
            updated_at = greatest(
                excluded.updated_at,
                social_content_issue_assignments.updated_at
            )
        """
    )

    # Rekey optional crawl jobs before deleting duplicate content rows.
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1
                from information_schema.columns
                where table_schema = current_schema()
                  and table_name = 'content_crawl_jobs'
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
        where content_id in (
            select duplicate_id from social_content_dedup_map
        )
        """
    )

    op.execute(
        """
        delete from social_content_enrichments
        where social_content_id in (
            select duplicate_id from social_content_dedup_map
        )
        """
    )

    op.execute(
        """
        delete from social_content_embeddings
        where social_content_id in (
            select duplicate_id from social_content_dedup_map
        )
        """
    )

    op.execute(
        """
        delete from social_content_issue_assignments
        where social_content_id in (
            select duplicate_id from social_content_dedup_map
        )
        """
    )

    op.execute(
        """
        delete from social_contents
        where id in (
            select duplicate_id from social_content_dedup_map
        )
        """
    )

    op.execute(
        """
        alter table social_contents
            add constraint social_contents_platform_external_id_key
            unique (platform, external_id)
        """
    )


def downgrade() -> None:
    raise NotImplementedError(
        "Downgrade for platform-based external IDs is not supported."
    )