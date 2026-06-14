"""add multilingual kb fields

Revision ID: 002
Revises: 001
Create Date: 2026-04-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("kb_entries", sa.Column("chroma_doc_id_hi", sa.String(120), nullable=True))
    op.add_column("kb_entries", sa.Column("chroma_doc_id_ta", sa.String(120), nullable=True))
    op.add_column("kb_entries", sa.Column("audio_en_r2_key", sa.String(512), nullable=True))
    op.add_column("kb_entries", sa.Column("audio_hi_r2_key", sa.String(512), nullable=True))
    op.add_column("kb_entries", sa.Column("audio_ta_r2_key", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("kb_entries", "audio_ta_r2_key")
    op.drop_column("kb_entries", "audio_hi_r2_key")
    op.drop_column("kb_entries", "audio_en_r2_key")
    op.drop_column("kb_entries", "chroma_doc_id_ta")
    op.drop_column("kb_entries", "chroma_doc_id_hi")
