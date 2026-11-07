# Migração do atendimento para PostgreSQL e envio de documentos

A migração do banco de dados operacional de SQLite para PostgreSQL 17 foi finalizada com sucesso. O PostgreSQL é o banco ativo oficial da aplicação.

## Resumo da migração realizada

1. **Esquema e modelos unificados**:
   - Modelos migrados para PostgreSQL com suporte nativo e tipos de data normalizados (`DateTime(timezone=False)`).
   - Suporte a `INSERT ... ON CONFLICT` parametrizado para PostgreSQL e SQLite através de `app/core/upsert.py`.
   - Revisão Alembic `0024_documentos_atendimento` e `0025_documentos_chat_interno` aplicadas. O banco foi inicializado com `Base.metadata.create_all` e carimbado no `head` do Alembic.

2. **Transferência de dados e integridade**:
   - Backup de segurança pré-migração extraído de `/data/atendimento.db` e `/data/media`.
   - Script `app.scripts.copiar_sqlite_postgres` executado para copiar todas as 16 tabelas preservando chaves primárias, relacionamentos e contagens:
     - `usuarios`: 8 registros
     - `conversas`: 4 registros
     - `mensagens`: 135 registros
     - `mensagens_internas`: 21 registros
     - `mensagens_grupo`: 36 registros
     - `atribuicoes`: 39 registros
     - `leituras_conversas`: 5 registros
     - `leituras_internas`: 10 registros
     - `chamados`: 6 registros
     - `computadores`: 4 registros
     - `acessos_remotos`: 8 registros
     - `setores`: 4 registros
     - `setores_internos`: 4 registros
     - `simulador_estado`: 1 registro
   - Todas as sequências seriais (`pg_get_serial_sequence`) no PostgreSQL foram ajustadas para o maior `id` existente de cada tabela, prevenindo colisões futuras.

3. **Corte e configuração do Docker Compose**:
   - O serviço `postgres` no `compose.yaml` não utiliza mais o perfil `migracao`; ele agora sobe automaticamente junto com o aplicativo.
   - O serviço `app` agora possui dependência declarada `depends_on: postgres: condition: service_healthy`.
   - `.env` e `.env.example` foram atualizados para `DATABASE_URL=postgresql+psycopg://...`.

4. **Rotinas operacionais de backup e retenção**:
   - O script `app/scripts/retencao_conversas.py` foi refatorado para utilizar SQLAlchemy com queries parametrizadas (`:limite`, `:id`, `:chave`), funcionando perfeitamente em PostgreSQL e SQLite.
   - O script `app/scripts/backup_dados.sh` detecta a URL de PostgreSQL e realiza o dump consistente via `pg_dump`, sincroniza as mídias do volume `/data/media`, gera o manifesto com checksums SHA-256 e executa a política de retenção.

## Envio de documentos no atendimento e no chat interno

Tanto as conversas do WhatsApp quanto a comunicação interna (direta e em grupo) suportam o envio e download seguro de documentos:

1. **Formatos aceitos**: PDF, TXT, DOC/DOCX, XLS/XLSX e PPT/PPTX até 16 MB.
2. **Armazenamento e segurança**:
   - Arquivos reais residem no volume privado de mídias (`/data/media`).
   - O banco armazena exclusivamente chave UUID (`documento_chave`), nome original (`documento_nome`) e MIME type (`documento_mime`).
   - Validação rigorosa no servidor do nome, tamanho, MIME type e assinatura de bytes (magic bytes para PDF, OLE para DOC/XLS/PPT, ZIP e schemas XML para DOCX/XLSX/PPTX).
   - Isolamento de acesso:
     - No WhatsApp: restrito a usuários com permissão de acesso à respectiva conversa.
     - No chat direto: restrito ao remetente e destinatário da mensagem.
     - No chat em grupo: restrito aos membros ativos do setor e gestores.
3. **Ciclo de vida**:
   - Mensagens com documentos não permitem edição de texto (mantendo integridade de auditoria).
   - A exclusão lógica da mensagem apaga o arquivo físico correspondente do volume de mídias e limpa as colunas no banco.
   - A rotina de retenção de mídias preserva documentos referenciados em qualquer conversa aberta ou mensagem interna ativa.
