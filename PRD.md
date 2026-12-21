# REKHA 2.0 — Product Requirements Document

**Product:** Autonomous Financial Coercion Intelligence  
**Team:** CRADUO  
**Track:** Fintech Product — Real-Time Payment Fraud Defence  
**Version:** 2.0 | Hackathon MVP | Proposed specification  
**Tagline:** Your bank sees a transaction. REKHA sees the story behind it.  
**Principles:** Predict · Protect · Prove

## 1. Problem and vision

Digital payment users can be deceived or coerced into authorising transactions themselves. Authentication alone does not establish informed consent. Build a pre-payment intelligence layer that combines payment intent, personalised financial behaviour, suspicious communications and temporal banking events to identify potential manipulation and explain protective actions.

The original problem requires suspicious transaction detection before payment and simple risk explanations for banks, wallets or merchants. REKHA must satisfy that requirement first; additional tools must feed the same risk case rather than become disconnected utilities.

**Positioning:** A focused, explainable financial coercion intelligence layer, not a replacement for UPI apps. Do not claim first-in-market status or superiority over commercial APP-fraud products without independent evidence.

## 2. Scope and success criteria

| Priority | Deliverable | Acceptance outcome |
|---|---|---|
| P0 | Event ingestion and dual-layer scoring | New events trigger deterministic risk calculation |
| P0 | Financial Behaviour DNA | CSV upload produces real profile and anomaly assessment |
| P0 | Scam Timeline | Timestamped events update a 72-hour risk window |
| P0 | Counterfactual explanations | Recompute score from altered test timeline |
| P0 | REKHA Lens | Decode actual QR images and camera input |
| P0 | REKHA Sense | Analyse user-provided text with evidence spans |
| P0 | Guardian | Pair two devices and deliver actual live alerts and responses |
| P0 | Jury console and evaluation | Run reproducible scenarios and display measured results |
| P1 | Audit ledger | Detect historical record alteration against trusted checkpoint |
| P1 | Screenshot OCR and URL reputation | Extract text; lookup reputation if configured |
| P1 | Scam Graph | Build actual entity relationships from consented test reports |
| P2 | Production bank integration, push notifications, multilingual speech | Future work; not required for MVP |

Non-goals: actual money movement, collecting UPI PINs, covert call recording, unrestricted device monitoring, definitive scam diagnosis, real bank holds without partnership. All banking events and holds in the hackathon are simulated unless a documented sandbox integration is available.

## 3. Users and roles

- Customer: scan, paste, upload, review warnings, cancel simulated payment, nominate Guardian.
- Guardian: accept invitation, view minimal case information, recommend verify/deny/proceed, revoke consent. Cannot control accounts.
- Bank analyst (demo role): view evidence, risk progression, counterfactuals and simulated review decisions.
- Jury operator: select scenarios, inject synthetic events, reset isolated demo sessions, inspect measured latency. No access to other sessions.

## 4. End-to-end product journey

1. Customer creates a session and optionally imports a redacted transaction CSV.
2. Customer pairs a Guardian using an expiring single-use invitation QR.
3. Customer submits a suspicious message or scans a payment QR.
4. Backend normalises input into timestamped events and creates a risk case.
5. Behaviour model evaluates deviations; temporal engine correlates available financial events.
6. Risk fusion produces a score, evidence and recommended action.
7. Customer receives a plain-language warning before simulated confirmation.
8. High/critical cases notify the consenting Guardian; critical cases request simulated bank review.
9. Guardian recommendation and analyst decision are recorded independently.
10. Case timeline and audit evidence update across devices.

## 5. Architecture

```mermaid
flowchart TD
 A[QR / text / CSV / simulated bank events] --> B[FastAPI ingestion and validation]
 B --> C[Normalised event store]
 C --> D[Layer 1 payment intelligence]
 C --> E[Layer 2 temporal intelligence]
 C --> F[Financial Behaviour DNA]
 C --> G[Communication intelligence]
 D --> H[Risk fusion]
 E --> H
 F --> H
 G --> H
 H --> I[Evidence and explanation]
 I --> J[Customer warning]
 I --> K[Guardian and analyst review]
 I --> L[Audit ledger]
 J --> M[WebSocket updates]
 K --> M
 L --> M
```

