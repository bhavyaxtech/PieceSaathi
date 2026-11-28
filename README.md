# PieceSaathi (पीस साथी)

A voice-first work register for home-based pieceworkers. Speak an assignment to create a job card, record the handover, and compare it with a separately attributed contractor account. PieceSaathi reads changes back in Hindi or Telugu before saving them. Pending work, reported deductions, and money actually received remain separate on the printable settlement slip.

The upgraded product is an independent development project. The original guided scenario is still available at `/demo`.

---

## Run it

```bash
docker compose up
```

Then open **http://localhost:3000** in Chrome or Edge and choose **Hindi** or **Telugu**.

- **No API keys and no `.env` file needed.** Speech recognition and spoken replies run offline in both languages inside the container. The status bar shows "Cloud voice: key not set (optional)". That's expected.
- **The first build downloads the base images and packages once** (the image is about 1.5 GB and took 8 to 9 minutes on a slow connection). Once the image is built, it runs fully offline.
- **Microphone:** the browser only allows mic access on `localhost` or HTTPS. If the mic is blocked, tap the example clips in your chosen language. They send audio through the same recogniser.
- **Port 3000 already in use?** Change the left side of `ports` in `docker-compose.yml` (for example `"3001:3000"`) and open that port.

---

## Use the work register

1. Tap the microphone and say the assigned quantity and rate. Say the due day and a short description if you have them, or skip either. Confirm the readback to save the job card.
2. In the worker role, speak how many pieces were handed over. Choose the contractor role for a direct account, or **From register** when the worker is reading somebody else's register. Speak accepted, pending, or disputed counts. A reported deduction can be entered at the same time or separately.
3. Ask what is still open. To change the accepted count, say it as a correction in the original reporting role. If the correction changes how many pieces are accounted for, the app asks for the pending count instead of inferring it. Workers can review deductions and record money received independently.
4. Open **Settlement slip** to hear the reconciliation again or print it. The slip includes both accounts, the source of each claim, and the correction history.

The primary workflow starts empty and saves job cards in the local server's SQLite database. Your browser keeps a private session token to reopen them. Use sample data on shared or public devices. The prototype labels the source selected for a statement; it does not verify the identity of the speaker. Spoken monetary inputs are in whole rupees. Input is bound to the active job card, with older cards selectable from the saved list.

Mic access requires `localhost` or HTTPS. The example button generates a labelled sample voice with the bundled synthesizer and sends it through the same recognition pipeline. The expandable text fallback passes through the same dialog and confirmation logic, without testing the recognizer. See [the settlement contract](docs/SETTLEMENT_CONTRACT.md) for implementation and test details.

## Try the original guided demo (about 2 minutes)

Open **Guided demo** from the header or visit **http://localhost:3000/demo**.

Shabana is a **fictional example**. It's Saturday, settlement day. The contractor's register says **₹150** is due. A strip at the top of the page walks you through four steps, shows the exact sentence to say at each one, and ticks each step off when it's done.

| Step | Say in Hindi (or tap the example) | What happens |
|---|---|---|
| 1. Record Saturday's bundle | "पच्चीस पीस दिए" ("I delivered 25 pieces"), then "बारह रुपये" ("twelve rupees"), then "हाँ" ("yes") | The app asks for the rate, then reads back "शनिवार, पच्चीस पीस, बारह रुपये हर पीस। कुल तीन सौ रुपये। जोड़ दूँ?" ("Saturday, 25 pieces at ₹12 each. Total ₹300. Shall I add it?"). Nothing is saved until you say हाँ. Balance goes **₹150 → ₹450**. |
| 2. Ask what's due | "कितना बाकी है" ("How much is due?") | It speaks the breakdown: work done, received, deductions, balance. |
| 3. Find the difference | Click **"Compare with contractor's register"** | Her record and his appear side by side. The Saturday ₹300 row exists only in hers. |
| 4. Fix a mistake | "गुरुवार की कटौती गलत है" ("Thursday's deduction is wrong"), then "बीस रुपये" ("twenty rupees"), then "हाँ" | Thursday's thread deduction changes from ₹30 to ₹20. Balance goes **₹450 → ₹460**. |

