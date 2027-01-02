# Local Supabase Storage (Docker)

This folder runs Supabase Storage locally in Docker for testing `remote_store.py`.

> **Limit:** this container listens on `127.0.0.1` only. The live Render site
> (`https://deckforge-tabletop.onrender.com`) cannot connect to it. For Render,
> use a public Supabase project URL and set `SUPABASE_URL`,
> `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_BUCKET` on Render.

## What runs

- `db` — `supabase/postgres:17.6.1.136` (stores bucket and object metadata)
- `rest` — `postgrest/postgrest:v14.18` (REST layer used by Storage API)
- `storage` — `supabase/storage-api:v1.112.8` (local file backend in a Docker volume)
- `bucket-init` — one-shot container that creates and verifies the private `deckforge-history` bucket
- `gateway` — `nginx:alpine` exposing `/storage/v1/` on `http://127.0.0.1:54321`

## Start the local stack

1. Start **Docker Desktop** and wait until it is running.
2. From the repo root (`Project Doc Builder/.freebuff/`), generate local secrets:

   ```powershell
   python docker/supabase/setup_env.py
   ```

   This writes `docker/supabase/.env.supabase` (ignored by git and `sync.py`).
   Do not commit or share that file.

   **If the PostgreSQL data volume already exists, you cannot change secrets later
   by regenerating `.env.supabase` and restarting.**

   - `init-db.sh` only runs during the first container start, when the database
     volume is empty.
   - On a later start, Postgres reuses the existing volume and skips
     `init-db.sh`. Regenerating the file does not change the passwords already
     stored in Postgres.
   - If you change `POSTGRES_PASSWORD` or `JWT_SECRET` in the env file after
     the first boot, the stack will start, but the old credentials stay active
     in the database.

   To pick fresh secrets after the first boot, recreate the database volume:

   ```powershell
   docker compose -f docker/supabase/docker-compose.yml --env-file docker/supabase/.env.supabase down -v
   python docker/supabase/setup_env.py
   docker compose -f docker/supabase/docker-compose.yml --env-file docker/supabase/.env.supabase up -d
   ```

   This deletes the local data volume. Any objects or history you stored in the
   local stack are gone; only the bucket structure is recreated from scratch.
3. Start the containers:

   ```powershell
   docker compose -f docker/supabase/docker-compose.yml --env-file docker/supabase/.env.supabase up -d
   ```

4. Check that `bucket-init` finished with `Verified private bucket 'deckforge-history'`:

   ```powershell
   docker compose -f docker/supabase/docker-compose.yml --env-file docker/supabase/.env.supabase logs bucket-init
   ```

## Run DeckForge against local Docker Storage

Load the three `SUPABASE_*` values from `docker/supabase/.env.supabase` into
your PowerShell session, then start `server.py`:

```powershell
Get-Content docker/supabase/.env.supabase | ForEach-Object {
  if ($_ -match '^(SUPABASE_URL|SUPABASE_SERVICE_ROLE_KEY|SUPABASE_BUCKET)=(.*)$') {
    Set-Item -Path "Env:$($matches[1])" -Value $matches[2]
  }
}
python server.py
```

Check `http://127.0.0.1:8420/healthz` — it should report `"history_storage": "supabase"`.

## Stop

```powershell
docker compose -f docker/supabase/docker-compose.yml --env-file docker/supabase/.env.supabase down
```

Add `-v` only if you want to delete the local database and bucket volumes.
