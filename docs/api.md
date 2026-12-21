# REKHA API

All routes are under /api/v1. Create a demo session with POST /sessions and use Authorization: Bearer <token>. Session creation issues separate customer and analyst capabilities. POST /guardians/accept exchanges the single-use invitation for a Guardian capability. Keep these values private. Send an Idempotency-Key header with retriable mutations. Invite creation replaces prior invitations and acceptance consumes the token.

Errors include code, message, and request_id. Interactive schema and request models are available at /docs while the service is running.

| Access | Endpoints |
| --- | --- |
| Customer | POST /events, /profiles/import, /qr/analyse, /communications/analyse, /guardians/invite, /cases/{id}/cancel, /cases/{id}/confirm, /demo/reset |
| Staff | GET /profiles/me, /evaluation/results, POST /demo/scenarios/{id}/step |
| Analyst | POST /cases/{id}/counterfactual, /cases/{id}/decision, /demo/scenarios/{id}/advance-clock |
| Guardian | POST /cases/{id}/acknowledge, /cases/{id}/recommendations |
| Customer or Guardian | POST /guardians/revoke |
| All roles | GET /snapshot, /cases/{id}, WS /ws |

Use RFC 3339 timestamps with an explicit offset and positive integer paise for amounts. Use path IDs coercion, planned, and unplanned for jury scenarios. Direct manual bank events are synthetic. QR review stores a session-scoped token for the recipient and structured payment fields needed for scoring. The decoded URI fields are returned to the customer without storing the original URI. Sense stores indicator labels and offsets without storing raw text. CSV recipients are tokenised per session and imported histories are versioned so counterfactuals use the same history as the original score.

Clients connect to /api/v1/ws and send a JSON frame with token and sequence. The stream returns scoped envelopes with type, sequence, session_id, case_id, timestamp, and payload. Fetch /snapshot on reconnect, pass its sequence, and refetch after events. Gaps in sequence are expected because audience filters hide some events. Guardian clients explicitly acknowledge delivery, then acknowledge read when the Guardian chooses that action. Analyst decision rights are independent of recommendations.

Demo retention defaults to 24 hours. Reset operates on the active customer session and revokes the paired Guardian. Use one server worker with SQLite.

