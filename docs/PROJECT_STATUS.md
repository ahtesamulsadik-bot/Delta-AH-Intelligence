# Delta Project Status

- Current batch: 5 of 10
- Current phase: Application Integration System (AIS)
- Batch 4: Closed by owner direction; verification limitations carried forward.
- Primary model candidate: Qwen3-30B-A3B
- Compute: Kaggle free GPU

## Batch 4 delivered
- Android login/chat shell
- Responsive PC/Web interface
- Shared runtime sessions and conversation retrieval
- Encrypted Android chat journal
- USB SAF handling
- Portable backup/restore workflow
- Python tests: 81 passed
- Python compileall and diff checks passed
- Gradle configuration check passed

## Batch 4 deferred limitations
- Android APK compilation and device runtime not verified.
- PC browser and physical USB workflows not verified.
- API currently uses loopback; true cross-device connectivity is incomplete.
- Conversation history is in-memory and lost after server restart.
- Complete shared conversation identity and conflict-safe sync remain incomplete.

## Batch 5 — AIS
Status: Started; scope locked.

- Platforms: All
- App access: Multi-user
- Integration: REST API primary

Required:
1. Application registration API
2. Secure application authentication
3. Isolated app storage namespaces
4. Scoped permissions
5. App management
6. Identity and workspaces
7. Quotas
8. REST file operations
9. Monitoring and administration
10. Developer Center and integration guide

## Rules
- No merge to main without owner approval.
- No deployment or release without owner approval.
- No Android build without explicit owner permission.
- Do not claim unverified features are production-ready.
