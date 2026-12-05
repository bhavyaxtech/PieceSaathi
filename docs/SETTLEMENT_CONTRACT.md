# PieceSaathi work register

`/` opens the independent work register. `/demo` and `/parchi` retain the original guided scenario and printable slip. `/settlement-slip` renders the newer register. The legacy [`CONTRACT.md`](CONTRACT.md) continues to apply to the original API.

## Records and attribution

Settlement tables are additive in the existing SQLite file. A job card is identified by an opaque batch ID and a session-local spoken/display number. A random token authorizes access to its session. The server stores its digest and the browser retains the token locally. The token does not appear in URLs or printed slips. This single-device prototype does not verify the identity of either speaker or provide account recovery.

Committed events hold terms, handover, assessment, deduction, review, or payment. Roles are `worker`, `contractor`, and `register` (the worker reports an entry from the contractor register). Pending speech lives in the dialog, not the record. Utterance capture is distinct from agreement with a claim. A correction appends an event referencing the event it replaces. A receipt is worker-confirmed and separate from calculated figures. The reported deduction and its review are independent of the accepted count.

## Reconciliation

Money uses integer paise. Whole-rupee speech input and derived spoken values are bounded to the supported vocabulary. Amounts are reported under distinct headings: expected at full acceptance, accepted value, pending value, disputed value, reported deduction and contractor net, and worker-confirmed receipts. An absent deduction remains unknown, so the contractor net is unknown until a deduction or explicit zero is supplied. Missing classifications are flagged, and counts that exceed the recorded handover are reported rather than reconciled silently. The slip and speech use the same server calculation. Slip audio refuses a stale revision.

`summary.count_check` reports the comparison basis (`assignment` or `handover`), the recorded count, and the contractor’s total when it exceeds that count. The app uses the assigned quantity until the worker records a handover. An assessment that exceeds the recorded count includes the warning in its confirmation readback. Confirming it saves a reported claim and leaves the worker’s count intact.

## API and concurrency

`POST /api/settlement/sessions` accepts `lang: hi|te` and returns a bearer token and state. Subsequent requests use `Authorization: Bearer …`.

- `GET /state` reads the active batch, revision, normalized dialog status, current readback and committed summary. The `guide` field identifies the current voice step (`job`, `handover`, `assessment` or `summary`). An open draft for one of the recording steps takes precedence. Otherwise, the guide points to the first missing record, or the summary when all three records have been confirmed.
- `POST /language` accepts `revision` and `lang: hi|te`. It updates the current session's language for the UI, input and readback while retaining its active batch, saved batches and pending dialog.
- `POST /action` changes role, starts or cancels a draft, selects a saved batch, or reads the summary. `new` starts a worker draft for a separate job card. It does not book financial changes. During a pending job confirmation, `edit_quantity` or `edit_rate` reopens only that field. A revised entry requires a fresh confirmation.
- `POST /turn` accepts one multipart input (`audio`, `text` or the labelled `sample`) and a `revision`. As with audio, a text turn must pass through confirmation. The sample is synthesized using the bundled engine and passed through real STT.
  At Step 3, the speaker can name the contractor or register as the source before entering numbers. The resulting readback names the selected source.
- `POST /confirm` accepts the revision, exact proposal ID and `yes|no`. Voice confirmation uses the same finalization logic. A repeated committed proposal is idempotent.
  Confirming a new job makes its card active and returns a readback that names the saved card number.
- `GET /slip?batch=…` returns an owned batch and its summary. `GET /audio?revision=…` synthesizes the matching readback in memory. Optional `batch` reads the slip summary at that revision. New records do not use the legacy public WAV cache.

The client captures the revision before recording. The service checks it before and after recognition and applies changes in one transaction. A stale turn returns 409. A failed audio decode or an incomplete record re-prompts without committing the draft.

## Verify

```sh
docker compose up --build
cd backend
python -m pytest -q
cd ../frontend
npm run build
```

The host suite skips real-audio checks when Vosk or FFmpeg is unavailable. The Docker verification should also exercise actual WAV input for both languages. Synthesized speech exercises the pipeline but does not measure performance with real speakers, dialects, or noisy recordings. The upgraded code was developed as an independent project. No Wispr Flow use is inferred from these changes.
