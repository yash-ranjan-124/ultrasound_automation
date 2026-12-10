# Phase 8 — PostgreSQL Tracking Persistence

## Goal

Make tracking sessions, runs, and frame observations durable across API restarts.

## Schema

- `medvision_tracking_sessions`
- `medvision_tracking_runs`
- `medvision_frame_observations`

Relationships:

```
medvision_studies
      |
      v
tracking_sessions
      |
      v
 tracking_runs
      |
      v
frame_observations
```

Foreign keys use cascade delete so tracking records do not outlive their parent study/session/run.

## Repository behavior

`SqlAlchemyTrackingSessionRepository` persists session aggregates.

`SqlAlchemyTrackingRunRepository.save()` persists a complete immutable run snapshot in one transaction:

1. upsert run metadata
2. delete the previous child observation rows for that run
3. insert the current observation snapshot
4. commit atomically

This supports lifecycle transitions such as `RUNNING -> COMPLETED` or `RUNNING -> FAILED` without stale child observations.

## Observation storage

Observations are relational rows rather than a JSON blob.

Primary key:

```
(run_id, frame_number)
```

This prevents duplicate observations for the same frame in one run and supports future frame-level queries/auditing.

## Migration

Apply:

```bash
cd backend
uv run --locked alembic upgrade head
```

Revision:

`20261028_02`

## Default wiring

When `create_app()` uses the configured PostgreSQL database, the application now wires:

- `SqlAlchemyStudyRepository`
- `SqlAlchemyTrackingSessionRepository`
- `SqlAlchemyTrackingRunRepository`

Tests may still inject in-memory repositories.

## Out of scope

- async/background jobs
- SSE progress
- cancellation
- browser viewer/ROI UI
- manual correction REST API
- AI inference/model registry
