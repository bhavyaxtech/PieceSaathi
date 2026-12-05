import { useEffect, useRef, useState } from "react";
import type { Lang } from "../i18n";
import { readToken, saveToken, settlement, SettlementError, type Command, type Role, type SettlementState } from "../settlementApi";
import { say, useSettlementLanguage } from "../settlementCopy";
import { useRecorder } from "../useRecorder";
import { useSettlementAudio } from "../useSettlementAudio";
import { BundleIcon, MicIcon, PlayIcon, StopIcon } from "./Icons";
import { EventHistory, localDate, RecordTotals } from "./SettlementRecord";

const languages = { te: "తెలుగు", hi: "हिन्दी" } as const;
const roles: Role[] = ["worker", "contractor", "register"];
const workerTasks = ["job", "handover", "payment", "review"] as const;
const otherTasks = ["assessment", "deduction"] as const;
const assessmentSources = { contractor: "guideContractor", register: "guideRegister" } as const;
const guideSteps = {
  job: { number: 1, title: "guideJob", question: "guideJobQuestion" },
  handover: { number: 2, title: "guideHandover", question: "guideHandoverQuestion" },
  assessment: { number: 3, title: "assessment", question: "guideAssessmentQuestion" },
  summary: { number: 4, title: "guideSummary", question: "guideSummaryQuestion" },
} as const;

