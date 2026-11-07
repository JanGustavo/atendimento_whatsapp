#!/usr/bin/env bash
set -euo pipefail

PROJETO=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
DESTINO=${BACKUP_DIR:-"$PROJETO/../atendimento_whatsapp-backups"}
DIAS=${BACKUP_KEEP_DAYS:-30}
RETENCAO=$(awk -F= '$1 == "RETENCAO_CONVERSAS_DIAS" {print $2}' "$PROJETO/.env")
RETENCAO=${RETENCAO:-180}
[[ $RETENCAO =~ ^[1-9][0-9]*$ ]] || { echo 'RETENCAO_CONVERSAS_DIAS inválido'; exit 1; }
mkdir -p "$DESTINO"

DB_URL=$(awk -F= '$1 == "DATABASE_URL" {print $2}' "$PROJETO/.env")

if [[ "$DB_URL" =~ ^postgresql ]]; then
  DATA_BACKUP=$(date -u +"%Y%m%dT%H%M%SZ")
  PASTA_BACKUP="$DESTINO/backup-$DATA_BACKUP"
  PASTA_TEMP="$DESTINO/.backup-temporario-$DATA_BACKUP"
  mkdir -p "$PASTA_TEMP/media"

  # Dump postgres
  docker exec atendimento_whatsapp-postgres-1 pg_dump -U atendimento -d atendimento --clean --if-exists > "$PASTA_TEMP/atendimento.sql"

  # Copiar midias do container app
  docker cp atendimento_whatsapp-app-1:/data/media/. "$PASTA_TEMP/media/" 2>/dev/null || true

  # Gerar manifesto e verificar
  docker run --rm --user 0 \
    --mount "type=bind,source=$PASTA_TEMP,target=/temp" \
    atendimento_whatsapp-app python -c "
import json, hashlib
from pathlib import Path
pasta = Path('/temp')
def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()
arquivos = {str(p.relative_to(pasta/'media')): digest(p) for p in sorted((pasta/'media').rglob('*')) if p.is_file()}
manifesto = {'criado_em_utc': '$DATA_BACKUP', 'banco_sha256': digest(pasta/'atendimento.sql'), 'arquivos': arquivos}
(pasta/'manifesto.json').write_text(json.dumps(manifesto, indent=2))
"
  mv "$PASTA_TEMP" "$PASTA_BACKUP"

  # Executar retencao de conversas contra PostgreSQL
  docker exec atendimento_whatsapp-app-1 python -m app.scripts.retencao_conversas --days "$RETENCAO"
else
  docker run --rm --user 0 \
    --mount type=volume,source=atendimento_whatsapp_atendimento_data,target=/data \
    --mount "type=bind,source=$DESTINO,target=/backups" \
    --mount "type=bind,source=$PROJETO/app/scripts/backup_dados.py,target=/backup_dados.py,readonly" \
    atendimento_whatsapp-app python /backup_dados.py \
    --source /data/atendimento.db --media /data/media --dest /backups --keep-days "$DIAS"

  docker run --rm --user 0 \
    --mount type=volume,source=atendimento_whatsapp_atendimento_data,target=/data \
    --mount "type=bind,source=$PROJETO/app/scripts/retencao_conversas.py,target=/retencao.py,readonly" \
    atendimento_whatsapp-app python /retencao.py \
    --database /data/atendimento.db --media /data/media --days "$RETENCAO"
fi

docker run --rm --user 0 \
  --mount "type=bind,source=$DESTINO,target=/backups" \
  atendimento_whatsapp-app chown -R "$(id -u):$(id -g)" /backups
