import type { EarningsPeriod, EarningsTotals, Lang } from "../settlementApi";
import { say } from "../settlementCopy";
import { amount } from "./SettlementRecord";

const periods = [
  ["today", "earningsToday"], ["week", "earningsWeek"], ["month", "earningsMonth"], ["all", "earningsAll"],
] as const;

const metrics = [
  ["completed", "completedValue"], ["accepted", "acceptedValue"], ["received", "received"],
  ["outstanding", "payableBalance"], ["pending", "earningsPending"], ["active_contractors", "earningsContractors"],
] as const;

export function EarningsDashboard({ lang, period, totals, unavailable, onPeriod, onListen, listenDisabled }: {
  lang: Lang; period: EarningsPeriod; totals?: EarningsTotals; unavailable: boolean;
  onPeriod: (period: EarningsPeriod) => void; onListen: () => void; listenDisabled: boolean;
}) {
  return <section className="ps-paper ps-earnings" aria-labelledby="ps-earnings-title">
    <div className="ps-earnings-header">
      <h2 id="ps-earnings-title">{say(lang, "earningsDashboard")}</h2>
      <button className="ps-action" type="button" onClick={onListen} disabled={listenDisabled}>
        {say(lang, "earningsListen")}
      </button>
    </div>
    <div className="ps-earnings-filters" role="group" aria-label={say(lang, "earningsDashboard")}>
      {periods.map(([key, label]) => <button className="ps-action" key={key} type="button"
        aria-pressed={period === key} onClick={() => onPeriod(key)}>{say(lang, label)}</button>)}
    </div>
    <div aria-live="polite">
      {unavailable ? <p>{say(lang, "unavailable")}</p> : !totals ? <p>{say(lang, "load")}</p> :
        <dl className="ps-earnings-metrics">
          {metrics.map(([key, label]) => <div key={key}>
            <dt>{say(lang, label)}</dt>
            <dd>{key === "active_contractors" ? totals[key] : totals[key] == null ? say(lang, "unknown") : amount(totals[key])}</dd>
          </div>)}
        </dl>}
    </div>
    {totals && !unavailable && <small>{say(lang, "earningsBasis")}</small>}
  </section>;
}
