# Reacalcul

**A recall can change after you check it. Reacalcul remembers your fridge’s exact serial and alerts you if a later CPSC notice adds it.**

> **A rule engine decides whether your serial is covered. A language model may only explain that decision, and the app checks its wording for known contradictions. Other errors can pass.** [Validation tests](tests/test_thesis.py)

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

![Reacalcul replay showing EFMIS121 serial A2210 inside the January recall range and A2401 outside it](docs/judge-local-replay.png)

![In-app confirmation of the historical notification for EFMIS121 serial A2210, reading “Example shown on this device”](docs/live-notification-confirmation.png)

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

| The system decides | How the app handles the model |
|---|---|
| Coverage: a range check on the official notice text (`matching` in [app.py](app.py)). | The model cannot change a verdict. For a covered serial, the validator rejects “is not covered” but can miss “falls outside the recall.” |
| Which serials and ranges exist: the notice text. | The validator checks codes it recognizes against the notice and the saved label. For example, it rejects an invented `A2999`. Other number formats can pass. |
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

**The rule engine decides; the model only explains.** Coverage is a deterministic range check against the official notice text. The **Explain in plain English** button asks an LLM to restate that verdict for a consumer. The validator rejects HTTP links, unfamiliar codes in the formats it recognizes, and certain phrases that conflict with the verdict. It can miss a contradiction expressed in different words. If it rejects a reply, the app shows an error alongside the rule engine’s verdict.

SQLite keeps explanations across Sprite restarts. At startup, the app looks up the two demo explanations and tries to generate any that are missing. It keeps those entries. When it saves a new explanation, it removes other entries older than 90 days. A later request can generate them again.

The live Sprite runs Gemma 3 4B through Ollama. The web service starts after Ollama and calls it over loopback. Both services run on the same Sprite, so explanations need no external model API key.

| Provider | Settings |
|---|---|
| Ollama on the live Sprite | `REACALCUL_LLM_URL=http://127.0.0.1:11434/v1` and `REACALCUL_LLM_MODEL=reacalcul-gemma3:4b` |
| Pollinations (code default) | With no model settings, the app uses the keyless Pollinations endpoint. |
| Ollama on your own machine | `REACALCUL_LLM_URL=http://localhost:11434/v1` and `REACALCUL_LLM_MODEL=<a pulled model>` |
| Ollama cloud | `REACALCUL_LLM_URL=https://ollama.com/v1`, `REACALCUL_LLM_MODEL=gpt-oss:20b`, `REACALCUL_LLM_KEY=<free account key>` |
| Off | `REACALCUL_LLM=off` |

## Limitations, stated plainly

- **Alerts from new CPSC expansions.** The alert you can trigger is a labeled replay of the real January 2026 notice. Chrome on Windows received this example through the live delivery path. As of November 28, 2026, the deployed watch had no recorded delivery triggered by a new CPSC expansion.
- **One recall family.** The live watch covers the U.S. Curtis International Frigidaire minifridge series and stores one model and serial per browser. For a relevant change whose serial range the app cannot determine, the watch links to the official notice for review. The historical sample labels are illustrative. The CPSC notices and January unit count are real.
- **The agent is a rules engine with a language model beside it.** The model writes explanations. It does not reason about coverage, by design. See the thesis table above.
- **Explanation availability.** The app stores generated explanations in SQLite. A label without a cached explanation needs a response from Ollama. If generation times out or the reply fails validation, the app still shows the coverage verdict and its CPSC evidence.
- **Sleeping Sprite.** A Sprite scales to zero when idle. The first request after a sleep took about 7 seconds in one measurement. GitHub Actions schedules an hourly wake, and the Sprite runs its own hourly check while awake. Scheduled checks reuse the last successful scan for 23 hours and 50 minutes. A delayed run or a failed fetch can push detection beyond a day. **Check CPSC now** can fetch sooner, once the last scan is at least 15 minutes old.
- **Device alerts** need browser permission and a Web Push-capable browser. On iOS or iPadOS, open the site from the Home Screen. On November 28, 2026, Chrome on Windows received the historical example for serial `A2210` from the live Sprite. Chrome listed “Historical example: recall coverage changed” in its active notifications, and the replay confirmed “Example shown on this device.”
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

## Set up Ollama on a fresh Sprite

The deployment workflow creates the `web` service. To reproduce the hosted explanations, install Ollama on the same Sprite and make the `ollama` command available on its `PATH`. The live deployment uses Ollama 0.40.19. [Linux installation](https://docs.ollama.com/linux) · [Ollama 0.40.19](https://github.com/ollama/ollama/releases/tag/v0.40.19)

1. In the Sprite shell, register Ollama as a service on loopback and pull the base model.

   ```sh
   sprite-env services create ollama --cmd "$(command -v ollama)" --args serve \
     --env OLLAMA_HOST=127.0.0.1:11434,OLLAMA_CONTEXT_LENGTH=2048 --dir /home/sprite
   ollama pull gemma3:4b
   ```

2. Save the following as `Modelfile` on the Sprite. It contains the chat template and generation settings used by the live model.

   ```text
   FROM gemma3:4b
   PARAMETER seed 42
   PARAMETER num_predict 100
   TEMPLATE """{{- range $i, $_ := .Messages }}
   {{- $last := eq (len (slice $.Messages $i)) 1 }}
   {{- if or (eq .Role "user") (eq .Role "system") }}<start_of_turn>user
   {{ .Content }}{{ if and $last (eq .Role "user") }}
   Reply in the second person. Use the final verdict, its reason and the rule that decided it to write one sentence about this fridge. If there is a serial range, copy that range from the rule. For example, "Your model X is covered because its serial number Y falls within the listed range L to H." Use the opposite wording for an outside-range verdict. Omit advice, remedies and general recall history.{{ end }}<end_of_turn>
   {{ if $last }}<start_of_turn>model
   {{ end }}
   {{- else if eq .Role "assistant" }}<start_of_turn>model
   {{ .Content }}{{ if not $last }}<end_of_turn>
   {{ end }}
   {{- end }}
   {{- end }}"""
   ```

   Run `ollama create reacalcul-gemma3:4b -f Modelfile` and confirm the name with `ollama list`.

3. After the first app deployment succeeds, replace its default `web` service definition on the new Sprite. These settings keep the app’s entrypoint, database, and public port, and start Ollama before the app.

   ```sh
   sprite-env services delete web
   sprite-env services create web --cmd python3 \
     --args /home/sprite/reacalcul/app.py,serve --dir /home/sprite/reacalcul \
     --http-port 8080 --needs ollama \
     --env REACALCUL_DB=/home/sprite/reacalcul-data/reacalcul.sqlite,REACALCUL_LLM_URL=http://127.0.0.1:11434/v1,REACALCUL_LLM_MODEL=reacalcul-gemma3:4b
   ```

4. In the public replay, select **Explain in plain English** for each serial. Both replies should show `reacalcul-gemma3:4b`. If either shows an earlier provider, clear its cached demo entries on the new Sprite and repeat the check.

   ```sh
   python3 - <<'PY'
   import sqlite3

   with sqlite3.connect('/home/sprite/reacalcul-data/reacalcul.sqlite') as db:
       for serial in ('A2210', 'A2401'):
           db.execute('DELETE FROM explanations WHERE key LIKE ? AND model <> ?',
                      (f'%|EFMIS121|{serial}|%', 'reacalcul-gemma3:4b'))
   PY
   ```

## License

The project code is available under the [MIT License](LICENSE). The recall notices and product photo come from the [U.S. Consumer Product Safety Commission](https://www.cpsc.gov/Recalls).
