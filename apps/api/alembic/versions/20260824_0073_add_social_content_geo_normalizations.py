from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260824_0073"
down_revision = "20260822_0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists social_content_geo_normalizations (
            id bigserial primary key,
            social_content_id bigint not null,
            content_enrichment_id bigint not null,
            location_raw varchar(180) not null,
            location_context varchar(180) null,
            account_geo_context jsonb null,
            status varchar(20) not null,
            canonical_name varchar(220) null,
            geo_reference_id varchar(80) null,
            country varchar(80) null,
            province_code varchar(20) null,
            province varchar(180) null,
            regency_code varchar(20) null,
            regency varchar(180) null,
            district_code varchar(20) null,
            district varchar(180) null,
            village_code varchar(20) null,
            village varchar(180) null,
            latitude double precision null,
            longitude double precision null,
            match_method varchar(80) null,
            match_score numeric(5, 4) null,
            normalizer_version varchar(40) not null,
            error_message text null,
            processed_at timestamptz not null default now(),
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint social_content_geo_normalizations_social_content_id_fkey
                foreign key (social_content_id) references social_contents(id) on delete cascade,
            constraint social_content_geo_normalizations_content_enrichment_id_fkey
                foreign key (content_enrichment_id) references social_content_enrichments(id) on delete cascade,
            constraint social_content_geo_normalizations_enrichment_version_key
                unique (content_enrichment_id, normalizer_version),
            constraint social_content_geo_normalizations_status_check
                check (
                    status in (
                        'MATCHED',
                        'PARTIAL_MATCH',
                        'AMBIGUOUS',
                        'UNRESOLVED',
                        'FOREIGN',
                        'MULTI_LOCATION',
                        'NOT_GEOGRAPHIC',
                        'ERROR'
                    )
                ),
            constraint social_content_geo_normalizations_account_context_check
                check (account_geo_context is null or jsonb_typeof(account_geo_context) = 'object'),
            constraint social_content_geo_normalizations_match_score_check
                check (match_score is null or match_score between 0 and 1),
            constraint social_content_geo_normalizations_coordinate_check
                check (
                    (latitude is null or latitude between -90 and 90)
                    and (longitude is null or longitude between -180 and 180)
                )
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_geo_normalizations_content_id
        on social_content_geo_normalizations (social_content_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_geo_normalizations_status
        on social_content_geo_normalizations (status, processed_at desc)
        """
    )
    op.execute(
        """
        create index if not exists idx_social_content_geo_normalizations_processed_at
        on social_content_geo_normalizations (processed_at desc)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_social_content_geo_normalizations_processed_at")
    op.execute("drop index if exists idx_social_content_geo_normalizations_status")
    op.execute("drop index if exists idx_social_content_geo_normalizations_content_id")
    op.execute("drop table if exists social_content_geo_normalizations")
