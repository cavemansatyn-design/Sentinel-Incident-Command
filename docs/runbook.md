# Operator runbook

## Readiness

Check `/health` for API liveness and `/ready` for database and checkout readiness. In Compose, inspect `docker compose ps` and the two service logs. With the native launcher, both services use loopback and terminate together.

## Failed or cancelled investigation

Read the incident timeline. Configuration and provider errors appear as a sanitized class. Choose Resume from checkpoint to continue a failed attempt. Choose Start new attempt to collect fresh observations. If another scenario has replaced it, launch a new scenario and keep the earlier incident as history.

## Stale or uncertain execution

A stale result usually means the target advanced since the alert. An uncertain result indicates that the console cannot prove the external write outcome. Inspect the synthetic target and recent observations, then launch a fresh incident for the desired test state. Reusing the expired or uncertain approval is rejected.

## Backup and restore

Stop both processes first and confirm the SQLite file location from `SENTINEL_DB`. Preserve the DB, its .graph.sqlite3 checkpoint file, and any sibling SQLite WAL/SHM files together if present. Preserve the separate PostgreSQL checkpoint database when configured. Restore the backup to a separate path and start the console pointing to that file. Verify that historical records and exports read correctly. The synthetic controller always starts with a fresh configuration revision.

## Reset and retention

Launch Healthy to create a baseline incident and reset the single demo target. Use a new `SENTINEL_DB` path for an empty local history. Back up or delete the associated graph file separately when retiring an old database. With Compose, `docker compose down --volumes` permanently removes its local history. There is no automatic retention or per-incident deletion. Keep data synthetic and periodically archive or remove local history as appropriate.

## Model outage

Select Offline simulator before starting an investigation. Optional model requests may incur provider charges. Simulator requests require no model credentials.