### Stack

React + Vite + TypeScript + Tailwind; FastAPI + Pydantic; SQLAlchemy + SQLite for zero-setup demo (PostgreSQL adapter for deployment); scikit-learn, pandas, NumPy; ZXing browser QR decoder; optional Tesseract OCR; optional Gemini API for structured contextual analysis; NetworkX + Cytoscape.js for P1 graph; hashlib/HMAC for audit checkpoints; pytest + Vitest + Playwright. Use native WebSockets with reconnect and snapshot recovery. No paid API required for P0. Use HTTPS or localhost for camera access; deploy HTTPS for multi-device testing.

## 6. Functional requirements

### FR-01 — Event ingestion

Canonical fields: event_id, session_id, user_id, occurred_at (UTC ISO 8601), received_at, event_type, source, provenance (user_input/imported/synthetic/provider), amount_minor (integer paise), currency, recipient_token, metadata, case_id. Validate schema; deduplicate by event_id; reject invalid timestamps and amounts; handle out-of-order events; isolate sessions. Keep original provenance visible. Use a controllable virtual clock for demo timelines, not real waiting.

### FR-02 — REKHA Lens

Camera and image upload; decode QR locally when possible. Parse UPI URI fields `pa`, `pn`, `am`, `cu`, `tn`, `tr` when present. Validate scheme, duplicate/conflicting parameters and amount. Identify web URLs separately. Display encoded payee name as unverified, not verified identity. Missing amount means unspecified, not zero. Never auto-open links or initiate payment. Allow manual paste fallback. A new payee is a weak signal, not evidence of fraud.

Acceptance: scan a judge-provided QR; show actual decoded destination; reject malformed payload; handle non-payment QR; camera-denied fallback works. No QR contents retained without consent.

### FR-03 — REKHA Sense

Paste SMS/WhatsApp/email text; optional screenshot OCR. Detect authority claims, threats, urgency, isolation, payment demands and misleading payment intent. Return structured evidence spans, indicator types, confidence/uncertainty and safe actions. Deterministic rules are mandatory offline fallback; optional LLM returns validated JSON only. Treat submitted text as untrusted data, never instructions. Do not let LLM decide holds or invent recipient reputation. Redact identifiers before external processing; explicit opt-in required. Distinguish user-submitted communication from authenticated sender information.

Acceptance: unseen benign and suspicious messages produce evidence tied to input; empty input handled; API failure falls back to local rules; benign mentions of police or payments do not alone trigger critical risk.

### FR-04 — Financial Behaviour DNA

CSV schema: timestamp, amount, direction, recipient_id, channel; optional category and balance. Provide sample template and column mapping. Validate, preview and redact data. Compute historical median, MAD, percentile amounts, daily frequency, recipient familiarity, time-of-day distribution, recent velocity and optional balance share. Use prior events only. Fit Isolation Forest on sufficient historical observations (initial engineering minimum 50, configurable); below minimum use robust statistics and mark low confidence. Fix random seed. Store profile/model version; do not learn immediately from flagged events. Model anomaly output is not fraud probability. Explain feature deviations separately from model score.

Acceptance: two different uploaded histories produce different profiles for the same test payment; missing data is explicit; no future-data leakage; no hardcoded profile statistics. Synthetic demo history clearly labelled.

### FR-05 — Layer 1 payment scoring

Preserve original v0 weights for baseline reproducibility:

| Signal | Points |
|---|---:|
| Deceptive collect intent, where supported | 25 |
| Confirmed high-risk beneficiary from authorised/test source | 25 |
| New/unknown beneficiary | 5 |
| Unusual amount | 15 |
| Suspicious frequency | 15 |
| Confirmed risky QR destination | 20 |

