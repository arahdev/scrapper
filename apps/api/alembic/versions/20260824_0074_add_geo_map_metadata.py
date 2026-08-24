from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260824_0074"
down_revision = "20260824_0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            add column if not exists geo_type varchar(20) null,
            add column if not exists map_resolution varchar(20) null,
            add column if not exists coordinate_source varchar(20) null,
            add column if not exists coordinate_accuracy varchar(20) null
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_geo_type_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            add constraint social_content_geo_normalizations_geo_type_check
            check (
                geo_type is null
                or geo_type in (
                    'ADMIN',
                    'STREET',
                    'PLACE',
                    'POI',
                    'NATURAL',
                    'MULTI_LOCATION',
                    'FOREIGN',
                    'UNKNOWN',
                    'NOT_GEOGRAPHIC'
                )
            )
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_map_resolution_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            add constraint social_content_geo_normalizations_map_resolution_check
            check (
                map_resolution is null
                or map_resolution in (
                    'POI',
                    'STREET',
                    'VILLAGE',
                    'DISTRICT',
                    'REGENCY_CITY',
                    'PROVINCE',
                    'COUNTRY'
                )
            )
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_coordinate_source_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            add constraint social_content_geo_normalizations_coordinate_source_check
            check (
                coordinate_source is null
                or coordinate_source in (
                    'OSM',
                    'ADMIN_BOUNDARY',
                    'GEO_REFERENCE'
                )
            )
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_coordinate_accuracy_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            add constraint social_content_geo_normalizations_coordinate_accuracy_check
            check (
                coordinate_accuracy is null
                or coordinate_accuracy in (
                    'EXACT',
                    'REPRESENTATIVE',
                    'APPROXIMATE'
                )
            )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_coordinate_accuracy_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_coordinate_source_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_map_resolution_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop constraint if exists social_content_geo_normalizations_geo_type_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_geo_normalizations
            drop column if exists coordinate_accuracy,
            drop column if exists coordinate_source,
            drop column if exists map_resolution,
            drop column if exists geo_type
        """
    )
