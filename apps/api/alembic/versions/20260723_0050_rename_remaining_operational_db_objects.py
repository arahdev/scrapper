from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260723_0050"
down_revision = "20260723_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter index if exists idx_social_pipeline_executions_platform_started_at
            rename to idx_pipeline_runs_platform_started_at
        """
    )
    op.execute(
        """
        alter index if exists idx_social_pipeline_executions_platform_job_type_target_status
            rename to idx_pipeline_runs_platform_job_type_target_status
        """
    )
    op.execute(
        """
        alter index if exists idx_social_extraction_jobs_job_id
            rename to idx_content_crawl_jobs_job_id
        """
    )
    op.execute(
        """
        alter index if exists idx_social_extraction_jobs_platform_created_at
            rename to idx_content_crawl_jobs_platform_created_at
        """
    )
    op.execute(
        """
        alter index if exists idx_social_extraction_jobs_pipeline_job_id
            rename to idx_content_crawl_jobs_pipeline_job_id
        """
    )
    op.execute(
        """
        alter index if exists social_extraction_configs_platform_mode_name_unique_idx
            rename to content_crawl_configs_platform_mode_name_unique_idx
        """
    )
    op.execute(
        """
        alter index if exists idx_social_issue_detection_jobs_platform_started
            rename to idx_issue_detection_jobs_platform_started
        """
    )
    op.execute(
        """
        alter index if exists idx_social_issue_detection_jobs_status_updated
            rename to idx_issue_detection_jobs_status_updated
        """
    )
    op.execute(
        """
        alter index if exists idx_social_issue_detection_jobs_celery_task
            rename to idx_issue_detection_jobs_celery_task
        """
    )
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from pg_constraint where conname = 'social_pipeline_executions_pkey'
            ) then
                alter table pipeline_runs
                    rename constraint social_pipeline_executions_pkey to pipeline_runs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_pipeline_statuses_pkey'
            ) then
                alter table pipeline_statuses
                    rename constraint social_pipeline_statuses_pkey to pipeline_statuses_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_extraction_jobs_pkey'
            ) then
                alter table content_crawl_jobs
                    rename constraint social_extraction_jobs_pkey to content_crawl_jobs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_extraction_jobs_target_account_id_fkey'
            ) then
                alter table content_crawl_jobs
                    rename constraint social_extraction_jobs_target_account_id_fkey
                    to content_crawl_jobs_target_account_id_fkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_extraction_jobs_config_id_fkey'
            ) then
                alter table content_crawl_jobs
                    rename constraint social_extraction_jobs_config_id_fkey
                    to content_crawl_jobs_config_id_fkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_extraction_configs_pkey'
            ) then
                alter table content_crawl_configs
                    rename constraint social_extraction_configs_pkey to content_crawl_configs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_content_enrichment_configs_pkey'
            ) then
                alter table content_enrichment_configs
                    rename constraint social_content_enrichment_configs_pkey
                    to content_enrichment_configs_pkey;
            end if;

            if exists (
                select 1
                from pg_constraint
                where conname = 'social_content_enrichment_configs_provider_model_prompt_key'
            ) then
                alter table content_enrichment_configs
                    rename constraint social_content_enrichment_configs_provider_model_prompt_key
                    to content_enrichment_configs_provider_model_prompt_key;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_issue_detection_jobs_pkey'
            ) then
                alter table issue_detection_jobs
                    rename constraint social_issue_detection_jobs_pkey to issue_detection_jobs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_issue_detection_jobs_status_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint social_issue_detection_jobs_status_check
                    to issue_detection_jobs_status_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_issue_detection_jobs_retry_count_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint social_issue_detection_jobs_retry_count_check
                    to issue_detection_jobs_retry_count_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_issue_detection_jobs_input_token_count_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint social_issue_detection_jobs_input_token_count_check
                    to issue_detection_jobs_input_token_count_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'social_issue_detection_jobs_output_token_count_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint social_issue_detection_jobs_output_token_count_check
                    to issue_detection_jobs_output_token_count_check;
            end if;
        end
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        do $$
        begin
            if exists (
                select 1 from pg_constraint where conname = 'issue_detection_jobs_output_token_count_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint issue_detection_jobs_output_token_count_check
                    to social_issue_detection_jobs_output_token_count_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'issue_detection_jobs_input_token_count_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint issue_detection_jobs_input_token_count_check
                    to social_issue_detection_jobs_input_token_count_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'issue_detection_jobs_retry_count_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint issue_detection_jobs_retry_count_check
                    to social_issue_detection_jobs_retry_count_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'issue_detection_jobs_status_check'
            ) then
                alter table issue_detection_jobs
                    rename constraint issue_detection_jobs_status_check
                    to social_issue_detection_jobs_status_check;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'issue_detection_jobs_pkey'
            ) then
                alter table issue_detection_jobs
                    rename constraint issue_detection_jobs_pkey to social_issue_detection_jobs_pkey;
            end if;

            if exists (
                select 1
                from pg_constraint
                where conname = 'content_enrichment_configs_provider_model_prompt_key'
            ) then
                alter table content_enrichment_configs
                    rename constraint content_enrichment_configs_provider_model_prompt_key
                    to social_content_enrichment_configs_provider_model_prompt_key;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'content_enrichment_configs_pkey'
            ) then
                alter table content_enrichment_configs
                    rename constraint content_enrichment_configs_pkey
                    to social_content_enrichment_configs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'content_crawl_configs_pkey'
            ) then
                alter table content_crawl_configs
                    rename constraint content_crawl_configs_pkey to social_extraction_configs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'content_crawl_jobs_config_id_fkey'
            ) then
                alter table content_crawl_jobs
                    rename constraint content_crawl_jobs_config_id_fkey
                    to social_extraction_jobs_config_id_fkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'content_crawl_jobs_target_account_id_fkey'
            ) then
                alter table content_crawl_jobs
                    rename constraint content_crawl_jobs_target_account_id_fkey
                    to social_extraction_jobs_target_account_id_fkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'content_crawl_jobs_pkey'
            ) then
                alter table content_crawl_jobs
                    rename constraint content_crawl_jobs_pkey to social_extraction_jobs_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'pipeline_statuses_pkey'
            ) then
                alter table pipeline_statuses
                    rename constraint pipeline_statuses_pkey to social_pipeline_statuses_pkey;
            end if;

            if exists (
                select 1 from pg_constraint where conname = 'pipeline_runs_pkey'
            ) then
                alter table pipeline_runs
                    rename constraint pipeline_runs_pkey to social_pipeline_executions_pkey;
            end if;
        end
        $$;
        """
    )
    op.execute(
        """
        alter index if exists idx_issue_detection_jobs_celery_task
            rename to idx_social_issue_detection_jobs_celery_task
        """
    )
    op.execute(
        """
        alter index if exists idx_issue_detection_jobs_status_updated
            rename to idx_social_issue_detection_jobs_status_updated
        """
    )
    op.execute(
        """
        alter index if exists idx_issue_detection_jobs_platform_started
            rename to idx_social_issue_detection_jobs_platform_started
        """
    )
    op.execute(
        """
        alter index if exists content_crawl_configs_platform_mode_name_unique_idx
            rename to social_extraction_configs_platform_mode_name_unique_idx
        """
    )
    op.execute(
        """
        alter index if exists idx_content_crawl_jobs_pipeline_job_id
            rename to idx_social_extraction_jobs_pipeline_job_id
        """
    )
    op.execute(
        """
        alter index if exists idx_content_crawl_jobs_platform_created_at
            rename to idx_social_extraction_jobs_platform_created_at
        """
    )
    op.execute(
        """
        alter index if exists idx_content_crawl_jobs_job_id
            rename to idx_social_extraction_jobs_job_id
        """
    )
    op.execute(
        """
        alter index if exists idx_pipeline_runs_platform_job_type_target_status
            rename to idx_social_pipeline_executions_platform_job_type_target_status
        """
    )
    op.execute(
        """
        alter index if exists idx_pipeline_runs_platform_started_at
            rename to idx_social_pipeline_executions_platform_started_at
        """
    )
