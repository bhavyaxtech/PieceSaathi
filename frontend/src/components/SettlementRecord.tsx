import type { Lang } from "../i18n";
import { roleSource, say, type SettlementCopy } from "../settlementCopy";
import type { LedgerEvent, Summary } from "../settlementApi";

export function amount(value: number | null | undefined): string {
  return value == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value / 100);
}

export function localDate(value: string, lang: Lang, time = false): string {
  return new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : "te-IN", {
    dateStyle: "medium", ...(time ? { timeStyle: "short" } : {}), timeZone: "Asia/Kolkata",
  }).format(new Date(value));
}

export function Caption({ lang, label }: { lang: Lang; label: SettlementCopy }) {
  return <><span lang={lang}>{say(lang, label)}</span><small lang="en">{say("en", label)}</small></>;
}

export function RecordTotals({ summary: s, lang }: { summary: Summary; lang: Lang }) {
  const count = (value: number | null | undefined) => value ?? "—";
  const state = s.deduction_status === "disputed" ? "disputedStatus" : s.deduction_status;
  return <>
    <div className="ps-record-grid">
      <section className="ps-paper">
        <h2><Caption lang={lang} label="workerSource" /></h2>
        <dl>
          <div><dt><Caption lang={lang} label="terms" /></dt><dd>{count(s.terms.quantity)}</dd></div>
          <div><dt><Caption lang={lang} label="rate" /></dt><dd>{amount(s.terms.rate_paise)}</dd></div>
          <div><dt><Caption lang={lang} label="due" /></dt><dd>{s.terms.due ? localDate(s.terms.due, lang) : "—"}</dd></div>
          <div><dt><Caption lang={lang} label="expected" /></dt><dd>{amount(s.expected_paise)}</dd></div>
          <div><dt><Caption lang={lang} label="delivered" /></dt><dd>{count(s.handover)}</dd></div>
          <div className="ps-line-strong"><dt><Caption lang={lang} label="received" /></dt><dd>{amount(s.received_paise)}</dd></div>
        </dl>
      </section>
      <section className="ps-paper">
        <h2><Caption lang={lang} label="assessment" /></h2>
        {s.assessment_role && <p className="ps-source"><Caption lang={lang} label={roleSource(s.assessment_role)} /></p>}
        <dl>
          <div><dt><Caption lang={lang} label="accepted" /></dt><dd>{count(s.accepted)} <small>{amount(s.accepted_paise)}</small></dd></div>
          <div><dt><Caption lang={lang} label="pending" /></dt><dd>{count(s.pending)} <small>{amount(s.pending_paise)}</small></dd></div>
          <div><dt><Caption lang={lang} label="disputed" /></dt><dd>{count(s.disputed)} <small>{amount(s.disputed_paise)}</small></dd></div>
          <div><dt><Caption lang={lang} label="deduction" />{s.deduction_role && <small>{say(lang, roleSource(s.deduction_role))}</small>}</dt><dd>{amount(s.deduction_paise)}{s.deduction_paise != null && <small className={`ps-status ps-status-${state}`}>{say(lang, state)}</small>}</dd></div>
          <div className="ps-line-strong"><dt><Caption lang={lang} label="contractorNet" /></dt><dd>{amount(s.contractor_net_paise)}</dd></div>
        </dl>
      </section>
    </div>
    {s.count_conflict && <p className="ps-caution" role="status">{say(lang, "countConflict")}</p>}
    {!!s.unclassified && <p className="ps-caution" role="status">{say(lang, "unclassified")}: {s.unclassified}</p>}
  </>;
}

const eventLabels: Record<string, SettlementCopy> = { job: "job", handover: "handover", assessment: "assessment", deduction: "deduction", review: "review", payment: "received" };
const fieldLabels: Record<string, SettlementCopy> = {
  quantity: "terms", rate_paise: "rate", due: "due", description: "job", delivered: "delivered",
  accepted: "accepted", pending: "pending", disputed: "disputed", deduction_paise: "deduction", payment_paise: "received", status: "review",
};

function valueText(value: string | number | null | undefined, key: string, lang: Lang) {
  if (value == null) return say(lang, "unknown");
  if (key.endsWith("_paise") && typeof value === "number") return amount(value);
  if (key === "due" && typeof value === "string") return localDate(value, lang);
  if (key === "status") return say(lang, value === "disputed" ? "disputedStatus" : value === "agreed" ? "agreed" : "open");
  return value;
}

export function EventHistory({ events, lang }: { events: LedgerEvent[]; lang: Lang }) {
  return <section className="ps-paper ps-history">
    <h2><Caption lang={lang} label="history" /></h2>
    <ol>{[...events].reverse().map(event => {
      const prior = events.find(other => other.id === event.replaces);
      return <li key={event.id}>
        <div className="ps-event-title"><strong>{say(lang, eventLabels[event.kind])}</strong>{prior && <span className="ps-status">{say(lang, "corrected")}</span>}</div>
        <small>{localDate(event.created_at, lang, true)} · {say(lang, roleSource(event.role))}</small>
        <ul>{Object.entries(event.data).filter(([key, val]) => key in fieldLabels && (val != null || prior?.data[key] != null)).map(([key, val]) =>
          <li key={key}>{say(lang, fieldLabels[key])}: {prior && prior.data[key] !== val && <><del>{valueText(prior.data[key], key, lang)}</del> → </>}{valueText(val, key, lang)}</li>)}</ul>
      </li>;
    })}</ol>
  </section>;
}
