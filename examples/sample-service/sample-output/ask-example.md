# Ask Example

```bash
$ serviceatlas ask "What happens if Redis goes down?"
```

<!-- illustrative of real-model output -->

## Answer

If Redis becomes unavailable, `GET /notes/{id}` will fail with a 5xx. The handler
calls the cache **before** the database, and `Cache.get` does not catch
connection errors, so the exception propagates out of the request `[S1]` `[S2]`.

## Evidence

- `GET /notes/{id}` calls `cache.get(note_id)` first, falling back to the database
  only on a cache *miss* (not a cache *error*) `[S2]`.
- `Cache.get` performs `self.client.get(key)` with no try/except `[S1]`.

## Uncertainty / Missing Info

- No client timeout is configured, so the failure could also manifest as a hang
  depending on the Redis client defaults. (Not evident in the sources.)

## Suggested Files To Inspect Next

- `app/cache.py` — add error handling / fallback.
- `app/main.py` — guard or reorder the cache lookup.

## Source References
- `[S1] app/cache.py:L13-L20`
- `[S2] app/main.py:L24-L40`
