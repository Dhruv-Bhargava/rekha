# Seven-minute jury walkthrough

## Before the demo

Build and start the single-server app. Use localhost for a laptop webcam. For phones, serve the same origin through a trusted HTTPS reverse proxy with WebSocket forwarding. Open the app on both networks before the talk and confirm the live indicator. A plain HTTP LAN address supports pairing but phone cameras may be unavailable. Uploading an image or pasting a decoded URI works in that case.

From the customer workspace open Guardian and create an invitation. Have the judge scan the invitation with their phone and consent before the five-minute expiry. Use the jury console to open the analyst tab. The analyst link carries a demo role capability in the URL fragment, so share it only with the intended operator. Use a fresh demo session for the talk.

## Temporary HTTPS rehearsal

Use a separate database and a loopback listener for a temporary tunnel. After building the frontend, run these PowerShell commands from the repository root:

    $rekhaDemoDatabase = Join-Path $env:TEMP ('rekha-phone-demo-' + [guid]::NewGuid().ToString('N') + '.sqlite')
    $env:REKHA_DATABASE = 'sqlite:///' + $rekhaDemoDatabase.Replace('\', '/')
    $env:REKHA_TTL_HOURS = '2'
    python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8766 --no-access-log

In a second terminal with [cloudflared](https://developers.cloudflare.com/tunnel/downloads/) installed:

    cloudflared tunnel --url http://127.0.0.1:8766 --protocol http2 --edge-ip-version 4

Open the generated HTTPS URL on Phone 1. Anyone with the temporary URL can create a demo session, so use synthetic QR codes, messages and CSVs. Stop the tunnel when the rehearsal ends.

1. Display the [synthetic payment QR](../rekha-camera-test.png) on the laptop. On Phone 1, choose **REKHA Lens → Use camera**, grant camera access and scan the QR. Select **Analyse destination** and check for `jury.merchant@test` and ₹431.25.
2. On Phone 1, issue a Guardian invitation. Scan it on Phone 2, accept, and keep the Guardian page open with **Live connection** visible.
3. On Phone 1, use **Jury console → Digital arrest** and stop after the fourth event at **85/100**. On Phone 2, wait for the critical alert, select **Mark as read**, then choose **Verify**. Check that Phone 1 shows the Guardian recommendation.
4. On Phone 1, switch to **Analyst view**, open the Digital arrest case, select **Remove** beside **Safety disabled**, and recompute. Check for **85 → 55** and confirm the original score remains 85. For a separate analyst display, open the analyst link from Jury console on the laptop.

To exercise the browser integration against the same HTTPS origin, set `REKHA_DEMO_ORIGIN` to the tunnel URL and run `npm --prefix frontend run test:e2e`. This test uses a QR image upload and separate browser contexts. Record physical camera and two-phone checks only after observing them on the devices.

| Time | Action | Evidence |
| --- | --- | --- |
| 0:00–0:40 | Introduce REKHA as a layer that checks the context of an authorised payment. | Explain the difference between authorisation and informed consent. |
| 0:40–1:30 | Scan a judge's QR, or use Lens → Show safe test QR. Upload its saved PNG if camera access fails. Paste an unseen message in Sense and, if useful, attach it to the QR case from the case timeline selection. | Inspect the decoded destination, unverified name, actual evidence spans, and independent verification guidance. |
| 1:30–2:20 | In Behaviour DNA load Everyday, consent, preview, import, and assess the fixed ₹7,500 payment. Repeat with High spend. | Compare saved cases and different computed medians and amount flags. |
| 2:20–3:40 | Start Digital arrest in the jury console. Advance through FD liquidation, new beneficiary, limit change, and safety disable. Stop at 85. | The risk case reaches critical before the final transfer. The steps and scoring time come from the API. |
| 3:40–4:30 | On the judge phone, read the alert and choose verify. Check the customer or analyst timeline for the recommendation. | Pending, delivered, read, and responded are separate states. |
| 4:30–5:15 | In the analyst case select Remove on Safety disabled and recompute. Observe 85 → 55. Then advance the attempted ₹4.8 lakh transfer and record a simulated review decision. | The counterfactual leaves the case intact. The Guardian recommendation does not release a hold. |
| 5:15–6:15 | Run both legitimate scenarios. Compare the effect of a prior plan and open Evaluation. | Discuss false alerts, missed cases, and synthetic-only results. |
| 6:15–7:00 | Explain the proposed bank/PSP licensing model and MVP limits. | No transaction execution, notification delivery outside the active client, or claims of real-world accuracy. |

Keep a saved test QR, sample CSV downloaded from Behaviour DNA, and a plain-text QR payload available offline. A backup recording, if made during rehearsal, should be labelled as a recording. If pairing fails, revoke or reset and issue a fresh invite from an origin the judge can reach. Record two-device delivery as verified only after observing the alert, acknowledgement and recommendation on the physical devices.