export function Settlement() {
  const [token, setToken] = useState(readToken);
  const [state, setState] = useState<SettlementState | null>(null);
  const [selected, setSelected] = useState<Lang>();
  const [loading, setLoading] = useState(!!token);
  const [busy, setBusy] = useState(false);
  const [playingExample, setPlayingExample] = useState(false);
  const [error, setError] = useState<"unavailable" | "changed" | null>(null);
  const [fallback, setFallback] = useState("");
  const [showCards, setShowCards] = useState(false);
  const recordingRevision = useRef<number | null>(null);
  const audio = useSettlementAudio();
  const lang = useSettlementLanguage(state?.lang, "title", selected);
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
    setSelected(language);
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
    if (!token || revision == null || busy) return false;
    audio.stop();
    setBusy(true);
    setError(null);
    try {
      const next = await work(token, revision);
      setState(next);
      if (next.reply.destination === "slip" && next.batch) {
        window.location.assign(`/settlement-slip?batch=${encodeURIComponent(next.batch.id)}`);
      } else {
        void audio.play(() => settlement.audio(token, next.revision));
      }
      return true;
    } catch (err) {
      if (err instanceof SettlementError && err.status === 409) {
        try { setState(await settlement.state(token)); setError("changed"); }
        catch { setError("unavailable"); }
      } else setError("unavailable");
      return false;
    } finally { setBusy(false); }
  }

  const recorder = useRecorder(blob => {
    const revision = recordingRevision.current;
    recordingRevision.current = null;
    if (revision != null) void send((key, expected) => settlement.turn(key, expected, blob), revision);
  });
  const blocked = recorder.issue === "insecure" || recorder.issue === "unsupported";
  const locked = busy || playingExample || recorder.phase !== "idle";
  const draft = state?.dialog.mode;
  const editLocked = locked || !!draft;
  const step = state && (!draft || draft === state.guide) ? guideSteps[state.guide] : null;
  const chooseSource = !draft && state?.guide === "assessment";
  const needsSource = chooseSource && state.dialog.role === "worker";
  const needsWorker = !draft && state?.guide === "handover" && state.dialog.role !== "worker";
  const canSkip = state?.dialog.ask === "due" || state?.dialog.ask === "description";
  const status = busy ? "processing" : recorder.phase === "starting" ? "starting" : recorder.phase === "recording" ? "recording" : audio.speaking ? "speaking" : "idle";
  const action = (command: Command, batch?: string) => send((key, revision) => settlement.action(key, revision, command, batch));
  const switchLanguage = (language: Lang) => {
    if (!locked && language !== lang) void send((key, revision) => settlement.switchLanguage(key, revision, language));
  };
  const inputTurn = (input: string | null) => send((key, revision) => settlement.turn(key, revision, input));
  const playExample = async () => {
    if (!token || !state || locked) return;
    const revision = state.revision;
    setPlayingExample(true);
    try {
      await audio.play(() => settlement.exampleAudio(token, revision), true);
      await send((key, expected) => settlement.turn(key, expected, null), revision);
    } finally {
      setPlayingExample(false);
    }
  };
  const replay = () => { if (token && state) void audio.play(() => settlement.audio(token, state.revision)); };
  const mic = () => {
    if (recorder.phase !== "idle") { recorder.stop(); return; }
    if (!state || busy) return;
    recordingRevision.current = state.revision;
    audio.stop();
    void recorder.start();
  };
  const readback = state && <div className="ps-readback" aria-live="polite"><p>{state.reply[lang]}</p>
    <button type="button" onClick={replay} disabled={locked}>{l("replay")}</button></div>;

  return <div className="ps-shell" lang={lang} translate="no">
    <header className="ps-top ps-work-top"><a className="ps-brand" href="/" lang="en"><span className="ps-brand-icon"><BundleIcon size={24} /></span>PieceSaathi</a>
      {state && <div className="ps-top-actions">
        <div className="ps-lang-switch" role="group" aria-label={l("language")}>
          {(["te", "hi"] as const).map(language => <button type="button" key={language} lang={language} aria-pressed={lang === language}
            disabled={locked} onClick={() => switchLanguage(language)}>{languages[language]}</button>)}
        </div>
        {state.batch ? <a className="ps-action ps-primary" href={`/settlement-slip?batch=${encodeURIComponent(state.batch.id)}`}>{l("slip")}</a>
          : <button type="button" className="ps-action" disabled>{l("slip")}</button>}
      </div>}
    </header>
    <main className="ps-main" id="main-content">
      <section className="ps-intro">
        <div><h1>{l("title")}</h1><p>{l("subtitle")}</p></div>
        <span className="ps-offline"><i />{l("offline")}</span>
      </section>
      {error && <p className="ps-caution" role="alert">{l(error)}</p>}
      {loading && !state && <p role="status">{l("load")}</p>}
      {!loading && !state && <section className="ps-start ps-paper"><h2>{l("start")}</h2>
        <button type="button" disabled={busy} onClick={() => void begin("hi")} lang="hi">{languages.hi}</button>
        <button type="button" disabled={busy} onClick={() => void begin("te")} lang="te">{languages.te}</button>
      </section>}
      {state && <div className="ps-workspace">
        <section className="ps-voice" aria-labelledby="voice-step">
          <div className="ps-voice-top" aria-live="polite"><h2 id="voice-step">{l(step?.title ?? "voice")}</h2>
            <span className="ps-role-tag">{step ? `${l("step")} ${step.number}/4` : l(state.dialog.role)}</span></div>
          {draft ? readback : step && <p className="ps-guide-question">{l(needsSource ? "guideSource" : step.question)}</p>}
          {chooseSource && <div className="ps-guide-actions" role="group" aria-label={l("sourceLabel")}>
            {(["contractor", "register"] as const).map(source => <button type="button" key={source} aria-pressed={state.dialog.role === source}
              disabled={editLocked} onClick={() => { if (state.dialog.role !== source) void action(source); }}>{l(assessmentSources[source])}</button>)}
          </div>}
          {needsWorker && <div className="ps-guide-actions"><button type="button" disabled={editLocked}
            onClick={() => void action("worker")}>{l("guideWorker")}</button></div>}
          {state.example && (state.dialog.proposal_id
            ? <p className="ps-example"><span>{l("spokenExample")}</span><strong>{state.example}</strong></p>
            : <button type="button" className="ps-example" disabled={locked} onClick={() => void playExample()}>
              <span className="ps-example-play" aria-hidden="true"><PlayIcon size={16} /></span>
              <span><span>{l("example")}</span><strong>{state.example}</strong></span></button>)}
          <div className="ps-mic-stage"><button type="button" className={`ps-mic ps-mic-${status}`} disabled={blocked || busy || playingExample}
            onClick={mic} aria-label={l(status)}>{recorder.phase === "idle" ? <MicIcon size={38} /> : <StopIcon size={30} />}</button>
            <strong role="status" aria-live="polite">{l(status)}</strong></div>
          {!draft && state.guide === "summary" && <div className="ps-guide-actions">
            <button type="button" disabled={editLocked} onClick={() => void action("summary")}>{l("summary")}</button>
          </div>}
          {!draft && state.revision > 0 && readback}
          {recorder.issue && <p className="ps-voice-note" role="status">{l("blocked")}</p>}
          {audio.error && <p className="ps-voice-note" role="status">{l("audioError")}</p>}
          {state.dialog.proposal_id && <div className="ps-confirm" role="group" aria-label={l("answer")}>
            {(["yes", "no"] as const).map(answer => <button type="button" key={answer} disabled={locked} onClick={() => void send((key, revision) =>
              settlement.confirm(key, revision, state.dialog.proposal_id!, answer))}>{l(answer)}</button>)}</div>}
          {draft === "job" && state.dialog.proposal_id && <div className="ps-draft-actions">
            <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void action("edit_quantity")}>{l("editQuantity")}</button>
            <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void action("edit_rate")}>{l("editRate")}</button>
          </div>}
          {draft && !state.dialog.proposal_id && <div className="ps-draft-actions">
            {canSkip && <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void inputTurn(lang === "hi" ? "छोड़ें" : "వదిలేయండి")}>{l("skipOptional")}</button>}
            <button type="button" className="ps-voice-link" disabled={locked} onClick={() => void action("cancel")}>{l("cancel")}</button>
          </div>}
          {state.heard && <details className="ps-fallback"><summary>{l("heard")}</summary><p>{state.heard}</p></details>}
          <details className="ps-fallback"><summary>{l("type")}</summary><p>{l("hint")}</p>
            <form onSubmit={async event => {
              event.preventDefault();
              const submitted = fallback;
              if (!locked && submitted.trim() && await inputTurn(submitted.trim())) {
                setFallback(current => current === submitted ? "" : current);
              }
            }}>
              <input maxLength={300} aria-label={l("type")} value={fallback} onChange={event => setFallback(event.target.value)} />
              <button type="submit" disabled={locked || !fallback.trim()}>{l("send")}</button>
            </form>
          </details>
        </section>
        <div className="ps-register">
          <section className="ps-paper ps-tools">
            <div className="ps-card-header">
              <div className="ps-tools-title"><h2>{state.batch ? `${l("batch")} #${state.batch.number}` : l("next")}</h2>{state.summary.terms.description && <p>{state.summary.terms.description}</p>}</div>
              <button type="button" className="ps-action ps-saved-toggle" aria-expanded={showCards} aria-controls="ps-saved-cards"
                disabled={!state.batches.length} onClick={() => setShowCards(open => !open)}>{l("jobList")}</button>
            </div>
            <div id="ps-saved-cards" hidden={!showCards}>
              {draft && state.batches.length > 1 && <p className="ps-caution"><a href="#voice-step">{l("finishBeforeSwitch")}</a></p>}
              <ul className="ps-batch-list" aria-label={l("jobList")}>{state.batches.map(batch => <li key={batch.id}>
                <button type="button" className="ps-action" aria-current={batch.id === state.batch?.id ? "true" : undefined}
                  disabled={editLocked || batch.id === state.batch?.id} onClick={() => void action("select", batch.id)}>
                  {l("batch")} #{batch.number} · {localDate(batch.created_at, lang)}</button></li>)}</ul>
            </div>
            <div className="ps-actions">
              {state.batch && <button type="button" className="ps-action" disabled={editLocked}
                onClick={() => void action("new")}>＋ {l("new")}</button>}
            </div>
            <details className="ps-more-actions"><summary>{l("moreActions")}</summary>
              {state.batch && <div className="ps-roles" role="group" aria-label={l("sourceLabel")}>{roles.map(role => <button type="button" key={role}
                aria-pressed={state.dialog.role === role} disabled={editLocked} onClick={() => void action(role)}>{l(role)}</button>)}</div>}
              <div className="ps-actions">
                {(state.batch ? (state.dialog.role === "worker" ? workerTasks : otherTasks) : (["job"] as const)).map(task => <button type="button"
                  className="ps-action" key={task} disabled={editLocked} onClick={() => void action(task)}>{l(task)}</button>)}
                {state.batch && state.guide !== "summary" && <button type="button" className="ps-action" disabled={editLocked}
                  onClick={() => void action("summary")}>{l("summary")}</button>}
              </div>
            </details>
          </section>
          {state.batch ? <>
            <RecordTotals summary={state.summary} lang={lang} />
            <EventHistory events={state.summary.events} lang={lang} />
          </> : <p className="ps-empty">{l("empty")}</p>}
        </div>
      </div>}
      <footer className="ps-footer"><a className="ps-demo-link" href="/demo">{l("demo")}</a></footer>
    </main>
  </div>;
}
