import { useEffect, useRef, useState } from "react";
import { readToken, settlement, type Slip } from "../settlementApi";
import { batchName, roleSource, say, useSettlementLanguage, workDescription } from "../settlementCopy";
import { useSettlementAudio } from "../useSettlementAudio";
import { statementPdf } from "../statementPdf";
import { BundleIcon } from "./Icons";
import { amount, EventHistory, localDate, RecordTotals } from "./SettlementRecord";

export function SettlementSlip() {
  const [token] = useState(readToken);
  const [batch] = useState(() => new URLSearchParams(window.location.search).get("batch") ?? undefined);
  const [slip, setSlip] = useState<Slip | null>(null);
  const [entry] = useState(() => new URLSearchParams(window.location.search).get("share"));
  const [previewOpen, setPreviewOpen] = useState(!!entry);
  const [shareStatus, setShareStatus] = useState<"statementUpdated" | "unavailable" | null>(null);
  const [exporting, setExporting] = useState(false);
  const preview = useRef<HTMLTextAreaElement>(null);
  const entryStarted = useRef(false);
  const [copied, setCopied] = useState(false);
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
  const payment = slip?.summary.payment_summary;
  const contractor = slip && batchName(slip.batch, lang);
  const description = slip && workDescription(slip.summary, lang);
  const check = slip?.summary.count_check;
  const cash = (value: number | null | undefined) => value == null ? say(lang, "unknown") : amount(value);
  const originalHandover = slip?.summary.events.find(event => event.kind === "handover" && !event.replaces);
  const statement = slip && payment && [
    say(lang, "statementTitle"),
    `${say(lang, "batch")} #${slip.batch.number}`,
    `${say(lang, "contractorName")}: ${contractor ?? say(lang, "unknown")}`,
    ...(description ? [`${say(lang, "job")}: ${description}`] : []),
    `${say(lang, "terms")}: ${slip.summary.terms.quantity ?? say(lang, "unknown")}`,
    `${say(lang, "rate")}: ${slip.summary.terms.rate_paise == null ? say(lang, "unknown") : amount(slip.summary.terms.rate_paise)}`,
    `${say(lang, "handoverRecorded")}: ${originalHandover ? localDate(originalHandover.created_at, lang) : say(lang, "unknown")}`,
    `${say(lang, "due")}: ${slip.summary.terms.due ? localDate(slip.summary.terms.due, lang) : say(lang, "unknown")}`,
    ...(slip.batch.payment_due ? [`${say(lang, "paymentDate")}: ${localDate(slip.batch.payment_due, lang)}`] : []),
    ...slip.summary.events.filter(event => event.kind === "payment" && !slip.summary.events.some(next => next.replaces === event.id))
      .map(event => `${say(lang, "received")} · ${localDate(event.created_at, lang)}: ${amount(Number(event.data.payment_paise))}`),
    `${say(lang, "workerSource")}`,
    `${say(lang, "completedPieces")}: ${slip.summary.completed ?? say(lang, "unknown")}`,
    `${say(lang, "delivered")}: ${slip.summary.handover ?? say(lang, "unknown")}`,
    `${say(lang, "completedValue")}: ${cash(payment.completed)}`,
    `${say(lang, "received")}: ${cash(payment.received)}`,
    `${say(lang, "agreedDeductions")}: ${cash(payment.deductions)}`,
    `${say(lang, "completedBalance")}: ${cash(payment.completed_balance)}`,
    ...(payment.worker_excess ? [`${say(lang, "workerExcessPay")}: ${cash(payment.worker_excess)}`] : []),
    "",
    `${say(lang, "assessment")}${slip.summary.assessment_role ? " · " + say(lang, roleSource(slip.summary.assessment_role)) : ""}`,
    ...(slip.summary.accepted == null ? [say(lang, "missingContractorBalance")] : [
      `${say(lang, "accepted")}: ${slip.summary.accepted} · ${cash(payment.accepted)}`,
      `${say(lang, "payableBalance")}: ${cash(payment.balance)}`,
    ]),
    ...(payment.piece_difference == null ? [] : [`${say(lang, "accountGap")}: ${payment.piece_difference} · ${cash(payment.work_difference)}`]),
    ...(slip.summary.pending == null ? [] : [`${say(lang, "pending")}: ${slip.summary.pending} · ${cash(payment.pending)}`]),
    ...(slip.summary.disputed == null ? [] : [`${say(lang, "disputed")}: ${slip.summary.disputed} · ${cash(payment.disputed_work)}`]),
    ...(slip.summary.deduction_reason ? [`${say(lang, "deductionReason")}: ${slip.summary.deduction_reason}`] : []),
    ...(payment.disputed_deduction == null ? [] : [`${say(lang, "disputedStatus")} · ${say(lang, "deduction")}: ${cash(payment.disputed_deduction)}`]),
    ...(slip.summary.unclassified ? [`${say(lang, "unclassifiedValue")}: ${slip.summary.unclassified} · ${cash(payment.unclassified_value)}`] : []),
    ...(check ? [`${say(lang, "checkBothCounts")}: ${check.recorded} · ${say(lang, "reportedCount")}: ${check.reported}`] : []),
    ...(payment.excess ? [`${say(lang, "excessPay")}: ${cash(payment.excess)}`] : []),
    say(lang, "slipNote"),
  ].join("\n");
  const whatsApp = statement ? `https://wa.me/?text=${encodeURIComponent(statement)}` : undefined;
  const ensureFresh = async () => {
    if (!token || !slip) return false;
    const current = await settlement.slip(token, slip.batch.id);
    if (current.revision === slip.revision) return true;
    setSlip(current);
    setShareStatus("statementUpdated");
    return false;
  };
  const exportStatement = async (kind: "whatsapp" | "native" | "pdf" | "copy") => {
    if (!statement || !slip || exporting) return;
    setExporting(true);
    setShareStatus(null);
    try {
      if (!await ensureFresh()) return;
      if (kind === "whatsapp" && whatsApp) window.location.assign(whatsApp);
      if (kind === "native") {
        try { await navigator.share({ title: say(lang, "statementTitle"), text: statement }); }
        catch (err) {
          if ((err as DOMException).name !== "AbortError" && whatsApp) window.location.assign(whatsApp);
        }
      }
      if (kind === "copy") {
        try {
          if (!navigator.clipboard) throw new Error("Clipboard API unavailable");
          await navigator.clipboard.writeText(statement);
        } catch {
          const field = preview.current;
          field?.focus();
          field?.select();
          if (!field || !document.execCommand("copy")) throw new Error("Copy unavailable");
        }
        setCopied(true);
      }
      if (kind === "pdf") {
        const url = URL.createObjectURL(await statementPdf(statement, lang));
        const download = document.createElement("a");
        download.href = url;
        download.download = `PieceSaathi-${slip.batch.number}-${lang}.pdf`;
        download.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
      }
    } catch {
      if (kind === "copy") preview.current?.select();
      setShareStatus("unavailable");
    } finally { setExporting(false); }
  };
  useEffect(() => {
    if (!token || !slip || entryStarted.current || (entry !== "share" && entry !== "listen")) return;
    entryStarted.current = true;
    void audio.play(() => settlement.audio(token, slip.revision, slip.batch.id));
  }, [token, slip, entry, audio.play]);
  return <div className="ps-shell ps-slip" lang={lang === "en" ? "en-IN" : lang} translate="no">
    <header className="ps-top ps-no-print"><a className="ps-brand" href="/" lang="en"><span className="ps-brand-icon"><BundleIcon size={24} /></span>PieceSaathi</a>
      <a className="ps-demo-link" href="/">{say(lang, "back")}</a></header>
    <main className="ps-main ps-slip-main">
      {!slip && <p role={failed ? "alert" : "status"}>{say(lang, failed ? "unavailable" : "load")}</p>}
      {slip && <>
        <section className="ps-intro"><div><h1>{say(lang, "slip")}</h1>
          <p>{say(lang, "batch")} #{slip.batch.number}{description && ` · ${description}`}</p>
          {contractor && <p>{say(lang, "contractorName")}: {contractor}</p>}
          <p><time dateTime={slip.generated_at}>{localDate(slip.generated_at, lang, true)}</time></p></div>
          <div className="ps-actions ps-no-print">
            <button type="button" className="ps-action" disabled={audio.speaking}
              onClick={() => {
                if (token) void audio.play(() => settlement.audio(token, slip.revision, slip.batch.id));
              }}>
              {say(lang, audio.speaking ? "speaking" : "replay")}</button>
            <button type="button" className="ps-action ps-primary" onClick={() => { void document.fonts.ready.then(() => window.print(), () => window.print()); }}>
              {say(lang, "print")}</button></div></section>
        {statement && <details className="ps-paper ps-no-print" open={previewOpen}
          onToggle={event => setPreviewOpen(event.currentTarget.open)}>
          <summary>{say(lang, "sharePreview")}</summary>
          {shareStatus && <p className="ps-caution" role="status">{say(lang, shareStatus)}</p>}
          <div className="ps-actions">
            <a className="ps-action ps-primary" href={whatsApp} onClick={event => {
              event.preventDefault();
              void exportStatement("whatsapp");
            }}>{say(lang, "whatsApp")}</a>
            {typeof navigator.share === "function" && <button type="button" className="ps-action" disabled={exporting}
              onClick={() => void exportStatement("native")}>{say(lang, "nativeShare")}</button>}
            <button type="button" className="ps-action" disabled={exporting}
              onClick={() => void exportStatement("pdf")}>{say(lang, "downloadStatement")}</button>
            <button type="button" className="ps-action" disabled={exporting}
              onClick={() => void exportStatement("copy")}>{say(lang, copied ? "statementCopied" : "copyStatement")}</button>
          </div>
          <textarea ref={preview} readOnly rows={9} className="ps-statement-text" value={statement}
            aria-label={say(lang, "sharePreview")} />
        </details>}
        {audio.error && <p className="ps-caution ps-no-print" role="alert">{say(lang, "audioError")}</p>}
        <RecordTotals summary={slip.summary} lang={lang} />
        <details className="ps-no-print">
          <summary>{say(lang, "summary")}</summary>
          <p>{slip.readback[lang]}</p>
        </details>
        {lang !== "en" && <details className="ps-no-print" lang="en">
          <summary>English readback</summary>
          <p>{slip.readback.en}</p>
        </details>}
        <EventHistory events={slip.summary.events} lang={lang} />
        <p className="ps-slip-note">{say(lang, "slipNote")}</p>
      </>}
    </main>
  </div>;
}
