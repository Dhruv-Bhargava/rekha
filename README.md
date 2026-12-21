# REKHA 2.0

REKHA is a financial coercion intelligence demo. A case combines payment intent, prior spending, message evidence, and recent simulated banking changes. Customer, Guardian, and analyst workspaces update over authenticated WebSockets. Every payment, bank event and hold in the jury scenario is simulated.

## Run locally

From the repository root with Python 3.11+ and Node 22+:

    python -m venv .venv

Activate the environment with .venv\Scripts\Activate.ps1 in PowerShell or source .venv/bin/activate in a Unix shell. Copy .env.example to .env if you want to override the defaults.

    python -m pip install -r backend/requirements.txt
    npm --prefix frontend ci
    npm --prefix frontend run build
    python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000

Open http://localhost:8000. The single-server setup serves both the UI and API. For frontend development, run npm --prefix frontend run dev alongside the API and open Vite on port 5173. Rebuild the UI before restarting the single-server setup.

## Reproduce and verify

    python -m pytest backend/tests -q
    python -m evaluation.evaluate --seed 42 --count 400
    npm --prefix frontend test
    npm --prefix frontend exec -- playwright install chromium
    npm --prefix frontend run test:e2e

Build the frontend before running Playwright. Its test server uses an isolated database and separate customer/analyst and mobile Guardian browser contexts. Set REKHA_BROWSER_CHANNEL=msedge to use installed Edge instead of bundled Chromium.

The evaluation runner writes evaluation/results/results.json. The artifact includes dataset counts, candidate thresholds, code digest, selected thresholds, held-out results, and limitations. Timings vary between runs.

## Implementation phases

1. Establish session isolation and event persistence. Verify that the timeline reaches 85 and reruns to 55 without the safety change.
2. Add local QR decoding, offline message rules, CSV preview/import, and behaviour scoring. Exchange scoped live updates, Guardian acknowledgements, and analyst decisions.
3. Connect the workspaces and backend charts. Run the scripted and unseen-input jury flows.
4. Generate a validation/test comparison from seeded scenarios. Verify the integrated workflow and document deployment boundaries.

See [PRD](PRD.md), [API](docs/api.md), [demo runbook](docs/demo-runbook.md), and [limitations](docs/limitations.md).