| Step | Say in Telugu | English |
|---|---|---|
| 1 | ఈరోజు ఇరవై ఐదు పీసులు ఇచ్చాను | I delivered 25 pieces today |
| 1, rate | పన్నెండు రూపాయలు | Twelve rupees |
| 1 and 4, confirm | అవును | Yes |
| 2 | ఎంత బాకీ ఉంది | How much is due? |
| 4 | గురువారం కోత తప్పు | Thursday's deduction is wrong |
| 4, new amount | ఇరవై రూపాయలు | Twenty rupees |

Then open **Hisaab Parchi** (top right). It's a printable settlement slip that explains the full **₹310** gap: +₹300 for the uncounted bundle and +₹10 for the corrected deduction. Use **Print / Save as PDF** to get it on paper.

**Every step also works with buttons:** the yes and no buttons on the phone and the example clips. **"What did it hear?"** under each reply shows the raw transcript, the parsed fields and the balance arithmetic. **Reset demo** starts over.

---

## Why voice

The workers we designed for already keep their accounts in speech: what they told the contractor, what he said back. Paper slips get lost, and the contractor's register is often the only organised record. PieceSaathi lets her keep her own record in the words she already uses, and check the arithmetic by listening instead of reading a table. The spoken readback and confirmation are the core safety feature, because a wrong number changes someone's earnings.

---

## How it works

Each language has its own pack with a recogniser model, per-step word lists, a number and keyword parser, readback lines, a voice and example clips. The intro choice sets the session language on reset. Reloading keeps that choice.

