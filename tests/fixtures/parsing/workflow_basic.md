# Workflow: Fetch user

The `GET /users/{user_id}` route reads from an in-memory `UserService`.

## Step 1: Route matches
FastAPI dispatches to `get_user`.
**Code:** `app/main.py:8`

## Step 2: Service lookup
`UserService.fetch` delegates to `_lookup`.
**Code:** `app/service.py:5-6`, `app/service.py:12 - 13`

## Step 3 – Response
Returns `{}` when missing; `__init__` sets up the dict.
**Code**: `app/service.py:2`
