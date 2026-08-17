# Tether Backend (Django + Channels)

The real-time location sharing backend for the Tether mobile application.

---

## 🗄️ Database (PostgreSQL / SQLite)

* **Production (Railway / Render / Fly.io / AWS)**:
  Tether uses `dj-database-url` with `psycopg3` / `psycopg2`. Supply the database connection string via the standard environment variable:
  ```bash
  export DATABASE_URL="postgresql://user:password@host:5432/dbname"
  ```
  Connection pooling and health checks are configured automatically.
* **Local Development**:
  When `DATABASE_URL` is omitted, Tether automatically defaults to local `db.sqlite3` with zero setup needed.

---

## ⚡ Architecture & Channels Layer (Redis)

Tether uses **Django Channels** for WebSocket-based live location broadcasts (`ws/group/<group_id>/`).

### Channel Layer Configuration:
* **Local Development**: By default, if `REDIS_HOST` is not set, Tether falls back to `InMemoryChannelLayer` for zero-configuration single-process development.
* **Production / Multi-Worker Deployments**:
  > ⚠️ **IMPORTANT**: `InMemoryChannelLayer` only works within a single process. For multi-worker ASGI deployments (e.g. Daphne, Uvicorn, Gunicorn) or multi-container horizontal scaling, you **MUST** configure a Redis instance and supply environment variables:
  ```bash
  export REDIS_HOST="127.0.0.1" # or redis service host
  export REDIS_PORT="6379"
  ```
  When `REDIS_HOST` is present, Django automatically enables `channels_redis.core.RedisChannelLayer`.

---

## 🔒 Rate Limiting & Throttling
DRF Scoped Rate Limiting is active with device ID / IP fallback:
- **Group Creation** (`POST /api/group/create/`): `10/hour`
- **Group Joining** (`POST /api/group/join/`): `20/hour`
- Device-level tracking prevents shared WiFi / NAT IP collisions.

---

## 📡 REST Endpoints
* `POST /api/device/register/`: Register or update anonymous device nickname.
* `POST /api/group/create/`: Create group (with 6-character invite code and creator tracking).
* `POST /api/group/join/`: Join existing group via invite code.
* `PATCH /api/group/<id>/rename/`: Rename group (members only).
* `DELETE /api/group/<id>/delete/`: Delete group (creator only, broadcasts WebSocket termination).
* `POST /api/group/leave/`: Leave group.
* `GET /api/group/<id>/members/`: Fetch group members and latest coordinates.
* `PATCH /api/device/<device_id>/sharing/`: Toggle location sharing ON/OFF.