1. **Capture:** push-to-talk in the browser (MediaRecorder). The clip is sent to the server over plain HTTP.
2. **Decode:** FFmpeg converts any browser format (WebM, Ogg, MP4) to 16 kHz mono PCM.
3. **Recognise:** the [Vosk](https://alphacephei.com/vosk/) small model for the session language runs offline, with a **restricted word list per step**. For a rate, the list focuses on numbers and currency words. In a Hindi test this turned confident wrong guesses (40 pieces heard as "चालीस लाख", 40 lakh) into dropped words, which the app can detect and ask again.
4. **Understand:** a deterministic parser (no LLM) turns the transcript into an intent and slots. It handles number words from 0 to 99,999, payments, deductions, corrections and balance questions. The Telugu parser accepts fused forms like ఇరవైఐదు (25) and variants like అయిదు (5).
5. **Dialog:** a slot-filling state machine asks one thing at a time (quantity, then rate) and never saves without a spoken or tapped confirmation.
6. **Ledger:** event-sourced SQLite. Every entry and correction is an event, amounts are stored in paise, and the balance is always recalculated from the events. A correction never overwrites the original entry, so the parchi can show the amendment history. Each proposal has a confirmation id, so a double "yes" saves only once.
7. **Speak back:** [Piper](https://github.com/OHF-Voice/piper1-gpl) speaks replies offline in Hindi and Telugu. Hindi can fall back to eSpeak NG. If a Telugu voice is unavailable, its replies are shown as text.

### Repo layout

```
docker-compose.yml   one service, port 3000
Dockerfile           Node stage builds the frontend, Python stage runs FastAPI
backend/app/
  api.py, service.py         HTTP API and turn orchestration
  voice/stt.py, grammars.py  FFmpeg + Vosk with per-step word lists
  voice/tts.py               Piper, eSpeak fallback, WAV cache
  nlu/numbers.py, parser.py  number and intent parsing entry points
  nlu/lang/                  Hindi and Telugu language packs
  dialog/machine.py          slot-filling state machine
  ledger/store.py, seed.py   event-sourced SQLite, demo week
backend/tests/       241 tests passed, 1 skipped on the host (Telugu audio)
frontend/            Vite + React + TypeScript, no UI libraries
models/              vendored Hindi and Telugu Vosk models and Piper voices
assets/samples/      example clips (synthetic voice, see licences)
design/              story copy, palette, illustrations
docs/CONTRACT.md     API and dialog contract
docs/SPEC.md         product and demo spec
docs/I18N_DESIGN.md  language pack design and Telugu demo phrases
docs/research/telugu_gate.md  Telugu feasibility test and results
```

---

## Configuration

All variables are optional. See `.env.example`.

| Variable | Default | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | empty | Reserved for an optional cloud Indic voice. It isn't used in this prototype. Only its status is shown. |
| `DATA_DIR` | `/data` | SQLite database and TTS cache. This is a Docker volume, so the demo state survives restarts. |
| `VOSK_MODEL_DIR` | `/models/vosk-model-small-hi-0.22` | Speech recognition model. |
| `PIPER_VOICE` | `/models/piper/hi_IN-pratham-medium.onnx` | Hindi voice for the spoken replies. |

---

## Dependencies and what happens if they fail

| Dependency | Cost | If it fails or becomes unavailable |
|---|---|---|
| Vosk Hindi model (Apache 2.0) | free, offline, vendored | The app still starts and the status chip shows "unavailable", but voice input (and the example clips) stop being recognised. |
| Vosk Telugu small model (Apache 2.0) | free, offline, vendored | Telugu recognition shows "unavailable" for the mic and example clips. Hindi has its own model. |
| Piper Hindi voice | free, offline, vendored | Falls back to eSpeak NG. If both fail, replies are shown as text only. |
| Piper Telugu voice `te_IN-padmavathi-medium` (dataset CC BY 4.0) | free, offline, vendored | Telugu replies are shown as text if the voice fails. The dataset licence permits commercial use with attribution. |
| Noto Sans Telugu (SIL OFL 1.1) | free, offline, vendored | The browser uses a fallback font if it cannot load the bundled font. |
| eSpeak NG | free, offline | Fallback only. |
| Sarvam (optional, future) | about ₹30 per audio hour for speech-to-text, about ₹30 per 10K characters for text-to-speech | Not required. The app is designed to keep working offline without it. |

The Piper Hindi voice is licensed **CC BY-NC-SA 4.0** (non-commercial). It's fine for this prototype. A commercial launch would need a commercially licensed Hindi voice.

---

## Development

**Backend tests** (no Docker, Vosk or FFmpeg needed):

```bash
cd backend
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

**Frontend with a mock backend** (open `/demo` to play the original guided demo without the server):

```bash
cd frontend
npm install
VITE_MOCK=1 npm run dev
```

**Frontend against a running backend:** `npm run dev` proxies `/api` to `http://127.0.0.1:3000`. Set `VITE_API_TARGET` to change that.

**Replace the example clips with human recordings:** put WAV files named `sat_qty.wav`, `rate.wav`, `yes.wav`, `ask_balance.wav`, `fix.wav` and `new_amount.wav` in `assets/samples/recorded/`, then rebuild.

---

## Known limitations

- Tested with the bundled synthetic Hindi clips through the real recognizer. Accuracy on varied real voices, accents and noisy rooms is not measured yet.
- Telugu speech has been tested with synthetic clips only. The Telugu copy has yet to be reviewed by a native speaker.
- Whole rupees only. Rates like डेढ़ (1.5) or साढ़े (and a half) are not supported.
- The original guided demo has one contractor and one fictional week where “today” is Saturday. The work register uses the actual session date and one active job card per session.
- Tested in desktop Chrome and Edge. Recording in iOS Safari is untested.

---

## Licences

Third-party models, voices, fonts and tools are listed with their licences in [README-licenses.md](README-licenses.md).
