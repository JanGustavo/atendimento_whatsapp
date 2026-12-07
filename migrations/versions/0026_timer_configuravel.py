"""Prazos do atendimento configuráveis pelo gestor."""

import sqlalchemy as sa
from alembic import op

revision = "0026_timer_configuravel"
down_revision = "0025_documentos_chat_interno"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("configuracao_bot") as batch:
        batch.add_column(sa.Column("timer_espera_segundos", sa.Integer(), nullable=False, server_default="90"))
        batch.add_column(sa.Column("timer_aviso_segundos", sa.Integer(), nullable=False, server_default="60"))
        batch.add_column(sa.Column("timer_maximo_segundos", sa.Integer(), nullable=False, server_default="210"))


def downgrade():
    with op.batch_alter_table("configuracao_bot") as batch:
        batch.drop_column("timer_maximo_segundos")
        batch.drop_column("timer_aviso_segundos")
        batch.drop_column("timer_espera_segundos")
