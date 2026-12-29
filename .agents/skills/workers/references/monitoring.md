# Monitoring and verification

For long local tests start once with `python scripts/test-background.py start` (focused argument vector after --). Capture run ID and use the persisted metadata under .test-local-logs/background/<RUN-ID>/. A zero final exit status is success; missing/invalid final metadata is unknown or interrupted, not success. The Linux runner tracks PID start identity; do not assume survival across container restart.

For CI, batch the PR/head, workflow, job and review-state reads. Check exact revision and report only material changes, failed checks or approval needs. A status read needs no worker or repetitive loop. Follow an authorized monitoring cadence and diagnose using relevant logs before retrying. Follow the agreed stop conditions. Distinguish the full check, the subset, and a pre-existing environmental failure.
