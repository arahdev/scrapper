from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260902_0081"
down_revision = "20260831_0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists portal_api_audit_logs (
            id bigserial primary key,
            timestamp timestamptz not null,
            user_id uuid null,
            client_ip text null,
            method text not null,
            endpoint text not null,
            path text not null,
            response_status integer not null,
            duration_ms integer not null,
            result_count integer null,
            resource_type text null,
            resource_id text null,
            page integer null,
            page_size integer null,
            date_from date null,
            date_to date null,
            requested_range_days integer null,
            platform text null,
            topic text null,
            region text null,
            include_history boolean null,
            query_params_json jsonb not null default '{}'::jsonb,
            user_agent text null,
            request_id text null,
            created_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        create table if not exists portal_security_events (
            id bigserial primary key,
            event_type text not null,
            severity text not null,
            user_id uuid null,
            client_ip text null,
            endpoint text not null,
            detected_at timestamptz not null,
            window_start timestamptz not null,
            window_end timestamptz not null,
            request_count integer not null,
            metadata_json jsonb not null default '{}'::jsonb,
            created_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index if not exists idx_portal_audit_timestamp on portal_api_audit_logs (timestamp)")
    op.execute("create index if not exists idx_portal_audit_user_timestamp on portal_api_audit_logs (user_id, timestamp)")
    op.execute("create index if not exists idx_portal_audit_endpoint_timestamp on portal_api_audit_logs (endpoint, timestamp)")
    op.execute("create index if not exists idx_portal_audit_client_ip_timestamp on portal_api_audit_logs (client_ip, timestamp)")
    op.execute("create index if not exists idx_portal_security_events_detected_at on portal_security_events (detected_at)")
    op.execute("create index if not exists idx_portal_security_events_user_detected on portal_security_events (user_id, detected_at)")


def downgrade() -> None:
    op.execute("drop index if exists idx_portal_security_events_user_detected")
    op.execute("drop index if exists idx_portal_security_events_detected_at")
    op.execute("drop index if exists idx_portal_audit_client_ip_timestamp")
    op.execute("drop index if exists idx_portal_audit_endpoint_timestamp")
    op.execute("drop index if exists idx_portal_audit_user_timestamp")
    op.execute("drop index if exists idx_portal_audit_timestamp")
    op.execute("drop table if exists portal_security_events")
    op.execute("drop table if exists portal_api_audit_logs")
