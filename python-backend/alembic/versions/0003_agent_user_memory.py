from alembic import op
import sqlalchemy as sa
revision = '0003_agent_user_memory'
down_revision = '0002_agent_conversation'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('t_python_agent_user_memory', sa.Column('user_id', sa.String(64), primary_key=True), sa.Column('content', sa.Text(), nullable=False))

def downgrade():
    op.drop_table('t_python_agent_user_memory')
