# REKHA 2.0

**Spot signs of payment pressure before money moves.**

A scammer can impersonate an official, demand secrecy, and pressure someone into sending money. REKHA is a demo that brings those clues together with payment details and recent account activity so a customer can pause, verify the request, and involve someone they trust.

All banking activity, payments, and holds in this demo are simulated. Use the included samples instead of real financial records or personal messages.

## What you can try

| View | What it does |
| --- | --- |
| **REKHA Lens** | Scan a QR code or upload its image to see the destination and requested amount. |
| **REKHA Sense** | Paste a suspicious message to see phrases flagged by rules for urgency, threats, secrecy, and payment demands. |
| **Behaviour DNA** | Import a sample transaction CSV and see spending patterns calculated from the data. |
| **Guardian** | Pair a second device to receive a live alert, acknowledge it, and send a recommendation. |
| **Analyst** | Review the risk timeline and see how removing an event would change the score. |

## Run it on your computer

You`ll need **Git**, **Python 3.11 or newer**, and **Node.js 22 or newer**. The local demo uses SQLite and requires no API keys.

~~~sh
git clone https://github.com/Dhruv-Bhargava/rekha.git
cd rekha
python -m venv .venv
~~~

Activate the Python environment using the command for your shell.

~~~powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
~~~

~~~sh
# macOS or Linux
source .venv/bin/activate
~~~

If your system calls the Python command `python3`, use it to create the environment. Then install, build, and run from the repository root.

~~~sh
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
~~~

Open [http://localhost:8000](http://localhost:8000). If port 8000 is busy, choose another port and update the URL. For the two-phone demo, follow the [HTTPS setup in the demo runbook](docs/demo-runbook.md#temporary-https-rehearsal).

## Try the jury walkthrough

1. Open **Start protection → REKHA Lens**. Upload the [sample QR image](rekha-camera-test.png) and select **Analyse destination**. The destination should be `jury.merchant@test` and the amount should be ₹431.25.
2. Open **Guardian**, create an invitation, and accept it in a separate browser profile or on a second device. Leave the Guardian view open.
3. In **Jury console → Digital arrest**, start the scenario and advance through four events. The score reaches **85/100** before the simulated transfer. In the Guardian view, acknowledge the alert and choose **Verify**.
4. Switch to **Analyst view**, open the Digital arrest case, select **Remove** beside **Safety disabled**, and recompute. The what-if score is **55/100**. The original case still shows 85/100.

The score reflects the demo`s configured rules and weights. It is not a probability that a payment is fraudulent.

## How it works

The React frontend sends QR, message, and CSV inputs to FastAPI. The backend stores session data in SQLite and combines payment signals, spending history, message evidence, and the simulated account timeline. WebSockets carry updates between the customer, Guardian, and analyst views.

| Path | What you`ll find |
| --- | --- |
| `backend/` | FastAPI routes, risk scoring, SQLite storage, and backend tests |
| `frontend/` | React workspaces, QR scanning, and browser tests |
| `evaluation/` | Seeded scenario generator, evaluation runner, and saved results |
| `docs/` | API reference, demo walkthrough, and limitations |

## Test and contribute

~~~sh
python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend exec -- playwright install chromium
npm --prefix frontend run test:e2e
~~~

Build the frontend before running Playwright. The browser test starts an isolated server and exercises QR decoding, live Guardian updates, and the analyst comparison.

To reproduce the [reported results](evaluation/results/results.json), run `python -m evaluation.evaluate --seed 42 --count 400`. The runner uses synthetic timelines and reports held-out results. Those results do not measure performance on real fraud.

For frontend development, start the API on port 8000, then run `npm --prefix frontend run dev` in a second terminal and open [http://localhost:5173](http://localhost:5173). See the [API reference](docs/api.md), [product requirements](PRD.md), and [known limitations](docs/limitations.md) before extending the system.
