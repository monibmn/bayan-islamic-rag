# Operations

## Start and stop

```bash
docker compose up -d --build
docker compose ps
docker compose stop -t 60
```

`stop` preserves containers and volumes. Do not use destructive volume commands on a database you need.

## Health

- Liveness: `/api/health/live`
- Readiness: `/api/health/ready`
- Frontend health: `/healthz`

## Backup

Create backups outside the container and record a checksum:

```bash
DB_CONTAINER=$(docker compose ps -q db)
docker exec "$DB_CONTAINER" pg_dump -U rag_user -d islamic_rag -Fc -f /tmp/bayan.backup
docker cp "$DB_CONTAINER:/tmp/bayan.backup" ./bayan.backup
sha256sum ./bayan.backup
docker exec "$DB_CONTAINER" rm -f /tmp/bayan.backup
```

Backups and checksums are operational artifacts and must not be committed.

## Migration

The backend entrypoint runs `alembic upgrade head` before Uvicorn. For multi-replica production deployments, run migrations as a one-off job and use an application entrypoint that starts only Uvicorn.

## Cache invalidation

Successful ingestion increments `knowledge_state.revision` and clears the answer-cache namespace. Manual database changes to source text or metadata should perform the same revision update.
