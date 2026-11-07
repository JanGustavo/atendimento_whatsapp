"""Documentos enviados no atendimento."""

import sqlalchemy as sa
from alembic import op

revision = "0024_documentos_atendimento"
down_revision = "0023_configuracao_bot"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("mensagens") as batch:
        batch.add_column(sa.Column("documento_chave", sa.String(40), nullable=True))
        batch.add_column(sa.Column("documento_nome", sa.String(120), nullable=True))
        batch.add_column(sa.Column("documento_mime", sa.String(120), nullable=True))
        batch.create_unique_constraint("uq_mensagens_documento_chave", ["documento_chave"])


def downgrade():
    with op.batch_alter_table("mensagens") as batch:
        batch.drop_constraint("uq_mensagens_documento_chave", type_="unique")
        batch.drop_column("documento_mime")
        batch.drop_column("documento_nome")
        batch.drop_column("documento_chave")
