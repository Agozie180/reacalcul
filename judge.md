# Judge guide

Run Reacalcul locally to replay two official CPSC notices and see why a recall expansion changes the answer for one serial and leaves the other outside the range. You’ll need Git and Python 3.10 or later. The replay uses the bundled notices and needs no Fly.io account or API keys.

For a quick check without installing anything, [jump to the hosted replay instructions](#3-try-the-deployed-agent).

## 1. Start Reacalcul

**macOS or Linux**

```sh
git clone https://github.com/Agozie180/reacalcul.git
cd reacalcul
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

**Windows PowerShell**

```powershell
git clone https://github.com/Agozie180/reacalcul.git
cd reacalcul
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Leave the terminal open and visit [http://localhost:8080](http://localhost:8080). Press `Ctrl+C` in the terminal when you’re done.

## 2. Check the two serials

1. Click **Replay a real recall**. On model `EFMIS121`, serial `A2210` becomes **Newly covered** in January 2026. The receipt quotes the CPSC range `A2001–A2310` and links to the official refund instructions.
2. Click **Try A2401 instead**. The model stays the same, and the result is **Outside this notice’s serial range**. The example alert is absent for this serial.

![Local Reacalcul replay comparing a newly covered A2210 and an outside-range A2401 on the same Frigidaire model](docs/judge-local-replay.png)

## 3. Try the deployed agent

For the Fly Sprite, CPSC connector, and device notification, open the hosted replay and select **Send example to this device**. This sends a labeled example from the historical notice. [Hosted replay](https://reacalcul-b623b.sprites.app/?alert=example) · [Sprite health](https://reacalcul-b623b.sprites.app/healthz)

1. Open the hosted replay. It starts with model `EFMIS121` and serial `A2210`. Select **Explain in plain English**. The model name `reacalcul-gemma3:4b` appears with the explanation. Compare it with the quoted range `A2001–A2310` above it.
2. Select **Send example to this device** and allow notifications for the site. On iPhone or iPad, open the site from the Home Screen first. “Accepted by your browser’s push service” means the message is on its way. “Example shown on this device” means the browser displayed it. The notification title is **Historical example: recall coverage changed**.
3. Select **Try A2401 instead** and compare the January result. This serial is outside the range. Select **Explain in plain English** again to see how the same rule applies to the second label.
4. To try the ongoing watch, select **Set up my watch**, enter a label, and select **Save fridge label**. **Check CPSC now** shows the latest scan for that label. **Enable device alerts** opts this browser into future qualifying changes. You can end the subscription with **Turn off alerts**.

## 4. Verify the results from the terminal

Open a second terminal in the cloned `reacalcul` directory. The first command runs the local tests. The second checks the public Sprite, its CPSC connector, and both sample serials. The public check needs internet access.

**macOS or Linux**

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/verify_demo.py
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\verify_demo.py
```

The local suite ends with `OK`. The public check prints `PASS` for the live Sprite and connector, then `3/3 replays per label` for the two serials.
