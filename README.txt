Delta Batch 3 session-security patch

Files:
- core/memory/auth.py: hides the key behind a private attribute and introduces a
  session-bound AES-256-GCM sealer. Every seal/open checks expiry/revocation.
- core/runtime.py: authenticated runtime boundary that connects owner auth,
  encrypted persistent memory, identity context, and the existing ModelGateway.
- tests/test_memory_session_security.py: regression tests.

Install by extracting the ZIP at the project root, preserving directory paths.
No existing files other than core/memory/auth.py are overwritten.
Run:
  python -m unittest tests.test_memory_session_security -v
  python -m unittest discover -s tests -v

Note: Python private attributes are encapsulation, not a hard security boundary.
The trusted process must not expose session/runtime internals to untrusted code.