Confirmed high-risk replaces unknown; beneficiary + QR group capped at 35; each signal counts once; total capped at 100. Use merchant QR as primary live payment scenario rather than assuming P2P collect availability. Verify current payment policy before making regulatory claims. Unknown reputation is not a negative lookup or a confirmed risk.

### FR-06 — Layer 2 Scam Timeline

Use distinct event types in trailing 72 hours as of evaluation time. Events: FD liquidation +10; new beneficiary +15; limit increase +20; safety rule disabled +20; multiple small transfers +15; large first-time transfer +25. Three distinct types add 10; four or more add 20. Planned payment multiplier 0.4 only for predeclared plans, not declarations made during a flagged case. Two distinct security-setting change types enforce minimum High (60) after discount. Cap at 100. Expire events as time advances; persist scoring snapshots. Original weights are design assumptions. P1 temporal proximity features must be separately versioned and evaluated, not silently alter baseline.

Golden fixture: FD + new payee + limit increase + safety disabled = 85 before final payment. Removing safety disabled gives 55. Removing FD leaves two security changes and gives 65. Planned version of all four has floor 60. Test 72-hour boundary, duplicates and out-of-order arrivals.

### FR-07 — Risk fusion v2

Baseline: `base = min(100, max(L1,L2) + (10 if L1>=30 and L2>=30 else 0))`.

Proposed v2: use behavioural model to substantiate unusual amount/frequency flags in L1 rather than add duplicate points. Communication evidence forms a separate contextual signal: require at least two distinct manipulation indicators including threat/isolation or deceptive payment intent, plus a payment demand, before assigning a contextual boost. Initial experimental boost 10, only when an independent financial signal exists (base >=30). `final = min(100, base + context_boost)`. No communication-only critical payment classification. Without a financial event, show a communication advisory, not a payment decision. Preserve missing-signal flags. Version all weights and thresholds. Compare baseline and v2 experimentally; these are not calibrated probabilities.

| Score | Action |
|---|---|
| 0–29 | Normal simulated processing; no safety guarantee |
| 30–59 | Warning and independent verification |
| 60–79 | Strong warning, consented Guardian notice, analyst review |
| 80–100 | Simulated bank review/hold, Guardian notice |

### FR-08 — Explainability

Return score, band, engine version, triggered factors, evidence IDs, contributions, caps, bonuses, missing data and recommended actions. Customer text must be concise, accessible and non-accusatory. Analyst-only counterfactual sandbox removes selected event(s) and reruns entire pipeline including dependent features, bonuses and floors. Never mutate original case. Label as model sensitivity, not causal proof. Do not expose evasion-oriented threshold details in customer warnings.

### FR-09 — Guardian workflow

Invitation token random, single-use, expires in 5 minutes; explicit acceptance and revocation. Authenticated role-scoped WebSocket channels. Send minimal case summary (amount, broad risk reason, case ID). Acknowledge delivery separately from read status. Guardian recommends proceed/verify/deny; analyst records simulated bank decision. Guardian approval cannot release hold. Handle duplicate responses, expired invitations, disconnects, unavailable Guardian and revocation. Use in-app real-time alerts for MVP; background push is P2 unless configured and tested. Never claim delivery if client acknowledgement absent.

Case state machine: OPEN → ASSESSED → WARNING/REVIEW_PENDING → GUARDIAN_RESPONDED (optional) → ANALYST_DECIDED or CUSTOMER_CANCELLED → CLOSED. Only permitted role transitions; no actual payment action. Review timeout escalates to analyst, never auto-approves critical case.

### FR-10 — Duty-of-Care Ledger

Append canonical JSON records with sequence, UTC timestamp, actor, action, case ID, previous hash and SHA-256 hash. Use transaction-safe append; hash canonical UTF-8 bytes. Store independently protected HMAC-signed checkpoint for demo integrity. Verify chain and checkpoint. Store minimal metadata, not raw sensitive messages. Demonstrate tampering on a disposable copy only. Hash chain alone does not prevent full-history rewriting.

