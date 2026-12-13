import type { Lang } from "../settlementApi";
import { roleSource, say, type SettlementCopy } from "../settlementCopy";
import type { LedgerEvent, SettlementState, Summary } from "../settlementApi";

export function amount(value: number | null | undefined): string {
  return value == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 }).format(value / 100);
}

export function localDate(value: string, lang: Lang, time = false): string {
  return new Intl.DateTimeFormat(`${lang}-IN`, {
    dateStyle: "medium", ...(time ? { timeStyle: "short", hourCycle: "h23" } : {}), timeZone: "Asia/Kolkata",
  }).format(new Date(value));
}

export function RecordTotals({ summary: s, lang, draft }: {
  summary: Summary; lang: Lang; draft?: SettlementState["new_job_draft"];
}) {
  const p = s.payment_summary;
  const due = draft ? draft.due : s.terms.due;
  const count = (value: number | null | undefined) => value ?? say(lang, "unknown");
  const money = (value: number | null | undefined) => value == null ? say(lang, "unknown") : amount(value);
  const state = s.deduction_status === "disputed" ? "disputedStatus" : s.deduction_status;
  const check = s.count_check;
  const gapBreakdown = [
    { label: "pending", pieces: s.pending, value: p.pending },
    { label: "disputed", pieces: s.disputed, value: p.disputed_work },
    { label: "unclassifiedValue", pieces: s.unclassified, value: p.unclassified_value },
  ] as const;

  return <div className="ps-record-grid">
    <section className="ps-paper">
      <h2>{say(lang, "workerSource")}</h2>
      <dl>
        <div><dt>{say(lang, "terms")}</dt><dd>{count(draft ? draft.quantity ?? 0 : s.terms.quantity)}</dd></div>
        <div><dt>{say(lang, "rate")}</dt><dd>{money(draft ? draft.rate_paise ?? 0 : s.terms.rate_paise)}</dd></div>
        <div><dt>{say(lang, "due")}</dt><dd>{due ? localDate(due, lang) : say(lang, draft ? "dueNotSet" : "unknown")}</dd></div>
        <div><dt>{say(lang, "completedValue")}</dt><dd>{money(draft ? 0 : p.completed)}</dd></div>
        <div><dt>{say(lang, "completedPieces")}</dt><dd>{count(draft ? 0 : s.completed)}</dd></div>
        <div><dt>{say(lang, "delivered")}</dt><dd>{count(draft ? 0 : s.handover)}</dd></div>
        <div><dt>{say(lang, "received")}</dt><dd>{money(p.received)}</dd></div>
        <div><dt>{say(lang, "agreedDeductions")}</dt><dd>{money(p.deductions)}</dd></div>
        <div className="ps-line-strong">
          <dt>{say(lang, "completedBalance")}<small>{say(lang, draft ? "draftJobValues" : p.completed_balance == null ? "missingWorkerBalance" : "workerRecord")}</small></dt>
          <dd>{money(draft ? 0 : p.completed_balance)}</dd>
        </div>
        {!!p.worker_excess && <div><dt>{say(lang, "workerExcessPay")}</dt><dd>{money(p.worker_excess)}</dd></div>}
      </dl>
    </section>

    <section className="ps-paper">
      <h2>{say(lang, "assessment")}</h2>
      {s.assessment_role && <p className="ps-source">{say(lang, roleSource(s.assessment_role))}</p>}
      {s.accepted == null && <p>{say(lang, "missingContractorBalance")}</p>}
      <dl>
        {s.accepted != null && <>
          <div><dt>{say(lang, "accepted")}</dt><dd>{count(s.accepted)}</dd></div>
          <div><dt>{say(lang, "pending")}</dt><dd>{count(s.pending)}{p.pending != null && p.pending !== 0 && p.pending !== p.work_difference &&
            <small>{money(p.pending)}</small>}</dd></div>
          <div><dt>{say(lang, "disputed")}</dt><dd>{count(s.disputed)}{p.disputed_work != null && p.disputed_work !== 0 && p.disputed_work !== p.work_difference &&
            <small>{money(p.disputed_work)}</small>}</dd></div>
        </>}
        {(s.accepted != null || s.deduction_paise != null) && <div>
          <dt>{say(lang, "deduction")}{s.deduction_role && <small>{say(lang, roleSource(s.deduction_role))}</small>}</dt>
          <dd>{money(s.deduction_paise)}{s.deduction_paise != null && <small className={`ps-status ps-status-${state}`}>{say(lang, state)}</small>}</dd>
        </div>}
        {s.accepted != null && <>
          <div><dt>{say(lang, "acceptedValue")}</dt><dd>{money(p.accepted)}</dd></div>
          <div className="ps-line-strong"><dt>{say(lang, "payableBalance")}</dt><dd>{money(p.balance)}</dd></div>
        </>}
        {!!p.excess && <div><dt>{say(lang, "excessPay")}</dt><dd>{money(p.excess)}</dd></div>}
        {p.piece_difference != null && <div className="ps-line-strong ps-work-gap">
          <dt>{say(lang, "accountGap")}
            <small>{say(lang, "gapEquation")
              .replace("{handedOver}", String(count(s.handover)))
              .replace("{accepted}", String(count(s.accepted)))}</small>
            {!check && gapBreakdown.map(({ label, pieces, value }) => !!pieces && <small key={label}>
              {say(lang, label)}: {pieces}
              {value != null && s.terms.rate_paise != null && <> × {money(s.terms.rate_paise)} = {money(value)}</>}
            </small>)}
          </dt>
          <dd>{p.piece_difference}{p.work_difference != null && <> · {money(p.work_difference)}</>}</dd>
        </div>}
        {p.balance_difference != null && p.balance_difference !== p.work_difference &&
          <div><dt>{say(lang, "balanceDifference")}</dt><dd>{money(p.balance_difference)}</dd></div>}
        {!!s.unclassified && <div><dt>{say(lang, "unclassifiedValue")}</dt><dd>{s.unclassified}
          {p.unclassified_value != null && p.unclassified_value !== p.work_difference && <small>{money(p.unclassified_value)}</small>}</dd></div>}
      </dl>
      {s.accepted != null && p.piece_difference == null && <p>{say(lang, "comparisonIncomplete")}</p>}
      {check && <div className="ps-caution ps-count-check" role="status">
        <strong>{say(lang, "checkBothCounts")}</strong>
        <p>{say(lang, check.basis === "handover" ? "delivered" : "terms")}: {check.recorded} · {say(lang, "reportedCount")}: {check.reported}</p>
        {check.basis === "assignment" && <p>{say(lang, "handoverMissing")}</p>}
      </div>}
    </section>
  </div>;
}

