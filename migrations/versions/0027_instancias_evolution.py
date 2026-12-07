"""Sessões Evolution por usuário e origem de cada conversa."""

import sqlalchemy as sa
from alembic import op

revision = "0027_instancias_evolution"
down_revision = "0026_timer_configuravel"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "instancias_whatsapp",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(80), nullable=False, unique=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id"), unique=True),
        sa.Column("numero", sa.String(30)),
        sa.Column("estado", sa.String(20), nullable=False, server_default="desconectado"),
        sa.Column("verificada_em", sa.DateTime()),
        sa.Column("desconectada_em", sa.DateTime()),
    )
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE conversas ADD COLUMN instancia_id INTEGER REFERENCES instancias_whatsapp(id)")
    else:
        op.add_column("conversas", sa.Column("instancia_id", sa.Integer(), sa.ForeignKey("instancias_whatsapp.id")))
    op.create_index("ix_conversas_instancia_id", "conversas", ["instancia_id"])
    op.drop_index("uq_conversa_aberta_numero", table_name="conversas")
    op.create_index(
        "uq_conversa_aberta_numero_legado", "conversas", ["numero"], unique=True,
        sqlite_where=sa.text("status = 'aberta' AND instancia_id IS NULL"),
        postgresql_where=sa.text("status = 'aberta' AND instancia_id IS NULL"),
    )
    op.create_index(
        "uq_conversa_aberta_numero_instancia", "conversas", ["numero", "instancia_id"], unique=True,
        sqlite_where=sa.text("status = 'aberta' AND instancia_id IS NOT NULL"),
        postgresql_where=sa.text("status = 'aberta' AND instancia_id IS NOT NULL"),
    )


def downgrade():
    op.drop_index("uq_conversa_aberta_numero_instancia", table_name="conversas")
    op.drop_index("uq_conversa_aberta_numero_legado", table_name="conversas")
    op.create_index(
        "uq_conversa_aberta_numero", "conversas", ["numero"], unique=True,
        sqlite_where=sa.text("status = 'aberta'"),
        postgresql_where=sa.text("status = 'aberta'"),
    )
    op.drop_index("ix_conversas_instancia_id", table_name="conversas")
    op.drop_column("conversas", "instancia_id")
    op.drop_table("instancias_whatsapp")
