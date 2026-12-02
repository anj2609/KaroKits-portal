"""research runs: the 'improving' status (the improvement round between two scorings)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02 12:00:00
"""
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None

OLD = "status in ('queued','collecting','mechanics','ideas','scoring','done','failed')"
NEW = "status in ('queued','collecting','mechanics','ideas','scoring','improving','done','failed')"


def upgrade() -> None:
    with op.batch_alter_table('research_runs') as b:
        b.drop_constraint('ck_research_run_status', type_='check')
        b.create_check_constraint('ck_research_run_status', NEW)


def downgrade() -> None:
    op.execute("UPDATE research_runs SET status = 'scoring' WHERE status = 'improving'")
    with op.batch_alter_table('research_runs') as b:
        b.drop_constraint('ck_research_run_status', type_='check')
        b.create_check_constraint('ck_research_run_status', OLD)