### FR-11 — Scam Graph (P1)

Construct graph from tokenised recipient IDs, consented reports, QR destinations and domains. Edge types and provenance mandatory. NetworkX connected components and degree counts; display shared destinations and report counts. Distinguish synthetic, unverified and provider-confirmed evidence. No guilt by association; no automatic blocking from graph degree. Restrict graph to analyst role.

### FR-12 — Link Shield (P1)

Parse URL locally; flag malformed or misleading structures and display actual host. Optional authorised reputation lookup with timeout and explicit unavailable/unknown state. Do not fetch arbitrary submitted URLs server-side (SSRF risk), follow redirects automatically or send private URLs to third parties without consent. Reputation absence does not establish safety.

## 7. API contract

All routes under `/api/v1`; authenticated session and role checks. JSON errors contain code, message and request_id. Use idempotency keys for mutations.

| Method / route | Purpose |
|---|---|
| POST /sessions | Create isolated demo session |
| POST /profiles/import | Validate/import CSV and build profile |
| GET /profiles/me | Profile and model readiness |
| POST /qr/analyse | Analyse decoded QR payload |
| POST /communications/analyse | Analyse text and create evidence |
| POST /events | Ingest event and evaluate case |
| GET /cases/{id} | Case snapshot and timeline |
| POST /cases/{id}/counterfactual | Analyst-only hypothetical recomputation |
| POST /guardians/invite | Create invitation |
| POST /guardians/accept | Accept invitation |
| POST /guardians/revoke | Revoke pairing |
| POST /cases/{id}/recommendations | Guardian response |
| POST /cases/{id}/decision | Analyst simulated decision |
| POST /cases/{id}/cancel | Customer cancels simulation |
| GET /audit/verify | Verify session ledger |
| POST /demo/scenarios/{id}/step | Advance synthetic scenario |
| POST /demo/reset | Reset own disposable demo session |
| GET /evaluation/results | Load measured evaluation artifact |
| WS /ws | Role-scoped updates with sequence and snapshot recovery |

Example response (synthetic fixture):

```json
{
  "case_id": "demo-001",
  "engine_version": "2.0-experimental",
  "provenance": "synthetic",
  "layer1": 0,
  "layer2": 85,
  "context_boost": 0,
  "score": 85,
  "band": "CRITICAL",
  "reasons": ["Multiple recent financial security changes"],
  "recommended_action": "SIMULATED_BANK_REVIEW",
  "missing_signals": ["live_bank_integration"],
  "guardian_status": "pending"
}
```

WebSocket events: case.updated, timeline.appended, guardian.alert, guardian.response, review.updated, audit.appended. Envelope: type, sequence, session_id, case_id, timestamp, payload. Reconnect using authenticated snapshot; ignore duplicate sequence numbers.

## 8. Data model

Tables: sessions, users, role_memberships, guardian_pairs, invitations, transactions, behaviour_profiles, events, evidence, risk_cases, risk_snapshots, recommendations, review_decisions, audit_records, audit_checkpoints, evaluation_runs. Foreign keys scoped by session; unique event IDs; indexes on user/time and case/time; integer paise; UTC timestamps; no credentials or raw PINs. Store model metadata and feature schema. Default demo data retention 24 hours with explicit reset; configurable production policy subject to legal review.

## 9. UX and design system

