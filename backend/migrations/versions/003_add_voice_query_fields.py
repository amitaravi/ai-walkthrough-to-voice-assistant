"""add voice query fields

Revision ID: 003
Revises: 002
Create Date: 2026-04-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("queries", sa.Column("audio_input_r2_key", sa.String(512), nullable=True))
    op.add_column("queries", sa.Column("response_audio_r2_key", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("queries", "response_audio_r2_key")
    op.drop_column("queries", "audio_input_r2_key")
