import { useEffect, useRef, useState } from "react";
import type { Lang } from "../i18n";
import { readToken, saveToken, settlement, SettlementError, type Command, type Role, type SettlementState } from "../settlementApi";
import { say } from "../settlementCopy";
import { useRecorder } from "../useRecorder";
import { useSettlementAudio } from "../useSettlementAudio";
import { BundleIcon, MicIcon, StopIcon } from "./Icons";
import { amount, Caption, EventHistory, localDate, RecordTotals } from "./SettlementRecord";

const roles: Role[] = ["worker", "contractor", "register"];
const workerTasks = ["job", "handover", "payment", "review"] as const;
const otherTasks = ["assessment", "deduction"] as const;

export function Settlement() {
  const [token, setToken] = useState(readToken);
  const [state, setState] = useState<SettlementState | null>(null);
  const [loading, setLoading] = useState(!!token);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"unavailable" | "changed" | null>(null);
  const [fallback, setFallback] = useState("");
  const recordingRevision = useRef<number | null>(null);
  const audio = useSettlementAudio();
  const lang = state?.lang ?? "hi";
  const l = (key: Parameters<typeof say>[1]) => say(lang, key);

  useEffect(() => {
    if (!token) return;
    let current = true;
    settlement.state(token).then(value => {
      if (current) setState(previous => previous && previous.revision > value.revision ? previous : value);
    }).catch(err => {
      if (!current) return;
      if (err instanceof SettlementError && err.status === 401) setToken(null);
      else setError("unavailable");
    }).finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [token]);

  async function begin(language: Lang) {
    setBusy(true);
    setError(null);
    try {
      const started = await settlement.create(language);
      saveToken(started.token);
      setState(started.state);
      setToken(started.token);
      void audio.play(() => settlement.audio(started.token, started.state.revision));
    } catch { setError("unavailable"); }
    finally { setBusy(false); }
  }

  async function send(work: (key: string, revision: number) => Promise<SettlementState>, revision = state?.revision) {
    if (!token || revision == null || busy) return;
    audio.stop();
    setBusy(true);
    setError(null);
    try {
      const next = await work(token, revision);
      setState(next);
      if (next.reply.destination === "slip" && next.batch) {
        window.location.assign(`/settlement-slip?batch=${encodeURIComponent(next.batch.id)}`);
        return;
      }
      void audio.play(() => settlement.audio(token, next.revision));
    } catch (err) {
      if (err instanceof SettlementError && err.status === 409) {
        try { setState(await settlement.state(token)); setError("changed"); }
        catch { setError("unavailable"); }
      } else setError("unavailable");
    } finally { setBusy(false); }
  }

  const recorder = useRecorder(blob => {
    const revision = recordingRevision.current;
    recordingRevision.current = null;
    if (revision != null) void send((key, expected) => settlement.turn(key, expected, blob), revision);
  });
  const blocked = recorder.issue === "insecure" || recorder.issue === "unsupported";
  const locked = busy || recorder.phase !== "idle";
  const status = busy ? "processing" : recorder.phase === "starting" ? "starting" : recorder.phase === "recording" ? "recording" : audio.speaking ? "speaking" : "idle";
  const action = (command: Command, batch?: string) => send((key, revision) => settlement.action(key, revision, command, batch));
  const replay = () => { if (token && state) void audio.play(() => settlement.audio(token, state.revision)); };
  const mic = () => {
    if (recorder.phase !== "idle") { recorder.stop(); return; }
    if (!state || busy) return;
    recordingRevision.current = state.revision;
    audio.stop();
    void recorder.start();
  };

  return <div className="ps-shell" lang={lang}>
    <header className="ps-top"><a className="ps-brand" href="/" lang="en"><span className="ps-brand-icon"><BundleIcon size={24} /></span>PieceSaathi</a>
      <a className="ps-demo-link" href="/demo"><Caption lang={lang} label="demo" /></a></header>
    <main className="ps-main" id="main-content">
      <section className="ps-intro">
        <div><h1>{l("title")}</h1><p>{l("subtitle")}</p></div>
        <span className="ps-offline"><i />{l("offline")}</span>
      </section>
      {error && <p className="ps-caution" role="alert">{l(error)}</p>}
      {loading && !state && <p role="status">{l("load")}</p>}
      {!loading && !state && <section className="ps-start ps-paper"><h2>{l("start")}</h2>
        <button type="button" disabled={busy} onClick={() => void begin("hi")} lang="hi">हिन्दी <small lang="en">Hindi</small></button>
        <button type="button" disabled={busy} onClick={() => void begin("te")} lang="te">తెలుగు <small lang="en">Telugu</small></button>
      </section>}
      {state && <div className="ps-workspace">
        <section className="ps-voice" aria-label={l("voice")}>
          <div className="ps-voice-top"><h2>{l("voice")}</h2><span className="ps-role-tag">{l(state.dialog.role)}</span></div>
          <div className="ps-mic-stage"><button type="button" className={`ps-mic ps-mic-${status}`} disabled={blocked || busy}
            onClick={mic} aria-label={l(status)}>{recorder.phase === "idle" ? <MicIcon size={38} /> : <StopIcon size={30} />}</button>
            <strong role="status" aria-live="polite">{l(status)}</strong></div>
          <div className="ps-readback" aria-live="polite"><p>{state.reply[lang]}</p><small lang="en">{state.reply.en}</small>
            <button type="button" onClick={replay} disabled={locked}>{l("replay")}</button></div>
          {recorder.issue && <p className="ps-voice-note" role="status">{l("blocked")}</p>}
          {audio.error && <p className="ps-voice-note" role="status">{l("audioError")}</p>}
          {state.dialog.proposal_id && <div className="ps-confirm" aria-label={l("answer")}>
            {(["yes", "no"] as const).map(answer => <button type="button" key={answer} disabled={locked} onClick={() => void send((key, revision) =>
              settlement.confirm(key, revision, state.dialog.proposal_id!, answer))}>{l(answer)}</button>)}</div>}
          {!!state.dialog.mode && !state.dialog.proposal_id && <button type="button" className="ps-voice-link" disabled={locked} onClick={() => void action("cancel")}>{l("cancel")}</button>}
          {state.example && <button type="button" className="ps-example" disabled={locked} onClick={() => void send((key, revision) => settlement.turn(key, revision, null))}>
            <span>{l("example")}</span><strong>{state.example}</strong></button>}
          {state.heard && <details className="ps-fallback"><summary>{l("heard")}</summary><p>{state.heard}</p></details>}
          <details className="ps-fallback"><summary>{l("type")}</summary><p>{l("hint")}</p>
            <form onSubmit={event => { event.preventDefault(); const input = fallback.trim(); if (input) { setFallback(""); void send((key, revision) => settlement.turn(key, revision, input)); } }}>
              <input maxLength={300} aria-label={l("type")} value={fallback} onChange={event => setFallback(event.target.value)} />
              <button type="submit" disabled={locked || !fallback.trim()}>{l("send")}</button>
            </form>
          </details>
        </section>
        <div className="ps-register">
          <section className="ps-paper ps-tools">
            <div className="ps-tools-title"><div><h2>{state.batch ? `${l("batch")} #${state.batch.number}` : l("next")}</h2>{state.summary.terms.description && <p>{state.summary.terms.description}</p>}</div>
              {state.batch && <a className="ps-action ps-primary" href={`/settlement-slip?batch=${encodeURIComponent(state.batch.id)}`}>{l("slip")}</a>}</div>
            {state.batch && <div className="ps-roles" role="group" aria-label={l("sourceLabel")}>{roles.map(role => <button type="button" key={role} aria-pressed={state.dialog.role === role} disabled={locked || !!state.dialog.mode} onClick={() => void action(role)}>{l(role)}</button>)}</div>}
            <div className="ps-actions">
              {(state.batch ? (state.dialog.role === "worker" ? workerTasks : otherTasks) : (["job"] as const)).map(task => <button type="button" className="ps-action" key={task} disabled={locked || !!state.dialog.mode} onClick={() => void action(task)}>{l(task)}</button>)}
              {state.batch && <><button type="button" className="ps-action" disabled={locked || !!state.dialog.mode} onClick={() => void action("summary")}>{l("summary")}</button>
                {state.dialog.role === "worker" && <button type="button" className="ps-action" disabled={locked || !!state.dialog.mode} onClick={() => void action("new")}>＋ {l("new")}</button>}</>}
            </div>
          </section>
          {state.batch ? <>
            <ol className="ps-progress">{([ ["job", true], ["handover", state.summary.handover != null], ["assessment", state.summary.accepted != null], ["payment", state.summary.received_paise != null] ] as const)
              .map(([item, done]) => <li key={item} className={done ? "ps-done" : ""}><span>{done ? "✓" : "○"}</span>{l(item)}</li>)}</ol>
            <RecordTotals summary={state.summary} lang={lang} />
            <EventHistory events={state.summary.events} lang={lang} />
          </> : <p className="ps-empty">{l("empty")}</p>}
          {state.batches.length > 1 && <section className="ps-paper"><h2>{l("jobList")}</h2><ul className="ps-batch-list">{state.batches.map(batch => <li key={batch.id}>
            <button type="button" className="ps-action" disabled={locked || !!state.dialog.mode || batch.id === state.batch?.id} onClick={() => void action("select", batch.id)}>
              #{batch.number} · {localDate(batch.created_at, lang)}{batch.id === state.batch?.id && ` · ${amount(state.summary.expected_paise)}`}</button></li>)}</ul></section>}
        </div>
      </div>}
    </main>
  </div>;
}
