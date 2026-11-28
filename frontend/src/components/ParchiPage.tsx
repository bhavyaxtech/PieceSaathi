import { useEffect, useState } from "react";
import { api, type Parchi } from "../api";
import { amendDayLocal, dayInfo, gapLabelLocal, rowSign, rowTitle, rupees, signedRupees } from "../format";
import { t, type CopyKey, type Lang } from "../i18n";

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
}

function printWhenReady() {
  const fonts = document.fonts?.ready;
  if (fonts) fonts.then(() => window.print(), () => window.print());
  else window.print();
}

function WhatChanged({ parchi, lang }: { parchi: Parchi; lang: Lang }) {
  const added = parchi.rows.filter((r) => r.source !== "seed");
  const items: { local: string; en: string }[] = [];
  for (const r of added) {
    const d = dayInfo(r.day, lang);
    const title = rowTitle(r, lang);
    const amt = rupees(r.amount_paise);
    items.push(t(lang, "parchi.added", { day: d.local, title: title.local, amt }, { day: d.en, title: title.en, amt }));
  }
  for (const a of parchi.amendments) {
    const row = parchi.rows.find((r) => r.id === a.row_id);
    const en = row ? dayInfo(row.day, lang).en : a.day_hi;
    const old = rupees(a.old_paise);
    const next = rupees(a.new_paise);
    items.push(t(lang, "parchi.corrected", { day: amendDayLocal(a, lang), old, new: next }, { day: en, old, new: next }));
  }
  const heading = t(lang, "parchi.changed");
  const balance = t(lang, "parchi.balance", { c: rupees(parchi.contractor_balance_paise), m: rupees(parchi.my_balance_paise) });
  const nothing = t(lang, "parchi.nothing");
  return (
    <section className="pc-card">
      <h2>
        <span className="hi">{heading.local}</span>
        <span className="en">{heading.en}</span>
      </h2>
      {items.length === 0 ? (
        <p>
          <span className="hi">{nothing.local}</span>
          <span className="en">{nothing.en}</span>
        </p>
      ) : (
        <ul>
          {items.map((it, i) => (
            <li key={i}>
              <span className="hi">{it.local}</span>
              <span className="en">{it.en}</span>
            </li>
          ))}
          <li>
            <span className="hi">{balance.local}</span>
            <span className="en">{balance.en}</span>
          </li>
        </ul>
      )}
    </section>
  );
}

export function ParchiPage({ session }: { session: string }) {
  const [parchi, setParchi] = useState<Parchi | null>(null);
  const [error, setError] = useState<string | null>(null);
  const lang: Lang = parchi?.lang ?? "hi";

  useEffect(() => {
    document.title = "Hisaab Parchi · PieceSaathi";
    api()
      .then((a) => a.parchi(session))
      .then(setParchi, (err: unknown) => setError(err instanceof Error ? err.message : "Request failed"));
  }, [session]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const back = session === "demo" ? "/demo" : `/demo?session=${encodeURIComponent(session)}`;
  const tx = (key: CopyKey) => t(lang, key);
  const pair = (key: CopyKey) => (
    <>
      <span className="hi">{tx(key).local}</span>
      <span className="en">{tx(key).en}</span>
    </>
  );

  return (
    <div className="parchi-page">
      <nav className="parchi-tools no-print">
        <a className="btn btn-ghost btn-sm" href={back}>
          {pair("parchi.back")}
        </a>
        <button type="button" className="btn btn-primary" onClick={printWhenReady} disabled={!parchi}>
          {pair("parchi.print")}
        </button>
      </nav>

      {error && (
        <p className="alert alert-wide" role="alert">
          <span className="en">Couldn't load the parchi: {error}</span>
        </p>
      )}
      {!parchi && !error && <p className="loading">{`${tx("parchi.loading").local} · ${tx("parchi.loading").en}`}</p>}

      {parchi && (
        <article className="parchi">
          <header className="pc-head">
            <div>
              <h1>
                {pair("parchi.title")}
              </h1>
              <p className="pc-meta">
                <span className="hi">{tx("parchi.meta").local}</span>
                <span className="en">{t(lang, "parchi.meta", {}, { date: formatDate(parchi.generated_at) }).en}</span>
              </p>
            </div>
            <div className="pc-stamp" aria-label="Payment not confirmed">
              {pair("parchi.stamp")}
            </div>
          </header>

          <table className="pc-table">
            <thead>
              <tr>
                <th>
                  {pair("parchi.th.day")}
                </th>
                <th>
                  {pair("parchi.th.entry")}
                </th>
                <th className="r">
                  {pair("parchi.th.amount")}
                </th>
              </tr>
            </thead>
            <tbody>
              {parchi.rows.map((r) => {
                const d = dayInfo(r.day, lang);
                const title = rowTitle(r, lang);
                return (
                  <tr key={r.id} className={r.only_mine ? "pc-only-mine" : r.amended ? "pc-amended" : ""}>
                    <td>
                      <span className="hi">{d.local}</span>
                      <span className="en">{d.en}</span>
                    </td>
                    <td>
                      <span className="hi">{title.local}</span>
                      <span className="en">
                        {title.en}
                        {r.only_mine ? tx("parchi.onlyMine").en : ""}
                        {r.amended ? tx("parchi.corrected.tag").en : ""}
                      </span>
                    </td>
                    <td className="r num">
                      {r.amended && <s>{rupees(r.amended.old_paise)}</s>} {rowSign(r) > 0 ? "+" : "−"}
                      {rupees(r.amount_paise)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          {parchi.amendments.length > 0 && (
            <section className="pc-section">
              <h2>
                {pair("parchi.amends")}
              </h2>
              <ul className="pc-amends">
                {parchi.amendments.map((a) => (
                  <li key={a.row_id}>
                    <span className="hi">
                      {amendDayLocal(a, lang)}: <s>{rupees(a.old_paise)}</s> → {rupees(a.new_paise)}
                    </span>
                    <span className="en">{tx("parchi.amendNote").en}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="pc-recon">
            <div className="pc-bal mine">
              {pair("parchi.mine")}
              <span className="num pc-big">{rupees(parchi.my_balance_paise)}</span>
            </div>
            <div className="pc-bal theirs">
              {pair("parchi.theirs")}
              <span className="num pc-big">{rupees(parchi.contractor_balance_paise)}</span>
            </div>
          </section>

          <section className="pc-section">
            <h2>
              {pair("parchi.diffTitle")}
            </h2>
            {parchi.gap.lines.length === 0 ? (
              <p>
                {pair("parchi.noDiff")}
              </p>
            ) : (
              <table className="pc-gap">
                <tbody>
                  {parchi.gap.lines.map((l) => (
                    <tr key={l.row_id}>
                      <td>
                        <span className="hi">{gapLabelLocal(l, lang)}</span>
                        <span className="en">{l.label_en}</span>
                      </td>
                      <td className="r num">{signedRupees(l.amount_paise)}</td>
                    </tr>
                  ))}
                  <tr className="pc-gap-total">
                    <td>
                      {pair("parchi.diffTotal")}
                    </td>
                    <td className="r num">{rupees(parchi.gap.total_paise)}</td>
                  </tr>
                </tbody>
              </table>
            )}
          </section>

          <WhatChanged parchi={parchi} lang={lang} />

          <footer className="pc-foot">
            {pair("parchi.foot")}
          </footer>
        </article>
      )}
    </div>
  );
}
