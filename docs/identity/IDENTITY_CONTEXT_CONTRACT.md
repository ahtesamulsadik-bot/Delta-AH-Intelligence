# Delta Identity Context

- Source: `config/delta.identity.json` (read-only, stable fields only).
- `owner_id` is supplied by the caller; the config does not define one.
- Identity is separate from memory; memory operations cannot change it.
- Readable by the owner, or an agent granted `can_read_identity`.
- `owner_id` is not sent to the model.
