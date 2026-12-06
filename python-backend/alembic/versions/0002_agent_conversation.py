"""Persist independent Agent conversation and confirmation state."""
from alembic import op
import sqlalchemy as sa

revision = "0002_agent_conversation"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "t_python_agent_conversation",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
    )
    op.create_index("ix_t_python_agent_conversation_user_id", "t_python_agent_conversation", ["user_id"])


def downgrade():
    op.drop_index("ix_t_python_agent_conversation_user_id", table_name="t_python_agent_conversation")
    op.drop_table("t_python_agent_conversation")
