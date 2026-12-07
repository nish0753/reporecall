# Interview Q&A: sample-app

## Architecture

### Q: Why FastAPI?
Async-first and typed. See `app/main.py:4`.

---

### Q. How is state stored?
An in-memory dict (`app/service.py:3`).

## Scaling

### Q: What breaks at 10x?
The dict: it isn't shared across workers.

**Follow-up:** use Postgres.
