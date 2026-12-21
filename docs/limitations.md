# MVP boundaries

- The repository originally contained only Git metadata. The baseline is reconstructed from the PRD weights and versioned alongside experimental fusion. No original v0 source was available.
- SQLite uses scoped identifiers and compact JSON records. Separate normalised user, pair, evidence and audit tables, a migration system, and a tested PostgreSQL deployment remain future tasks. Use a single worker for mutation ordering and run behind HTTPS outside loopback development.
- Test capabilities provide demo authentication. A production deployment requires identity-provider integration, centrally enforced quotas, provider event authentication, key and session management, and privacy review.
- No external AI or reputation provider is configured. Sense applies local deterministic patterns. Lens cannot verify encoded names or payment destinations. No external reputation lookup is implied.
- CSV statistics and Isolation Forest output describe historical deviation. There are no fraud probabilities. The evaluation uses synthetic cases and cannot establish real-world performance. Timing excludes transport and persistence.
- Guardian delivery requires an active client and its explicit acknowledgement. A pending review is already in the analyst queue and never auto-approves. Separate review timeout scheduling and background push are absent.
- The audit ledger, OCR, external reputation, and Scam Graph are deferred P1 scope. There is no production bank integration, actual transaction or hold, or regulatory claim.
- Physical-device camera and pairing rehearsal requires a trusted HTTPS origin and devices. The automated browser scenario verifies independent contexts, real QR image decoding and actual WebSocket-backed state changes.

