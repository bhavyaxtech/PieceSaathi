import { useEffect, useRef, useState } from "react";
import type { Lang } from "../i18n";
import { readToken, saveToken, settlement, SettlementError, type Command, type Role, type SettlementState } from "../settlementApi";
import { say, useSettlementLanguage } from "../settlementCopy";
import { useRecorder } from "../useRecorder";
import { useSettlementAudio } from "../useSettlementAudio";
import { BundleIcon, MicIcon, PlayIcon, StopIcon } from "./Icons";
import { amount, EventHistory, localDate, RecordTotals } from "./SettlementRecord";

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
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [playingExample, setPlayingExample] = useState(false);
  const [error, setError] = useState<"unavailable" | "changed" | null>(null);
  const [emptyRecording, setEmptyRecording] = useState(false);
  const [fallback, setFallback] = useState("");
  const [reminders, setReminders] = useState<Awaited<ReturnType<typeof settlement.reminders>>>([]);
  const [showCards, setShowCards] = useState(false);
  const [guided, setGuided] = useState(() => {
    try { return localStorage.getItem("piecesaathi.voiceGuide") === "on"; } catch { return false; }
  });
  const [armed, setArmed] = useState(false);
  const [notifications, setNotifications] = useState(false);
  const notified = useRef(new Set<string>());
  const instruction = useRef<SpeechSynthesisUtterance | null>(null);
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

  const revision = state?.revision;
  useEffect(() => {
    if (!token || revision == null) return;
    let current = true;
    const refresh = () => {
      void settlement.reminders(token).then(items => { if (current) setReminders(items); }).catch(() => undefined);
    };
    refresh();
    const timer = window.setInterval(refresh, 60_000);
    return () => { current = false; window.clearInterval(timer); };
  }, [token, revision]);

  async function begin(language: Lang) {
    setSelected(language);
    setBusy(true);
    setError(null);
    try {
      const started = await settlement.create(language);
      saveToken(started.token);
      setState(started.state);
      setToken(started.token);
      if (guided) {
        const ready = await settlement.action(started.token, started.state.revision, "voice_help");
        setState(current => current && current.revision > ready.revision ? current : ready);
        setArmed(true);
        void audio.play(() => settlement.audio(started.token, ready.revision));
      } else {
        void audio.play(() => settlement.audio(started.token, started.state.revision));
      }
    } catch { setError("unavailable"); }
    finally { setBusy(false); }
  }

  async function send(work: (key: string, revision: number) => Promise<SettlementState>, revision = state?.revision) {
    if (!token || revision == null || inFlight.current) return false;
    inFlight.current = true;
    if (instruction.current) window.speechSynthesis.cancel();
    audio.stop();
    setBusy(true);
    setError(null);
    setEmptyRecording(false);
    try {
      const next = await work(token, revision);
      setState(previous => previous && previous.revision > next.revision ? previous : next);
      if (next.reply.show_cards) setShowCards(true);
      if (next.reply.destination === "slip" && next.batch) {
        const mode = next.reply.statement_mode;
        window.location.assign(`/settlement-slip?batch=${encodeURIComponent(next.batch.id)}${mode ? `&share=${mode === "preview" ? "listen" : mode}` : ""}`);
      } else {
        void audio.play(() => settlement.audio(token, next.revision));
      }
      return true;
    } catch (err) {
      if (err instanceof SettlementError && err.status === 409) {
        try {
          const refreshed = await settlement.state(token);
          setState(previous => previous && previous.revision > refreshed.revision ? previous : refreshed);
          setError("changed");
        }
        catch { setError("unavailable"); }
      } else setError("unavailable");
      return false;
    } finally { inFlight.current = false; setBusy(false); }
  }

  const recorder = useRecorder(blob => {
    const revision = recordingRevision.current;
    recordingRevision.current = null;
    if (revision != null) void send((key, expected) => settlement.turn(key, expected, blob, guided), revision);
  });
  const audioActive = audio.pending || audio.speaking;
  const blocked = recorder.issue === "insecure" || recorder.issue === "unsupported";
  const locked = busy || playingExample || recorder.phase !== "idle";
  const draft = state?.dialog.mode;
  const editLocked = locked || !!draft;
  const step = state && (!draft || draft === state.guide) ? guideSteps[state.guide] : null;
  const chooseSource = !draft && state?.guide === "assessment";
  const needsSource = chooseSource && state.dialog.role === "worker";
  const needsWorker = !draft && state?.guide === "handover" && state.dialog.role !== "worker";
  const canSkip = state?.dialog.ask === "due" || state?.dialog.ask === "description";
  const status = busy || audio.pending ? "processing" : recorder.phase === "starting" ? "starting" : recorder.phase === "recording" ? "recording" : audio.speaking ? "speaking" : "idle";
  const action = async (command: Command, batch?: string) => {
    const changed = await send((key, revision) => settlement.action(key, revision, command, batch));
    if (changed && command === "new") setFallback("");
    return changed;
  };
  const switchLanguage = (language: Lang) => {
    if (!locked && language !== lang) void send((key, revision) => settlement.switchLanguage(key, revision, language));
  };
  const inputTurn = (input: string | null) => send((key, revision) => settlement.turn(key, revision, input));
  const playExample = async () => {
    if (!token || !state || locked) return;
    const revision = state.revision;
    if (instruction.current) window.speechSynthesis.cancel();
    setPlayingExample(true);
    try {
      await audio.play(() => settlement.exampleAudio(token, revision), true);
      await send((key, expected) => settlement.turn(key, expected, null), revision);
    } finally {
      setPlayingExample(false);
    }
  };
  const replay = () => {
    if (instruction.current) window.speechSynthesis.cancel();
    if (token && state) void audio.play(() => settlement.audio(token, state.revision));
  };
  const startListening = () => {
    if (!state || inFlight.current || audioActive || instruction.current || recordingRevision.current != null) return;
    recordingRevision.current = state.revision;
    setEmptyRecording(false);
    void recorder.start({
      autoStop: guided,
      onError: () => {
        recordingRevision.current = null;
        setArmed(false);
      },
      onSilence: () => {
        recordingRevision.current = null;
        setArmed(false);
        setEmptyRecording(true);
      },
    });
  };
  const mic = () => {
    if (recorder.phase !== "idle") { recorder.stop(); return; }
    if (guided) setArmed(true);
    startListening();
  };
  const toggleVoice = () => {
    const enable = !guided;
    setGuided(enable);
    setArmed(enable);
    try { localStorage.setItem("piecesaathi.voiceGuide", enable ? "on" : "off"); } catch { /* session still works */ }
    if (enable && state) void action("voice_help");
    if (!enable) {
      recorder.cancel();
      recordingRevision.current = null;
      audio.stop();
    }
  };
  useEffect(() => {
    const stopHidden = () => {
      if (document.hidden && guided) {
        setArmed(false);
        recorder.cancel();
        recordingRevision.current = null;
      }
    };
    document.addEventListener("visibilitychange", stopHidden);
    return () => document.removeEventListener("visibilitychange", stopHidden);
  }, [guided, recorder.cancel]);
  useEffect(() => {
    if (recorder.issue || audio.error || error) setArmed(false);
  }, [recorder.issue, audio.error, error]);
  useEffect(() => {
    if (!guided || !armed || !state || locked || audioActive || recorder.issue || audio.error || error) return;
    const timer = window.setTimeout(() => {
      if (!document.hidden) startListening();
    }, 250);
    return () => window.clearTimeout(timer);
  }, [guided, armed, state, locked, audioActive, recorder.issue, audio.error, error]);

  useEffect(() => {
    if (!guided || !("speechSynthesis" in window) || (!recorder.issue && !error)) return;
    const message = new SpeechSynthesisUtterance(say(lang, recorder.issue ? "blocked" : error ?? "unavailable"));
    message.lang = lang === "te" ? "te-IN" : "hi-IN";
    window.speechSynthesis.cancel();
    instruction.current = message;
    const release = () => { if (instruction.current === message) instruction.current = null; };
    message.onend = release;
    message.onerror = release;
    window.speechSynthesis.speak(message);
    return () => { window.speechSynthesis.cancel(); release(); };
  }, [guided, recorder.issue, error, lang]);

  const batch = state?.batch;
  useEffect(() => {
    if (!notifications || Notification.permission !== "granted") return;
    for (const item of reminders) {
      if (item.reminder.status !== "overdue") continue;
      const key = `piecesaathi.reminder.${item.id}.${item.payment_due}`;
      if (notified.current.has(key)) continue;
      try { if (localStorage.getItem(key)) continue; } catch { /* session deduplication applies */ }
      try {
        new Notification(l("paymentOverdue"), {
          tag: key,
          body: [item.contractor_name ?? `${l("batch")} #${item.number}`,
            l("reminderRecorded"), amount(item.reminder.balance)].join(" · "),
        });
        notified.current.add(key);
        try { localStorage.setItem(key, "1"); } catch { /* session deduplication applies */ }
      } catch { /* in-app reminder remains visible */ }
    }
  }, [notifications, reminders, lang]);

  const readback = state && <div className="ps-readback" aria-live="polite"><p>{state.reply[lang]}</p>
    <button type="button" onClick={replay} disabled={locked}>{l("replay")}</button>
    <details className="ps-fallback" lang="en"><summary>English readback</summary><p>{state.reply.en}</p></details>
  </div>;

  return <div className="ps-shell" lang={lang} translate="no">
    <header className="ps-top ps-work-top"><a className="ps-brand" href="/" lang="en"><span className="ps-brand-icon"><BundleIcon size={24} /></span>PieceSaathi</a>
      {state && <div className="ps-top-actions">
        <div className="ps-lang-switch" role="group" aria-label={l("language")}>
          {(["te", "hi"] as const).map(language => <button type="button" key={language} lang={language} aria-pressed={lang === language}
            disabled={locked} onClick={() => switchLanguage(language)}>{languages[language]}</button>)}
        </div>
        {state.batch ? <>
          <a className="ps-action" href={`/settlement-slip?batch=${encodeURIComponent(state.batch.id)}`}>{l("slip")}</a>
          <a className="ps-action ps-primary ps-share-work" href={`/settlement-slip?batch=${encodeURIComponent(state.batch.id)}&share=preview`}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M12 16V3m-4 4 4-4 4 4M5 12v8h14v-8" />
            </svg>{l("shareWork")}
          </a>
        </>
          : <button type="button" className="ps-action" disabled>{l("slip")}</button>}
      </div>}
    </header>
    <main className="ps-main" id="main-content">
      <section className="ps-intro">
        <div><h1>{l("title")}</h1><p>{l("subtitle")}</p></div>
        <div className="ps-actions">
          <span className="ps-offline"><i />{l("offline")}</span>
          <button type="button" className="ps-action ps-primary ps-voice-toggle" aria-pressed={guided}
            disabled={!guided && locked} onClick={toggleVoice}>
            <MicIcon size={22} /> {l(guided ? "exitVoice" : "guided")}
          </button>
        </div>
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
          <div className="ps-mic-stage"><button type="button" className={`ps-mic ps-mic-${status}`} disabled={blocked || busy || playingExample || (audioActive && recorder.phase === "idle")}
            onClick={mic} aria-label={l(status)}>{recorder.phase === "idle" ? <MicIcon size={38} /> : <StopIcon size={30} />}</button>
            <strong role="status" aria-live="polite">{l(status === "idle" ? "askByVoice" : status)}</strong></div>
          {guided && <div className="ps-guide-actions">
            <button type="button" disabled={locked || audioActive} onClick={replay}><PlayIcon size={16} /> {l("replay")}</button>
            {audioActive && <button type="button" onClick={audio.stop}><StopIcon size={16} /> {l("stopVoice")}</button>}
            {armed && <button type="button" onClick={() => {
              setArmed(false);
              recorder.cancel();
              recordingRevision.current = null;
            }}>{l("pauseVoice")}</button>}
            {!armed && <button type="button" disabled={locked || audioActive} onClick={mic}>{l("resumeVoice")}</button>}
          </div>}
          {!draft && state.guide === "summary" && <div className="ps-guide-actions">
            <button type="button" disabled={editLocked} onClick={() => void action("summary")}>{l("summary")}</button>
          </div>}
          {!draft && state.revision > 0 && readback}
          {recorder.issue && <p className="ps-voice-note" role="status">{l("blocked")}</p>}
          {emptyRecording && <p className="ps-voice-note" role="status">{l("emptyRecording")}</p>}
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
              {draft && state.batches.some(batch => batch.id !== state.batch?.id) && <p className="ps-caution">{l("finishBeforeSwitch")}</p>}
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
              {batch && <details key={`${batch.id}:${batch.payment_due}:${batch.contractor_name}`} className="ps-more-actions">
                <summary>{l("paymentDetails")}</summary>
                <form onSubmit={event => {
                  event.preventDefault();
                  const fields = new FormData(event.currentTarget);
                  void send((key, revision) => settlement.details(key, revision, String(fields.get("contractor") ?? ""), String(fields.get("due") ?? "") || null));
                }}>
                  <p><label>{l("contractorName")} <input name="contractor" maxLength={80} defaultValue={batch.contractor_name ?? ""} /></label></p>
                  <p><label>{l("paymentDate")} <input name="due" type="date" defaultValue={batch.payment_due ?? ""} /></label></p>
                  <button type="submit" className="ps-action" disabled={editLocked || state.dialog.role !== "worker"}>{l("saveDetails")}</button>
                  {"Notification" in window && !notifications && <button type="button" className="ps-action" onClick={() => {
                    void Notification.requestPermission().then(result => setNotifications(result === "granted"));
                  }}>{l("browserReminder")}</button>}
                </form>
              </details>}
              <div className="ps-actions">
                {(state.batch ? (state.dialog.role === "worker" ? workerTasks : otherTasks) : (["job"] as const)).map(task => <button type="button"
                  className="ps-action" key={task} disabled={editLocked} onClick={() => void action(task)}>{l(task)}</button>)}
                {state.summary.events.some(event => event.replaces && event.role === state.dialog.role) &&
                  <button className="ps-action" type="button" disabled={editLocked} onClick={() => void action("undo")}>{l("undoCorrection")}</button>}
                {state.batch && state.guide !== "summary" && <button type="button" className="ps-action" disabled={editLocked}
                  onClick={() => void action("summary")}>{l("summary")}</button>}
              </div>
            </details>
          </section>
          {reminders.length > 0 && <details className="ps-paper" open={reminders.some(item => item.reminder.status === "overdue")}>
            <summary>{l("paymentReminders")} ({reminders.length})
              {reminders.some(item => item.reminder.status === "overdue") && ` · ${l("paymentOverdue")}`}</summary>
            <button type="button" className="ps-action" disabled={locked} onClick={() => void action("reminders")}>{l("listenReminders")}</button>
            <ul className="ps-batch-list">{reminders.map(item => <li key={item.id}>
              <button type="button" className="ps-action" disabled={editLocked || item.id === state.batch?.id} onClick={() => void action("select", item.id)}>
                {l("batch")} #{item.number}{item.contractor_name && ` · ${item.contractor_name}`} · {item.payment_due && localDate(item.payment_due, lang)}
              </button>
              <p className={item.reminder.status === "overdue" ? "ps-caution" : "ps-source"}>
                {l(item.reminder.status === "overdue" ? "paymentOverdue" : item.reminder.status === "due_today" ? "paymentToday" : "paymentUpcoming")} · {l("reminderRecorded")} {amount(item.reminder.balance)}
                {item.accepted_balance != null && <> · {l("payableBalance")} {amount(item.accepted_balance)}</>}
                {!!item.disputed_work && <><br />{l("disputed")}: {amount(item.disputed_work)}</>}
                {!!item.disputed_deduction && <><br />{l("disputedStatus")} · {l("deduction")}: {amount(item.disputed_deduction)}</>}
              </p>
            </li>)}</ul>
          </details>}
          {state.batch || state.new_job_draft ? <>
            <RecordTotals summary={state.summary} lang={lang} draft={state.new_job_draft} />
            {state.batch && <EventHistory events={state.summary.events} lang={lang} />}
          </> : <p className="ps-empty">{l("empty")}</p>}
        </div>
      </div>}
      <footer className="ps-footer"><a className="ps-demo-link" href="/demo">{l("demo")}</a></footer>
    </main>
  </div>;
}
