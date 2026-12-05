import { useEffect, useState } from "react";
import { readToken, settlement, type Slip } from "../settlementApi";
import { say, useSettlementLanguage } from "../settlementCopy";
import { useSettlementAudio } from "../useSettlementAudio";
import { BundleIcon } from "./Icons";
import { amount, EventHistory, localDate, RecordTotals } from "./SettlementRecord";

export function SettlementSlip() {
  const [token] = useState(readToken);
  const [batch] = useState(() => new URLSearchParams(window.location.search).get("batch") ?? undefined);
  const [slip, setSlip] = useState<Slip | null>(null);
  const [failed, setFailed] = useState(!token);
  const audio = useSettlementAudio();
  const lang = useSettlementLanguage(slip?.lang, "slip");
  useEffect(() => {
    if (!token) return;
    let current = true;
    settlement.slip(token, batch).then(result => { if (current) setSlip(result); })
      .catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [token, batch]);
  const summary = slip?.summary;
  const check = summary?.count_check;
  const difference = check?.basis === "handover" ? check.recorded - check.reported : summary?.unclassified ?? 0;
  return <div className="ps-shell ps-slip" lang={lang} translate="no">
    <header className="ps-top ps-no-print"><a className="ps-brand" href="/" lang="en"><span className="ps-brand-icon"><BundleIcon size={24} /></span>PieceSaathi</a>
      <a className="ps-demo-link" href="/">{say(lang, "back")}</a></header>
    <main className="ps-main ps-slip-main">
      {!slip && <p role={failed ? "alert" : "status"}>{say(lang, failed ? "unavailable" : "load")}</p>}
      {slip && <>
        <section className="ps-intro"><div><h1>{say(lang, "slip")}</h1>
          <p>{say(lang, "batch")} #{slip.batch.number}{slip.summary.terms.description && ` · ${slip.summary.terms.description}`}</p>
          <p><time dateTime={slip.generated_at}>{localDate(slip.generated_at, lang, true)}</time></p></div>
          <div className="ps-actions ps-no-print">
            <button type="button" className="ps-action" onClick={() => token && void audio.play(() => settlement.audio(token, slip.revision, slip.batch.id))}>{say(lang, audio.speaking ? "speaking" : "replay")}</button>
            <button type="button" className="ps-action ps-primary" onClick={() => { void document.fonts.ready.then(() => window.print(), () => window.print()); }}>
              {say(lang, "print")}</button></div></section>
        {audio.error && <p className="ps-caution ps-no-print" role="alert">{say(lang, "audioError")}</p>}
        {summary && (summary.handover != null || summary.accepted != null) && <section className="ps-paper ps-slip-overview">
          <h2>{say(lang, "slipOverview")}</h2>
          <dl>
            <div><dt>{say(lang, "delivered")}</dt><dd>{summary.handover ?? say(lang, "unknown")}</dd></div>
            <div><dt>{say(lang, "accepted")}</dt><dd>{summary.accepted ?? say(lang, "unknown")}
              {summary.accepted_paise != null && <small>{amount(summary.accepted_paise)}</small>}</dd></div>
            <div><dt>{say(lang, "pending")}</dt><dd>{summary.pending ?? say(lang, "unknown")}
              {summary.pending_paise != null && <small>{amount(summary.pending_paise)}</small>}</dd></div>
          </dl>
          {difference !== 0 && <p className="ps-caution"><strong>{say(lang, difference > 0 ? "countShort" : "countOver")}: {Math.abs(difference)}</strong></p>}
        </section>}
        <RecordTotals summary={slip.summary} lang={lang} />
        <EventHistory events={slip.summary.events} lang={lang} />
        <p className="ps-slip-note">{say(lang, "slipNote")}</p>
      </>}
    </main>
  </div>;
}
