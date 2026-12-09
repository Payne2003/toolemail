"""Add cloudflare_generated_emails table for Cloudflare Email Manager bulk generation.

Revision ID: 0002_cf_generated
Revises: 0001_initial
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_cf_generated"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "cloudflare_generated_emails" in inspector.get_table_names():
        return

    op.create_table(
        "cloudflare_generated_emails",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("domain", sa.String(255), nullable=False),
        sa.Column("prefix", sa.String(80), nullable=False, server_default=""),
        sa.Column("naming_style", sa.String(24), nullable=False, server_default="SEQUENTIAL"),
        sa.Column("mode", sa.String(24), nullable=False, server_default="CATCH_ALL"),
        sa.Column("destination_email", sa.String(320), nullable=False, server_default=""),
        sa.Column("cloudflare_rule_id", sa.String(120), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by", sa.String(160), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", name="uq_cloudflare_generated_emails_email"),
    )
    op.create_index("ix_cloudflare_generated_emails_email", "cloudflare_generated_emails", ["email"])
    op.create_index("ix_cloudflare_generated_emails_domain", "cloudflare_generated_emails", ["domain"])
    op.create_index("ix_cf_gen_domain_mode", "cloudflare_generated_emails", ["domain", "mode"])
    op.create_index("ix_cf_gen_created", "cloudflare_generated_emails", ["created_at"])


def downgrade() -> None:
    op.drop_table("cloudflare_generated_emails")