const eventLabels: Record<string, SettlementCopy> = { job: "job", handover: "handover", assessment: "assessment", deduction: "deduction", review: "review", payment: "received", payment_check: "noPaymentYet" };
const fieldLabels: Record<string, SettlementCopy> = {
  quantity: "terms", rate_paise: "rate", due: "due", description: "job", delivered: "delivered", completed: "completedPieces", reason: "deductionReason", deduction_decision: "review",
  accepted: "accepted", pending: "pending", disputed: "disputed", deduction_paise: "deduction", payment_paise: "received", status: "review",
};

function valueText(event: LedgerEvent | undefined, key: string, lang: Lang) {
  const value = event?.data[key];
  if (value == null) return say(lang, "unknown");
  if (key === "description" && lang === "en") return event?.description_en ?? value;
  if (key.endsWith("_paise") && typeof value === "number") return amount(value);
  if (key === "due" && typeof value === "string") return localDate(value, lang);
  if (key === "status" || key === "deduction_decision") return say(lang, value === "disputed" ? "disputedStatus" : value === "agreed" ? "agreed" : "open");
  return value;
}

export function EventHistory({ events, lang }: { events: LedgerEvent[]; lang: Lang }) {
  return <section className="ps-paper ps-history">
    <h2>{say(lang, "history")}</h2>
    <ol>{[...events].reverse().map(event => {
      const prior = events.find(other => other.id === event.replaces);
      return <li key={event.id}>
        <div className="ps-event-title"><strong>{say(lang, eventLabels[event.kind])}</strong>{prior && <span className="ps-status">{say(lang, "corrected")}</span>}</div>
        <small>{localDate(event.created_at, lang, true)} · {say(lang, roleSource(event.role))}</small>
        <ul>{Object.entries(event.data).filter(([key, val]) => key in fieldLabels && (val != null || prior?.data[key] != null)).map(([key, val]) =>
          <li key={key}>{say(lang, fieldLabels[key])}: {prior && prior.data[key] !== val && <><del>{valueText(prior, key, lang)}</del> → </>}{valueText(event, key, lang)}</li>)}</ul>
      </li>;
    })}</ol>
  </section>;
}
