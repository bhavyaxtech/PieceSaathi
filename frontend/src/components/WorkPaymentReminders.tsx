import { useState } from "react";
import { settlement, type Lang, type ReminderSchedule } from "../settlementApi";
import { batchName, say } from "../settlementCopy";
import { amount, localDate } from "./SettlementRecord";

export function WorkPaymentReminders({ token, lang, schedule, openCard, openDisabled }: {
  token: string; lang: Lang; schedule: ReminderSchedule; openCard: (id: string) => void; openDisabled: boolean;
}) {
  const [preview, setPreview] = useState<{ id: string; text: string; lang: Lang }>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<"unavailable" | "reminderUpdated">();
  const currentPreview = preview?.lang === lang ? preview : undefined;
  const l = (key: Parameters<typeof say>[1]) => say(lang, key);

  async function prepare(id: string, confirmed = false) {
    setBusy(true);
    setNotice(undefined);
    try {
      const { text } = await settlement.paymentReminderMessage(token, id);
      if (confirmed && currentPreview?.id === id && currentPreview.text === text) {
        window.location.assign(`https://wa.me/?text=${encodeURIComponent(text)}`);
      } else {
        if (confirmed) setNotice("reminderUpdated");
        setPreview({ id, text, lang });
      }
    } catch {
      setNotice("unavailable");
      setPreview(undefined);
    } finally {
      setBusy(false);
    }
  }

  return <div className="ps-reminder-grid">
    <section className="ps-paper ps-reminder-panel">
      <h2>{l("upcomingWork")}</h2>
      {schedule.work.length ? <ul>{schedule.work.map(card => <li key={card.id}>
        <button className="ps-action" type="button" disabled={openDisabled} onClick={() => openCard(card.id)}>
          {batchName(card, lang) ?? l("unnamedContractor")} · {l("batch")} #{card.number}
        </button>
        <small>{l("workDeadline")} {localDate(card.work_due, lang)}</small>
        <small>{l("piecesToHandOver")} {card.remaining_pieces}</small>
      </li>)}</ul> : <p>{l("noUpcomingWork")}</p>}
    </section>
    <section className="ps-paper ps-reminder-panel">
      <h2>{l("pendingPayments")}</h2>
      {schedule.payments.length ? <ul>{schedule.payments.map(card => <li key={card.id}>
        <button className="ps-action" type="button" disabled={openDisabled} onClick={() => openCard(card.id)}>
          {batchName(card, lang) ?? l("unnamedContractor")} · {l("batch")} #{card.number}
        </button>
        <strong>{amount(card.balance)}</strong>
        {card.basis === "worker" && <small>{l("unconfirmedPaymentBasis")}</small>}
        <small className={card.status === "overdue" ? "ps-reminder-overdue" : undefined}>
          {card.payment_due
            ? <>{l(card.status === "overdue" ? "paymentOverdue" : card.status === "due_today" ? "paymentToday" : "paymentDate")} · {localDate(card.payment_due, lang)}</>
            : l("paymentDateMissing")}
        </small>
        {card.contractor_name && <button className="ps-action" type="button" disabled={busy}
          onClick={() => void prepare(card.id)}>{l("previewReminder")}</button>}
      </li>)}</ul> : <p>{l("noPendingPayments")}</p>}
      {notice && <p role="status">{l(notice)}</p>}
      {currentPreview && <div className="ps-reminder-preview" role="group" aria-label={l("reminderPreview")}>
        <p>{currentPreview.text}</p>
        <div className="ps-actions">
          <button className="ps-action ps-primary" type="button" disabled={busy}
            onClick={() => void prepare(currentPreview.id, true)}>{l("confirmReminderShare")}</button>
          <button className="ps-action" type="button" disabled={busy}
            onClick={() => { setPreview(undefined); setNotice(undefined); }}>{l("cancel")}</button>
        </div>
      </div>}
    </section>
  </div>;
}
