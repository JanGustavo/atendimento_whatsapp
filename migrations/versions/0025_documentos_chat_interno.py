"""Documentos no chat interno (mensagens diretas e de grupo)."""

import sqlalchemy as sa
from alembic import op

revision = "0025_documentos_chat_interno"
down_revision = "0024_documentos_atendimento"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("mensagens_internas") as batch:
        batch.add_column(sa.Column("documento_chave", sa.String(40), nullable=True))
        batch.add_column(sa.Column("documento_nome", sa.String(120), nullable=True))
        batch.add_column(sa.Column("documento_mime", sa.String(120), nullable=True))
        batch.create_unique_constraint("uq_mensagens_internas_documento_chave", ["documento_chave"])

    with op.batch_alter_table("mensagens_grupo") as batch:
        batch.add_column(sa.Column("documento_chave", sa.String(40), nullable=True))
        batch.add_column(sa.Column("documento_nome", sa.String(120), nullable=True))
        batch.add_column(sa.Column("documento_mime", sa.String(120), nullable=True))
        batch.create_unique_constraint("uq_mensagens_grupo_documento_chave", ["documento_chave"])


def downgrade():
    with op.batch_alter_table("mensagens_grupo") as batch:
        batch.drop_constraint("uq_mensagens_grupo_documento_chave", type_="unique")
        batch.drop_column("documento_mime")
        batch.drop_column("documento_nome")
        batch.drop_column("documento_chave")

    with op.batch_alter_table("mensagens_internas") as batch:
        batch.drop_constraint("uq_mensagens_internas_documento_chave", type_="unique")
        batch.drop_column("documento_mime")
        batch.drop_column("documento_nome")
        batch.drop_column("documento_chave")
