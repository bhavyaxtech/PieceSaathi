import { useEffect, useRef, useState } from "react";
import type { EarningsPeriod, EarningsTotals, Lang, ReminderSchedule } from "../settlementApi";
import { readToken, saveToken, settlement, SettlementError, type Command, type Role, type SettlementState, type WorkflowStep } from "../settlementApi";
import { batchName, contractorName, say, useSettlementLanguage, workDescription } from "../settlementCopy";
import { useRecorder } from "../useRecorder";
import { useSettlementAudio } from "../useSettlementAudio";
import { BundleIcon, MicIcon, PlayIcon, StopIcon } from "./Icons";
import { EarningsDashboard } from "./EarningsDashboard";
import { WorkPaymentReminders } from "./WorkPaymentReminders";
import { amount, EventHistory, localDate, RecordTotals } from "./SettlementRecord";

const languages = { te: "తెలుగు", hi: "हिन्दी", en: "English" } as const;
const languageOrder = ["te", "hi", "en"] as const;
const voiceLocale = { te: "te-IN", hi: "hi-IN", en: "en-IN" };
const newContractorCommand = { te: "కొత్త కాంట్రాక్టర్", hi: "नया ठेकेदार", en: "new contractor" };
const skipCommand = { te: "వదిలేయండి", hi: "छोड़ें", en: "skip" };
const roles: Role[] = ["worker", "contractor", "register"];
const workerTasks = ["job", "handover", "review"] as const;
const otherTasks = ["assessment", "deduction"] as const;
const assessmentSources = { contractor: "guideContractor", register: "guideRegister" } as const;
const workflowSteps = {
  contractor: "identifyContractor", job: "assignmentStep", handover: "handoverStep", assessment: "acceptanceStep",
  deduction: "deductionStep", payment: "paymentStep", summary: "summaryStep", slip: "statementStep",
} as const satisfies Record<WorkflowStep, Parameters<typeof say>[1]>;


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
  const [earningsPeriod, setEarningsPeriod] = useState<EarningsPeriod>("all");
  const [earningsTotals, setEarningsTotals] = useState<EarningsTotals>();
  const [earningsUnavailable, setEarningsUnavailable] = useState(false);
  const [schedule, setSchedule] = useState<ReminderSchedule>();
  const [showCards, setShowCards] = useState(false);
  const [searchResults, setSearchResults] = useState<{ ids: string[]; balances: Record<string, number> } | null>(null);
  const [contractorFilter, setContractorFilter] = useState("");
  const [showContractors, setShowContractors] = useState(false);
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
      void settlement.reminderSchedule(token).then(items => { if (current) setSchedule(items); }).catch(() => undefined);
    };
    refresh();
    const timer = window.setInterval(refresh, 60_000);
    return () => { current = false; window.clearInterval(timer); };
  }, [token, revision]);

  useEffect(() => {
    if (!token || revision == null) return;
    let current = true;
    setEarningsUnavailable(false);
    settlement.earnings(token, earningsPeriod).then(totals => {
      if (current) setEarningsTotals(totals);
    }).catch(() => {
      if (current) setEarningsUnavailable(true);
    });
    return () => { current = false; };
  }, [token, revision, earningsPeriod]);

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
      if (next.reply.earnings) {
        setEarningsTotals(next.reply.earnings);
        setEarningsPeriod(next.reply.earnings.period);
      }
      if (next.reply.show_cards) setShowCards(true);
      if ("search_cards" in next.reply) {
        setContractorFilter("");
        setSearchResults(next.reply.search_cards ? {
          ids: next.reply.search_cards, balances: next.reply.search_balances ?? {},
        } : null);
      } else if (next.reply.show_cards || next.reply.contractor_scope) {
        setSearchResults(null);
      }
      if (next.reply.contractor_scope) {
        const scope = next.reply.contractor_scope;
        setShowContractors(true);
        setContractorFilter(scope === "all" ? "" : scope);
        if (scope !== "all") setShowCards(true);
      }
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
  const flow = state?.workflow;
  const editLocked = locked || !!draft;
  const mayOpenCard = !locked && (!draft || (!!state?.batch && flow?.paused));
  const progressStep = flow && (flow.active || flow.paused) ? workflowSteps[flow.current] : null;
  const canSkip = state?.dialog.ask === "due" || state?.dialog.ask === "description"
    || state?.dialog.ask === "contractor_name" && !state.dialog.registering_contractor;
  const status = busy || audio.pending ? "processing" : recorder.phase === "starting" ? "starting" : recorder.phase === "recording" ? "recording" : audio.speaking ? "speaking" : "idle";
  const action = async (command: Command, batch?: string) => {
    if (command === "workflow_pause" || command === "cancel") setArmed(false);
    if (guided && ["workflow_new", "workflow_next", "workflow_open", "workflow_step"].includes(command)) setArmed(true);
    const changed = await send((key, revision) => settlement.action(key, revision, command, batch));
    if (changed && (command === "new" || command === "new_work" || command === "workflow_new")) setFallback("");
    return changed;
  };
  const switchLanguage = (language: Lang) => {
    if (!locked && language !== lang) void send((key, revision) => settlement.switchLanguage(key, revision, language));
  };
  const inputTurn = (input: string | null) => send((key, revision) => settlement.turn(key, revision, input, guided));
  const playExample = async () => {
    if (!token || !state || locked) return;
    const revision = state.revision;
    if (instruction.current) window.speechSynthesis.cancel();
    setPlayingExample(true);
    try {
      await audio.play(() => settlement.exampleAudio(token, revision), true);
      await send((key, expected) => settlement.turn(key, expected, null, guided), revision);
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
      autoStop: guided && state.dialog.ask !== "contractor_spelling",
      pauseMs: state.dialog.capturing_name ? 1650 : undefined,
      maxMs: state.dialog.ask === "contractor_spelling" ? 28000 : undefined,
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
    if (!guided || !armed || !state || state.workflow.paused || state.workflow.current === "slip" || locked || audioActive || recorder.issue || audio.error || error) return;
    const timer = window.setTimeout(() => {
      if (!document.hidden) startListening();
    }, 250);
    return () => window.clearTimeout(timer);
  }, [guided, armed, state, locked, audioActive, recorder.issue, audio.error, error]);

  useEffect(() => {
    if (!guided || !("speechSynthesis" in window) || (!recorder.issue && !error)) return;
    const message = new SpeechSynthesisUtterance(say(lang, recorder.issue ? "blocked" : error ?? "unavailable"));
    message.lang = voiceLocale[lang];
    window.speechSynthesis.cancel();
    instruction.current = message;
    const release = () => { if (instruction.current === message) instruction.current = null; };
    message.onend = release;
    message.onerror = release;
    window.speechSynthesis.speak(message);
    return () => { window.speechSynthesis.cancel(); release(); };
  }, [guided, recorder.issue, error, lang]);

  const batch = state?.batch;
  const savedBatches = state?.batches ?? [];
  const contractors = state?.contractors ?? [];
  const selectedContractor = contractors.find(contractor => contractor.id === contractorFilter);
  const visibleBatches = searchResults
    ? searchResults.ids.flatMap(id => savedBatches.filter(card => card.id === id))
    : selectedContractor ? savedBatches.filter(card => card.contractor_id === selectedContractor.id) : savedBatches;
  useEffect(() => {
    if (!notifications || Notification.permission !== "granted") return;
    for (const item of schedule?.payments ?? []) {
      if (item.status !== "overdue") continue;
      const key = `piecesaathi.reminder.${item.id}.${item.payment_due}`;
      if (notified.current.has(key)) continue;
      try { if (localStorage.getItem(key)) continue; } catch { /* session deduplication applies */ }
      try {
        new Notification(l("paymentOverdue"), {
          tag: key,
          body: [batchName(item, lang) ?? `${l("batch")} #${item.number}`,
            l(item.basis === "accepted" ? "payableBalance" : "completedWorkBalance"), amount(item.balance)].join(" · "),
        });
        notified.current.add(key);
        try { localStorage.setItem(key, "1"); } catch { /* session deduplication applies */ }
      } catch { /* in-app reminder remains visible */ }
    }
  }, [notifications, schedule, lang]);

  const readback = state && <div className="ps-readback" aria-live="polite"><p>{state.reply[lang]}</p>
    <button type="button" onClick={replay} disabled={locked}>{l("replay")}</button>
  </div>;

  return <div className="ps-shell" lang={lang === "en" ? "en-IN" : lang} translate="no">
    <header className="ps-top ps-work-top"><a className="ps-brand" href="/" lang="en"><span className="ps-brand-icon"><BundleIcon size={24} /></span>PieceSaathi</a>
      {state && <div className="ps-top-actions">
        <div className="ps-lang-switch" role="group" aria-label={l("language")}>
          {languageOrder.map(language => <button type="button" key={language} lang={language} aria-pressed={lang === language}
            disabled={locked} onClick={() => switchLanguage(language)}>{languages[language]}</button>)}
        </div>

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
        {languageOrder.map(language => <button type="button" key={language} disabled={busy}
          onClick={() => void begin(language)} lang={language}>{languages[language]}</button>)}
      </section>}
      {state && <nav className="ps-home" aria-label={l("title")}>
        <div className="ps-home-balance"><span>{l("overallOutstanding")}</span><strong>{amount(state.outstanding_total)}</strong></div>
        <div className="ps-home-links">
          <button type="button" className="ps-action ps-primary" disabled={!mayOpenCard} onClick={() => void action("workflow_new")}>＋ {l("newWork")}</button>
          <button type="button" className="ps-action" aria-expanded={showCards} aria-controls="ps-saved-cards"
            onClick={() => { setShowCards(open => !open); setContractorFilter(""); setSearchResults(null); }}>{l("savedWork")}</button>
          <button type="button" className="ps-action" aria-expanded={showContractors} aria-controls="ps-contractors"
            onClick={() => setShowContractors(open => !open)}>{l("myContractors")}</button>
        </div>
      </nav>}
      {state && <EarningsDashboard lang={lang} period={earningsPeriod}
        totals={earningsTotals?.period === earningsPeriod ? earningsTotals : undefined} unavailable={earningsUnavailable}
        onPeriod={setEarningsPeriod} onListen={() => void action("earnings", earningsPeriod)} listenDisabled={locked} />}
      {state && <div className="ps-workspace">
        <section className="ps-voice" aria-labelledby="voice-step">
          <div className="ps-voice-top"><h2 id="voice-step">{l(progressStep ?? "voice")}</h2>
            {progressStep && flow && <span className="ps-role-tag">{l("step")} {Object.keys(workflowSteps).indexOf(flow.current) + 1}/8</span>}</div>
          {state.revision === 0 ? <p className="ps-guide-question">{l("readyToStart")}</p> : readback}
          {state.example && (draft || batch) && !flow?.paused &&
            <button type="button" className="ps-example" disabled={locked} onClick={() => void playExample()}>
              <span className="ps-example-play" aria-hidden="true"><PlayIcon size={16} /></span>
              <span><span>{l("example")}</span><strong>{state.example}</strong></span></button>}
          <div className="ps-mic-stage"><button type="button" className={`ps-mic ps-mic-${status}`} disabled={blocked || busy || playingExample || (audioActive && recorder.phase === "idle")}
            onClick={flow?.paused ? () => void action("workflow_next") : mic} aria-label={l(status === "idle" ? "askByVoice" : status)}>{recorder.phase === "idle" ? <MicIcon size={38} /> : <StopIcon size={30} />}</button>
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
          <div className="ps-guide-actions">
            {(batch || flow?.paused || flow?.active) && (!flow?.active || flow.current !== "slip") && <button type="button" disabled={locked || (!!draft && !flow?.active && !flow?.paused)}
              onClick={() => void action("workflow_next")}>{l(flow?.paused || !flow?.active ? "resumeWork" : "continueWork")}</button>}
            {flow?.active && flow.current !== "slip" && <button type="button" disabled={locked}
              onClick={() => void action("workflow_pause")}>{l("continueLater")}</button>}
            {flow?.active && draft && <button type="button" disabled={locked}
              onClick={() => void action("workflow_back")}>{l("previousQuestion")}</button>}
            {flow?.active && flow.current === "slip" && batch && <a className="ps-statement-link"
              href={`/settlement-slip?batch=${encodeURIComponent(batch.id)}`}>{l("openStatement")}</a>}
          </div>
          {flow?.active && state.dialog.ask === "source" && <div className="ps-guide-actions" role="group" aria-label={l("sourceLabel")}>
            {(["contractor", "register"] as const).map(source => <button key={source} type="button" disabled={locked}
              onClick={() => void inputTurn(source === "register" ? ({ en: "register", hi: "रजिस्टर", te: "రిజిస్టర్" })[lang] : ({ en: "contractor", hi: "ठेकेदार", te: "కాంట్రాక్టర్" })[lang])}>
              {l(assessmentSources[source])}</button>)}
          </div>}
          {flow?.active && (state.dialog.ask === "accepted" || state.dialog.ask === "source") && <div className="ps-guide-actions">
            <button type="button" disabled={locked} onClick={() => void inputTurn(({ en: "unknown", hi: "पता नहीं", te: "తెలియదు" })[lang])}>{l("noCountsYet")}</button>
          </div>}
          {recorder.issue && <p className="ps-voice-note" role="status">{l("blocked")}</p>}
          {emptyRecording && <p className="ps-voice-note" role="status">{l("emptyRecording")}</p>}
          {audio.error && <p className="ps-voice-note" role="status">{l("audioError")}</p>}
          {state.dialog.spelled_name && !flow?.paused && <>
            <p className="ps-transcript" aria-live="polite"><strong>{l("lettersSoFar")}</strong> {state.dialog.spelled_name}</p>
            <div className="ps-guide-actions">
              <button type="button" disabled={locked} onClick={() => void inputTurn("done")}>{l("finishSpelling")}</button>
              <button type="button" disabled={locked} onClick={() => void inputTurn("back")}>{l("eraseLetter")}</button>
              <button type="button" disabled={locked || state.dialog.spelled_name.endsWith(" ")}
                onClick={() => void inputTurn("space")}>{l("addSpace")}</button>
            </div>
          </>}
          {state.dialog.recognized_name && <p className="ps-transcript"><strong>{l("recognisedName")}</strong> {state.dialog.recognized_name}</p>}
          {state.dialog.capturing_name && !flow?.paused && <div className="ps-guide-actions">
            {state.dialog.ask !== "contractor_spelling" && <button type="button" disabled={locked}
              onClick={() => void action("spell_contractor")}>{l("spellName")}</button>}
            {(state.dialog.ask === "contractor_spelling" || state.dialog.confirming_contractor) && <button type="button" disabled={locked}
              onClick={() => void action("repeat_contractor")}>{l("repeatName")}</button>}
          </div>}
          {state.dialog.proposal_id && !flow?.paused && <div className="ps-confirm" role="group" aria-label={l("answer")}>
            {(["yes", "no"] as const).map(answer => <button type="button" key={answer} disabled={locked} onClick={() => void send((key, revision) =>
              settlement.confirm(key, revision, state.dialog.proposal_id!, answer))}>
              {l(answer === "yes" && state.dialog.confirming_contractor ? "confirmContractor" : answer)}</button>)}</div>}
          {!!state.dialog.contractor_options?.length && !state.dialog.proposal_id && state.dialog.ask === "contractor_choice" &&
            <div className="ps-guide-actions">
              {state.dialog.contractor_options.map((option, index) => <button type="button" key={option.id} disabled={locked}
                onClick={() => void inputTurn(String(index + 1))}>{option.label}</button>)}
              {draft === "job" && <button type="button" disabled={locked}
                onClick={() => void inputTurn(newContractorCommand[lang])}>{l("newContractor")}</button>}
            </div>}
          {state.dialog.confirming_contractor && <div className="ps-draft-actions">
            <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void action("edit_contractor_name")}>{l("editContractor")}</button>
            {state.dialog.existing_contractor_choice && <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void inputTurn(newContractorCommand[lang])}>{l("newContractor")}</button>}
          </div>}
          {!!state.dialog.payment_cards?.length && <div className="ps-guide-actions">
            {state.dialog.payment_cards.map(card => <button type="button" key={card.id} disabled={locked}
              onClick={() => void inputTurn(String(card.number))}>{l("batch")} #{card.number}</button>)}
          </div>}
          {draft === "job" && state.dialog.proposal_id && !state.dialog.confirming_contractor && <div className="ps-draft-actions">
            <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void action("edit_quantity")}>{l("editQuantity")}</button>
            <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void action("edit_rate")}>{l("editRate")}</button>
            {state.new_job_draft && <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void action("edit_contractor_name")}>{l("editContractor")}</button>}
          </div>}
          {draft && !state.dialog.proposal_id && <div className="ps-draft-actions">
            {canSkip && <button type="button" className="ps-voice-link" disabled={locked}
              onClick={() => void inputTurn(skipCommand[lang])}>{l("skipOptional")}</button>}
            <button type="button" className="ps-voice-link" disabled={locked} onClick={() => void action("cancel")}>{l("cancel")}</button>
          </div>}
          {state.heard && <p className="ps-transcript"><strong>{l("heard")}</strong> {state.heard}</p>}
          {state.dialog.ask === "payment" ? <form className="ps-fallback ps-payment-form" onSubmit={async event => {
            event.preventDefault();
            const submitted = fallback.trim();
            if (!locked && !flow?.paused && /^\d+$/.test(submitted) && await inputTurn(submitted)) setFallback("");
          }}>
            <label>{l("paymentAmount")}<input inputMode="numeric" pattern="[0-9]+" maxLength={5}
              value={fallback} onChange={event => setFallback(event.target.value)} required /></label>
            <button type="submit" disabled={locked || !!flow?.paused || !/^\d+$/.test(fallback.trim())}>{l("send")}</button>
          </form> : <details className="ps-fallback" open={state.dialog.capturing_name && !state.dialog.proposal_id && !flow?.paused ? true : undefined}>
            <summary>{l("type")}</summary><p>{l(state.dialog.ask === "contractor_spelling" ? "spellHint" : "hint")}</p>
            <form onSubmit={async event => {
              event.preventDefault();
              const submitted = fallback;
              if (!locked && !flow?.paused && submitted.trim() && await inputTurn(submitted.trim())) {
                setFallback(current => current === submitted ? "" : current);
              }
            }}>
              <input maxLength={300} aria-label={l("type")} value={fallback} onChange={event => setFallback(event.target.value)} />
              <button type="submit" disabled={locked || !!flow?.paused || !fallback.trim()}>{l("send")}</button>
            </form>
          </details>}
        </section>
        <div className="ps-register">
          {token && schedule && <WorkPaymentReminders token={token} lang={lang} schedule={schedule}
            openCard={id => void action("workflow_open", id)} openDisabled={!mayOpenCard} />}
          <section className="ps-paper ps-tools">
            <div className="ps-card-header">
              <div className="ps-tools-title">
                <h2>{batch ? `${l("batch")} #${batch.number}` : l("next")}</h2>
                {batch && <p>{batchName(batch, lang) ?? l("unnamedContractor")}</p>}
                {flow?.status && <span className={`ps-status ps-work-status-${flow.status}`}>{l(flow.status)}</span>}
                {workDescription(state.summary, lang) && <p>{workDescription(state.summary, lang)}</p>}
              </div>

            </div>
            <div id="ps-saved-cards" hidden={!showCards}>
              {draft && state.batches.some(batch => batch.id !== state.batch?.id) && <p className="ps-caution">{l("finishBeforeSwitch")}</p>}
              {searchResults && <button type="button" className="ps-action"
                onClick={() => setSearchResults(null)}>{l("clearSearch")}</button>}
              {searchResults && !visibleBatches.length && <p role="status">{l("noSearchCards")}</p>}
              {!searchResults && contractors.length > 0 && <label className="ps-contractor-filter">
                {l("filterContractor")}
                <select value={selectedContractor?.id ?? ""} onChange={event => setContractorFilter(event.target.value)}>
                  <option value="">{l("allContractors")}</option>
                  {contractors.map(contractor => <option key={contractor.id} value={contractor.id}>{contractorName(contractor, lang)}</option>)}
                </select>
              </label>}
              <ul className="ps-batch-list ps-saved-list" aria-label={l("jobList")}>{visibleBatches.map(card => <li key={card.id}>
                <button type="button" className="ps-action" aria-current={card.id === batch?.id ? "true" : undefined}
                  disabled={!mayOpenCard} onClick={() => void action("workflow_open", card.id)}>
                  <strong>{batchName(card, lang) ?? l("unnamedContractor")}</strong>
                  <small>{l("batch")} #{card.number} · {localDate(card.created_at, lang)}</small>
                  {searchResults?.balances[card.id] != null && <small>{l("completedWorkBalance")} {amount(searchResults.balances[card.id])}</small>}
                </button></li>)}</ul>
            </div>
            {flow && (batch || draft === "job") && <ol className="ps-progress" aria-label={l("workProgress")}>
              {(Object.keys(workflowSteps) as WorkflowStep[]).map((phase, index) => <li key={phase}>
                <button type="button" className="ps-progress-step" data-done={flow.done.includes(phase)}
                  aria-current={flow.current === phase ? "step" : undefined}
                  disabled={!mayOpenCard || !batch || phase === "contractor" || (!flow.done.includes(phase) && phase !== flow.current)}
                  onClick={() => void action("workflow_step", phase)}>
                  <span aria-hidden="true">{flow.done.includes(phase) ? "✓" : index + 1}</span>{l(workflowSteps[phase])}
                </button></li>)}
            </ol>}
            {batch && <div className="ps-actions">
              <button type="button" className="ps-action ps-primary" disabled={!mayOpenCard}
                onClick={() => { setFallback(""); void action("workflow_step", "payment"); }}>{l("payment")}</button>
              <a className="ps-action" href={`/settlement-slip?batch=${encodeURIComponent(batch.id)}`}>{l("openStatement")}</a>
            </div>}
            {batch && <details key={batch.id} className="ps-more-actions">
              <summary>{l("paymentDetails")}</summary>
              <form key={JSON.stringify([batch.contractor_name, batch.payment_due])} onSubmit={event => {
                event.preventDefault();
                const fields = new FormData(event.currentTarget);
                void send((key, revision) => settlement.details(key, revision, String(fields.get("contractor") ?? ""), String(fields.get("due") ?? "") || null));
              }}>
                <p><label>{l("contractorName")} <input name={batch.contractor_id ? undefined : "contractor"}
                  list={batch.contractor_id ? undefined : "ps-known-contractors"} maxLength={80} readOnly={!!batch.contractor_id}
                  defaultValue={(batch.contractor_id ? batchName(batch, lang) : batch.contractor_name) ?? ""} /></label></p>
                <datalist id="ps-known-contractors">
                  {contractors.map(contractor => <option key={contractor.id} value={contractor.name} />)}
                </datalist>
                <p><label>{l("paymentDate")} <input name="due" type="date" defaultValue={batch.payment_due ?? ""} /></label></p>
                <button type="submit" className="ps-action" disabled={editLocked || state.dialog.role !== "worker"}>{l("saveDetails")}</button>
                {"Notification" in window && !notifications && <button type="button" className="ps-action" onClick={() => {
                  void Notification.requestPermission().then(result => setNotifications(result === "granted"));
                }}>{l("browserReminder")}</button>}
              </form>
            </details>}
            {batch && <details className="ps-more-actions"><summary>{l("moreActions")}</summary>
              {state.batch && <div className="ps-roles" role="group" aria-label={l("sourceLabel")}>{roles.map(role => <button type="button" key={role}
                aria-pressed={state.dialog.role === role} disabled={editLocked} onClick={() => void action(role)}>{l(role)}</button>)}</div>}
              <div className="ps-actions">
                {(state.dialog.role === "worker" ? workerTasks : otherTasks).map(task => <button type="button"
                  className="ps-action" key={task} disabled={editLocked} onClick={() => void action(task)}>{l(task)}</button>)}
                {state.summary.events.some(event => event.replaces && event.role === state.dialog.role) &&
                  <button className="ps-action" type="button" disabled={editLocked} onClick={() => void action("undo")}>{l("undoCorrection")}</button>}
              </div>
            </details>}
          </section>
          <details id="ps-contractors" className="ps-paper ps-contractors" open={showContractors} onToggle={event => setShowContractors(event.currentTarget.open)}>
            <summary>{l("contractors")} ({contractors.length})</summary>
            {contractors.length ? <>
              <p className="ps-contractors-total">{l("overallOutstanding")} <strong>
                {amount(contractors.reduce((total, contractor) => total + contractor.outstanding, 0))}
              </strong></p>
              {contractors.some(contractor => contractor.incomplete > 0) && <small>{l("contractorIncomplete")}</small>}
              <ul className="ps-contractor-list">{contractors.map(contractor => <li key={contractor.id}>
                <button type="button" className="ps-action" disabled={editLocked}
                  aria-pressed={contractor.id === selectedContractor?.id}
                  onClick={() => void action("open_contractor", contractor.id)}>{contractorName(contractor, lang)}</button>
                <dl>
                  <div><dt>{l("contractorCards")}</dt><dd>{contractor.job_count}</dd></div>
                  <div><dt>{l("completedValue")}</dt><dd>{amount(contractor.completed)}</dd></div>
                  <div><dt>{l("received")}</dt><dd>{amount(contractor.received)}</dd></div>
                  <div><dt>{l("completedBalance")}</dt><dd>{amount(contractor.outstanding)}</dd></div>
                </dl>
                {contractor.id === selectedContractor?.id && <ul className="ps-batch-list">{visibleBatches.map(card => <li key={card.id}>
                  <button type="button" className="ps-action" disabled={!mayOpenCard}
                    onClick={() => void action("workflow_open", card.id)}>{l("batch")} #{card.number} · {localDate(card.created_at, lang)}</button>
                </li>)}</ul>}
              </li>)}</ul>
            </> : <p>{l("contractorEmpty")}</p>}
          </details>
          {state.batch || state.new_job_draft ? <>
            {state.batch && <section className="ps-paper ps-settlement-overview">
              <div className="ps-settlement-hero"><h2>{l("payableBalance")}</h2>
                <strong>{state.summary.payment_summary.balance == null ? l("unknown") : amount(state.summary.payment_summary.balance)}</strong></div>
              <dl className="ps-settlement-balances">
                <div className="ps-line-strong">
                  <dt>{l("completedWorkBalance")}</dt>
                  <dd>{state.summary.payment_summary.completed_balance == null ? l("unknown") : amount(state.summary.payment_summary.completed_balance)}</dd>
                </div>
              </dl>
              <button type="button" className="ps-action" disabled={editLocked} onClick={() => void action("workflow_step", "summary")}>{l("summary")}</button>
            </section>}
            <details className="ps-paper ps-account-details" open={!state.batch}>
              <summary>{l("workerSource")} · {l("assessment")}</summary>
              <RecordTotals summary={state.summary} lang={lang} draft={state.new_job_draft} />
            </details>
            {state.batch && !!state.summary.events.length && <details className="ps-paper ps-account-details">
              <summary>{l("history")}</summary><EventHistory events={state.summary.events} lang={lang} />
            </details>}
          </> : <p className="ps-empty">{l("empty")}</p>}
        </div>
      </div>}
      <footer className="ps-footer"><a className="ps-demo-link" href="/demo">{l("demo")}</a></footer>
    </main>
  </div>;
}