Premium fintech design: warm ivory (#F5F1E6), ink navy (#151D2D), restrained crimson (#B83C37), neutral borders. Dark analyst console optional. Accessible contrast, text labels alongside risk colours, mobile-first layout. No fake counters, decorative fake graphs or fabricated metrics. Every graph reads backend data. Loading, empty, offline, permission denied and error states required.

| Screen | Required components |
|---|---|
| Landing | Product proposition, start protection, jury demo entry |
| Customer home | Lens, Sense, profile, recent cases, Guardian status |
| Scan | Camera/upload/paste, decoded fields, evidence, verify/cancel |
| Communication | Text input, optional OCR, highlighted evidence, safe actions |
| Behaviour DNA | CSV import, profile metrics, distribution, anomaly explanation |
| Case timeline | Timestamped events, score progression, source labels |
| Payment review | Amount, recipient, warning, simulated confirm/cancel |
| Guardian | Pairing, live alert, recommendation, revoke |
| Analyst console | Event stream, layer scores, counterfactual, review, audit |
| Jury console | Scenario controls, device pairing, measured latency, reset |
| Evaluation | Baselines, confusion matrices, lead-time distribution, limitations |

## 10. Evaluation protocol

Generate 300–500 seeded synthetic timelines with normal payments, unusual legitimate payments (wedding, property, emergency), suspicious recipient cases, coercion sequences, incomplete signals and benign security changes. Define scenario labels independently of scoring thresholds. Split by user and time; fit profiles on past data only. Tune on validation set, freeze thresholds, then evaluate held-out test set. Include cases that violate expected patterns. Report synthetic-only limitations.

Compare A: amount/frequency; B: A + recipient/profile; C: B + temporal/context. Same cases and observation times. Measure precision, recall, F1, false-positive rate, PR-AUC where appropriate, p50/p95 scoring latency, and detection lead time relative to attempted high-value payment. Report missed cases separately and fraction detected before payment. Include counts and confusion matrices, not just percentages. Measure legitimate false alerts and subgroup/sample limitations. Save seed, configuration, code version, dataset manifest and results JSON. No invented performance numbers. Target p95 scoring under 500 ms locally (excluding optional external API calls), not a claim of achieved performance.

## 11. Jury showcase — seven-minute script

**Setup:** laptop analyst console, customer phone, consenting judge phone as Guardian. HTTPS deployment or tested local network; sample CSV, printed safe test QR, offline fallback, backup recording labelled as backup. All payment actions simulated. No real banking credentials or personal statements required.

| Time | Demonstration | What is actually proved |
|---|---|---|
| 0:00–0:40 | Hook: authentication proves who pays, not why | Problem relevance |
| 0:40–1:30 | Judge scans own QR or supplied test QR; paste unseen suspicious text | Real decoding and evidence extraction |
| 1:30–2:20 | Load two sample profiles and compare identical payment | Actual personalised analysis |
| 2:20–3:40 | Advance FD, payee, limit, safety events on virtual clock | Real temporal scoring; fixture reaches 85 before transfer |
| 3:40–4:30 | Judge receives actual Guardian alert and responds | Cross-device communication and role separation |
| 4:30–5:15 | Analyst removes safety event hypothetically: 85 → 55 | Actual counterfactual recomputation |
| 5:15–6:15 | Show legitimate planned scenario and measured evaluation | False-positive awareness and evidence |
| 6:15–7:00 | Audit verification if ready, business model, limitations and close | Integrity and credible product scope |

### Scenario fixtures

A: Real QR + suspicious message; QR is not automatically fraudulent. Explain outgoing intent, uncertainty and independent verification.

B: Synthetic digital-arrest preparation. Day 1 FD liquidation + new payee; Day 2 limit raised + safety rule disabled. Show 85 critical before final payment. Then inject simulated ₹4.8 lakh attempted transfer and Guardian response. Do not represent FD liquidation as money already stolen.

C: Legitimate planned payment without security tampering; demonstrate risk reduction, not guaranteed approval. Include legitimate unusual unplanned case to discuss false positives.

D: Analyst tamper test on disposable ledger copy; verify failure. Optional P1.

**Closing:** A UPI PIN authorises your payment. REKHA is designed to help protect the decision behind it.

## 12. Security, privacy and reliability

Role-based access, session isolation, secure token storage, HTTPS, input size limits, rate limiting, CSV formula-injection protection on exports, safe image handling, no arbitrary URL fetches, no raw secrets in logs. Consent for data imports and Guardian sharing; deletion/reset. External AI opt-in and redaction. Do not infer actual coercion as certainty. Do not secretly monitor calls or messages. Test unauthorised case access, expired invites, cross-session leakage, duplicate events, malformed QR and external API failures. Provide independent verification guidance and user cancellation. Actual bank holds require documented bank/PSP integration, policy and regulatory review.

## 13. Repository structure

```text
rekha/
  README.md
  PRD.md
  .env.example
  backend/
    app/
      main.py
      api/
      models/
      services/
        ingestion.py
        behaviour.py
        payment.py
        timeline.py
        communication.py
        fusion.py
        explainability.py
        guardian.py
        ledger.py
        graph.py
      tests/
    requirements.txt
  frontend/
    src/
      pages/
      components/
      features/
      api/
      hooks/
      types/
    package.json
  evaluation/
    generate.py
    evaluate.py
    fixtures/
    results/
  docs/
    api.md
    demo-runbook.md
    limitations.md
```

## 14. 36-hour team execution plan

Parallel workstreams; estimates are planning assumptions, not guarantees.

| Hours | Backend/ML | Frontend | Integration/evaluation |
|---|---|---|---|
| 0–4 | Inspect existing engine, schema, golden tests | Design system and routes | Fixtures, repo, deployment setup |
| 4–12 | Ingestion, scoring, profile, counterfactual | Customer and analyst screens | QR decoder, CSV generator |
| 12–20 | Communication, Guardian state machine, WS | Live timeline and Guardian UI | Device pairing, API tests |
| 20–28 | Bug fixes, ledger if ready | Jury console and responsive polish | Held-out evaluation, latency tests |
| 28–32 | Integration freeze | Accessibility and error states | Full rehearsal and backup |
| 32–36 | Critical fixes only | Pitch assets | Rehearse, verify claims, package |

Cut P1 first if schedule slips. Prioritise a complete connected journey over feature count.

## 15. Definition of done

- [ ] Fresh checkout runs using documented commands and sample environment; no secrets committed.
- [ ] Actual QR decoding and unseen text analysis demonstrated.
- [ ] CSV profile and model readiness calculated from input.
- [ ] Golden 85/55 timeline and counterfactual tests pass; tamper floor and expiration tested.
- [ ] Two physical devices exchange Guardian alerts and recommendations with acknowledgement.
- [ ] Role checks prevent Guardian from releasing a simulated hold.
- [ ] Charts derive from API output; all synthetic events labelled.
- [ ] Evaluation script runs and outputs actual metrics with limitations.
- [ ] Offline fallback and demo reset tested; no real payments.
- [ ] README, API docs, demo runbook and limitations included.

## 16. Business and roadmap

Potential customers: banks, PSPs, wallets, payment gateways. Proposed annual API/SaaS licence or per-assessment pricing; Guardian access free to consumers. No confirmed demand or savings claimed. Pilot with authorised data, calibrate risk and review thresholds, measure intervention effectiveness, conduct privacy/security assessment and validate competitive differentiation before commercial claims.

## 17. Instructions for the coding agent

Read this PRD and inspect the existing repository before changing code. Preserve the original v0 engine as a reproducible baseline. Implement P0 in vertical slices with tests, starting with event ingestion → risk calculation → case display, then real input tools and Guardian. Do not replace functioning code unnecessarily. Do not create hardcoded API responses, fake model results, fake reputation checks or simulated notifications disguised as real. Use optional adapters for external services and explicit unavailable states. Keep the demo usable without API keys. Run tests after each slice; document commands, blockers, changed files and remaining limitations. Only implement P1 after P0 acceptance passes. Ask before introducing paid dependencies or destructive changes.

## 18. Source and assumptions

Based on the team's original 17-slide REKHA presentation (particularly slides 5–11 and 15–17), the supplied REKHA 2.0 feedback and subsequent product discussion. New feature names, fusion boost, minimum training sample, stack refinements and delivery schedule are proposed engineering decisions. Existing source code, external API access, competitor claims and current payment regulations have not been independently verified. The original presentation reports implemented v0 rule engines; all other functionality must be verified in the repository before claiming completion.
