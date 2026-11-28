# Reacalcul

**A recall can change after you check it. Reacalcul remembers your fridge’s exact serial and alerts you if a later CPSC notice adds it.**

> **A rule engine decides whether your serial is covered. A language model may only explain that decision, and its text is discarded if it contradicts the official notice.** Enforced in [`tests/test_thesis.py`](tests/test_thesis.py).

[![Deploy to Fly Sprites](https://github.com/Agozie180/reacalcul/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/Agozie180/reacalcul/actions/workflows/deploy.yml) [![MIT License](https://img.shields.io/badge/license-MIT-286247)](LICENSE)

| Open | What you can verify |
|---|---|
| [Live recall replay](https://reacalcul-b623b.sprites.app/?alert=example) | Compare two serials on the same model, then send a real example to your device. |
| [Run locally as a judge](judge.md) | Copy-paste setup for Windows, macOS, and Linux, with a screenshot of the expected result. |
| [90-second demo video](https://github.com/Agozie180/reacalcul/releases/download/hacksgiving-2026/reacalcul-hacksgiving-demo.mp4) · [Walkthrough and submission copy](DEMO.md) | The delivery receipt, the exact rule that triggered it, and the serial that stays outside. |
| [Live Sprite health](https://reacalcul-b623b.sprites.app/healthz) · [Deployment runs](https://github.com/Agozie180/reacalcul/actions/workflows/deploy.yml) | The release SHA and the CPSC connector import. |
| [Fly.io Hacksgiving 2026](https://fly.io/hacksgiving/) | Personal agent on Sprites with a connector. Targeting the $2,500 Grand Prize. |

## What did you build?

The January 2026 Frigidaire recall expansion added about **330,000 minifridges**. An owner who checked the July notice could have an old answer for the same fridge. Reacalcul keeps the label, checks the CPSC feed, and sends an opt-in device notification when an official change newly covers that exact serial. The alert opens the source and the manufacturer's refund instructions when the notice provides them. [July 2025 notice](https://www.cpsc.gov/Recalls/2025/Curtis-International-Recalls-Frigidaire-brand-Minifridges-Due-to-Fire-and-Burn-Hazards-More-Than-700-000-Reported-in-Property-Damage) · [January 2026 expansion](https://www.cpsc.gov/Recalls/2026/Curtis-International-Expands-Recall-of-Frigidaire-brand-Minifridges-Due-to-Fire-and-Burn-Hazards)

## Try it in 30 seconds

1. [Open the replay](https://reacalcul-b623b.sprites.app/?alert=example). Model `EFMIS121`, serial `A2210`, becomes newly covered. On the same model, `A2401` falls outside the January range.
2. Select **Send example to this device** and allow notifications. The historical sample goes through the same encrypted Web Push transport as a live alert. Open it to see the CPSC quote and refund link.
3. To start a live watch, save your own label and select **Enable device alerts**. The browser keeps its subscription after the tab closes.

## How it works

```mermaid
flowchart LR
    A[GitHub Actions hourly wake] --> B[Fly Sprite]
    S[Sprite's own hourly loop] --> B
    B -->|Fetches notices| C[Sprites Custom API connector]
    C --> D[Official CPSC feed]
    B --> E[SQLite labels, prior notices, alert queue, stored explanations]
    E -->|Confirmed new match and device opt-in| F[Encrypted Web Push]
    F --> G[Owner device]
    B -.->|Explains a verdict, never decides it| L[Ollama on the same Sprite]
```

## What's used, and what's deliberately not

| Surface | Used | Evidence, or the reason it is not |
|---|---|---|
| Fly.io Sprites | Yes | Hosts the app and keeps saved labels, the last feed snapshot, the delivery queue, and stored explanations across releases. [Deploy script](scripts/deploy.py) |
| Sprites Custom API connector | Yes | Imports the official notice identities during deploy and fetches the live CPSC feed for subsequent scans. [Live health](https://reacalcul-b623b.sprites.app/healthz) · [Feed import and watch](app.py) |
| Web Push | Yes | Delivers the labeled example and real alerts through one encrypted transport. [Sender](watch_push.py) · [Browser worker](sw.js) · decryption test in [tests/test_push.py](tests/test_push.py) |
| Ollama on the Sprite | Yes, explanations only | The app calls Gemma 3 4B over loopback. The rule engine decides coverage and triggers alerts. [LLM client](llm.py) |
| Scheduling on the Sprite | Yes, while the Sprite is awake | An in-process hourly loop in [app.py](app.py) (`run_scheduler`). A GitHub Actions cron still wakes a sleeping Sprite. |
| Slack or GitHub connector | No | Alerts go to the owner's device through Web Push, which needs no account linking. A chat connector would add a delivery channel, not a capability this watch lacks. |
| Other recall families | No | The notice parser is written for the Curtis International serial-range format. Guessing at other formats could produce a wrong "not covered" answer, so unsupported notices go to manual review instead. |

## When an alert can fire

| Decision | Evidence |
|---|---|
| The saved `EFMIS121 / A2210` becomes eligible when the range `A2001–A2310` appears. `A2401` stays outside. | [Live replay](https://reacalcul-b623b.sprites.app/?alert=example) · [Delivery and retry test](tests/test_push.py) |
| A saved label receives alerts after device opt-in. A serial already covered by the previous feed receives no new alert. | [Queue logic](watch_push.py) · [Same-notice edit test](tests/test_push.py) |
| When the previous scope is ambiguous, the watch links to the official notice for review. A later parsed range alone is insufficient to send a newly-covered alert. | [Ambiguous-scope regression test](tests/test_push.py) |

## The thesis, enforced (not asserted)

| The system decides | The system is structurally prevented from deciding |
|---|---|
| Coverage: a range check on the official notice text (`matching` in [app.py](app.py)). | The model cannot change a verdict. A reply that says "not covered" for a covered serial, or "covered" for an outside one, is rejected and never stored. |
| Which serials and ranges exist: the notice text. | The model cannot cite a serial, model number, or range that is not in the notice or on your label. An invented `A2999` is rejected. |
| Whether an alert fires: the feed diff and your opt-in. | Saving a label, the replay, and the example alert never call the model: a test makes the model raise if it is consulted. The delivery queue in [watch_push.py](watch_push.py) does not import the model module. |

Each row is a test in [tests/test_thesis.py](tests/test_thesis.py) and [tests/test_llm.py](tests/test_llm.py) that would fail if the model could influence a decision.

## Measured

| Claim | Number | Reproduce with |
|---|---|---|
| Live replay API round trip (6 calls, one run from one machine) | 0.59 s median, 0.96 s max | `python3 scripts/verify_demo.py` |
| Live replay reproduces both outcomes, the exact CPSC quote, and the sample refund link | 3/3 calls per serial | `python3 scripts/verify_demo.py` |
| Live CPSC feed check (local server, direct to CPSC, one run) | 0.85 s | save a label, then select **Check CPSC now** |
| Explanation generation on the Sprite (one run per serial) | 11.0 s for `A2210`, 8.9 s for `A2401` | Call `llm.explain` with the January notice, its rule-engine verdict, and the deployed Ollama model. The public demo serves the stored results. |
| Stored demo explanations on the live Sprite | Both serials return `reacalcul-gemma3:4b` | Select **Explain in plain English** for each serial in the [live replay](https://reacalcul-b623b.sprites.app/?alert=example). |
| Automated tests | 30 | `python3 -m unittest discover -s tests -v` |

The tests cover saved-label matching, duplicate suppression, delivery retry, ambiguous prior scope, decryption of the Web Push payload, the LLM grounding guard, stored explanations, rate-limit handling, and the scheduler loop. Device notification delivery has its own browser and push-provider latency, which these numbers do not include.

## Plain-English explanations (LLM)

**The rule engine decides; the model only explains.** Coverage is a deterministic range check against the official notice text. The **Explain in plain English** button asks an LLM to restate that verdict for a consumer. The reply is shown only if every model or serial it mentions appears in the official notice or on your label, it contains no links, and it does not contradict the verdict. Otherwise the app shows an error and the rule engine's own wording stands. Explanations are stored in SQLite, so each is generated once and survives Sprite restarts; the two demo explanations are generated at startup.

The live Sprite runs Gemma 3 4B through Ollama. The web service starts after Ollama and calls it over loopback. Both services run on the same Sprite, so explanations need no external model API key.

| Provider | Settings |
|---|---|
| Ollama on the live Sprite | `REACALCUL_LLM_URL=http://127.0.0.1:11434/v1` and `REACALCUL_LLM_MODEL=reacalcul-gemma3:4b` |
| Pollinations (code default) | With no model settings, the app uses the keyless Pollinations endpoint. |
| Ollama on your own machine | `REACALCUL_LLM_URL=http://localhost:11434/v1` and `REACALCUL_LLM_MODEL=<a pulled model>` |
| Ollama cloud | `REACALCUL_LLM_URL=https://ollama.com/v1`, `REACALCUL_LLM_MODEL=gpt-oss:20b`, `REACALCUL_LLM_KEY=<free account key>` |
| Off | `REACALCUL_LLM=off` |

## Limitations, stated plainly

- **No real expansion has fired a live alert yet.** The alert you can trigger is a labeled replay of the real January 2026 notice. The delivery path is the live one, and it is covered by tests, but no real future notice has exercised it.
- **One recall family.** The live watch covers the U.S. Curtis International Frigidaire minifridge series and stores one model and serial per browser. Notices in other formats go to manual review. The historical sample labels are illustrative. The CPSC notices and January unit count are real.
- **The agent is a rules engine with a language model beside it.** The model writes explanations. It does not reason about coverage, by design. See the thesis table above.
- **Explanation availability.** The app stores generated explanations in SQLite. A new label needs a response from Ollama. If generation times out or the reply fails validation, the app still shows the coverage verdict and its CPSC evidence.
- **Sleeping Sprite.** A Sprite scales to zero when idle. The first request after a sleep took about 7 seconds in one measurement. A GitHub Actions cron wakes it hourly, and its own loop runs while it is awake. The official feed is fetched about once a day, so a notice can be picked up up to roughly a day after CPSC publishes it.
- **Device alerts** need browser permission and a Web Push-capable browser. On iOS or iPadOS, open the site from the Home Screen. Automated browser tests could not register for push in a headless profile, so confirm the example notification on your own device.
- The first successful scan establishes the baseline. New notice formats can require manual review.

## Disclosures

Reacalcul is not affiliated with the U.S. Consumer Product Safety Commission, Curtis International, or Frigidaire. The official CPSC notice is the source of truth for coverage and remedies; check it before acting. The plain-English text is produced by a language model, is labeled as such in the app, and can be wrong or unavailable; the verdict shown above it comes from the rule engine. No secrets are committed. The Sprites token and refresh key live in GitHub Actions secrets.

## Run locally

Use Python 3.10 or later. The bundled CPSC snapshot lets you reproduce the historical comparison without credentials.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 app.py
```

Open `http://localhost:8080`. The [deployment workflow](.github/workflows/deploy.yml) packages the tested dependencies for the Sprite, initializes the database, and checks the public revision. It can restore the previous release if verification fails. An independent deployment uses `SPRITES_TOKEN` and `WATCH_REFRESH_KEY` as Actions secrets and `CPSC_CONNECTOR_URL` for the Sprites Custom API gateway.

## License

The project code is available under the [MIT License](LICENSE). The recall notices and product photo come from the [U.S. Consumer Product Safety Commission](https://www.cpsc.gov/Recalls).
