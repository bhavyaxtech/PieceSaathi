import type { Lang as DemoLang } from "./i18n";

export type Lang = DemoLang | "en";

export type Role = "worker" | "contractor" | "register";
export type GuideStep = "job" | "handover" | "assessment" | "summary";
export type WorkflowStep = "contractor" | "job" | "handover" | "assessment" | "deduction" | "payment" | "summary" | "slip";
export type WorkStatus = "assigned" | "in_progress" | "handed_over" | "awaiting_acceptance" | "payment_pending" | "settled";
export type EarningsPeriod = "today" | "week" | "month" | "all";
export type EarningsTotals = {
  period: EarningsPeriod; completed: number; accepted: number; received: number;
  outstanding: number | null; pending: number; active_contractors: number;
};
export type Command = "earnings" | "spell_contractor" | "repeat_contractor" | "workflow_new" | "workflow_open" | "workflow_next" | "workflow_step" | "workflow_pause" | "workflow_back" | Role | "new" | "new_work" | "open_contractor" | "job" | "handover" | "assessment" | "deduction" | "review" | "payment" | "summary" | "slip" | "cancel" | "select" | "edit_quantity" | "edit_rate" | "edit_contractor_name" | "undo" | "reminders" | "voice_help";
export type Batch = {
  id: string; number: number; created_at: string; contractor_name: string | null; contractor_id: string | null; payment_due: string | null;
  contractor_name_en?: string | null;
  reminder?: { status: "paid" | "overdue" | "due_today" | "upcoming"; partial: boolean; balance: number } | null;
};
export type ReminderSchedule = {
  work: (Batch & { work_due: string; remaining_pieces: number })[];
  payments: (Batch & { balance: number; basis: "accepted" | "worker"; status: "overdue" | "due_today" | "upcoming" | "undated" })[];
};
export type Contractor = {
  id: string; name: string; identifier: string; display_name: string; job_count: number;
  display_name_en?: string;
  completed: number; received: number; outstanding: number; incomplete: number;
};
export type Reply = Record<Lang | "en", string> & { destination?: "slip" | null; show_cards?: boolean; statement_mode?: "preview" | "share"; contractor_scope?: string; search_cards?: string[] | null; search_balances?: Record<string, number>; earnings?: EarningsTotals };
export type LedgerEvent = {
  id: string; kind: string; role: Role; input_method: string; created_at: string; replaces: string | null;
  data: Record<string, string | number | null>;
  description_en?: string;
};
export type Summary = {
  payment_summary: Record<"completed" | "accepted" | "received" | "deductions" | "net" | "balance" | "excess" | "worker_excess" | "pending" | "disputed_work" | "disputed_deduction" | "work_difference" | "completed_balance" | "unclassified_value" | "balance_difference" | "piece_difference", number | null>;
  terms: { quantity?: number; rate_paise?: number; description?: string | null; due?: string | null };
  description_en?: string;
  completed: number | null; handover: number | null; accepted: number | null; pending: number | null; disputed: number | null;
  deduction_paise: number | null; deduction_reason: string | null; deduction_status: "open" | "agreed" | "disputed";
  assessment_role: Role | null; deduction_role: Role | null;
  expected_paise: number | null; accepted_paise: number | null; pending_paise: number | null;
  disputed_paise: number | null; contractor_net_paise: number | null; received_paise: number | null;
  unclassified: number | null; count_conflict: boolean; missing: string[]; events: LedgerEvent[];
  count_check: { basis: "assignment" | "handover"; recorded: number; reported: number } | null;
};
export type SettlementState = {
  batch: Batch | null; batches: Batch[]; contractors: Contractor[]; lang: Lang; revision: number; reply: Reply;
  new_job_draft?: { quantity: number | null; rate_paise: number | null; due: string | null };
  workflow: { current: WorkflowStep; next: WorkflowStep; done: WorkflowStep[]; status: WorkStatus | null; active: boolean; paused: boolean };
  outstanding_total: number;
  guide: GuideStep; example: string | null; heard?: string | null; summary: Summary;
  dialog: {
    role: Role; ask: string | null; mode: string | null; proposal_id: string | null;
    capturing_name?: boolean; recognized_name?: string; spelled_name?: string;
    registering_contractor?: boolean; confirming_contractor?: boolean; existing_contractor_choice?: boolean;
    contractor_options?: { id: string; label: string }[];
    payment_cards?: { id: string; number: number }[];
  };
};
export type Slip = { batch: Batch; summary: Summary; lang: Lang; generated_at: string; revision: number; readback: Reply };

const KEY = "piecesaathi.settlement.session";

export function readToken(): string | null {
  try { return localStorage.getItem(KEY) ?? sessionStorage.getItem(KEY); } catch { return null; }
}

export function saveToken(token: string) {
  try { localStorage.setItem(KEY, token); }
  catch { try { sessionStorage.setItem(KEY, token); } catch { /* in-memory session remains available */ } }
}

export class SettlementError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

async function call(path: string, token?: string, body?: FormData | object) {
  const headers = new Headers();
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (timeZone) headers.set("X-Time-Zone", timeZone);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (body && !(body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/settlement${path}`, {
    method: body ? "POST" : "GET", headers, cache: "no-store",
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new SettlementError(response.status, typeof data?.detail === "string" ? data.detail : response.statusText);
  }
  return response;
}

async function json<T>(path: string, token?: string, body?: FormData | object): Promise<T> {
  return (await call(path, token, body)).json() as Promise<T>;
}

export const settlement = {
  create: (lang: Lang) => json<{ token: string; state: SettlementState }>("/sessions", undefined, { lang }),
  state: (token: string) => json<SettlementState>("/state", token),
  switchLanguage: (token: string, revision: number, lang: Lang) =>
    json<SettlementState>("/language", token, { revision, lang }),
  action: (token: string, revision: number, command: Command, batch?: string) =>
    json<SettlementState>("/action", token, { revision, command, batch }),
  confirm: (token: string, revision: number, proposal_id: string, answer: "yes" | "no") =>
    json<SettlementState>("/confirm", token, { revision, proposal_id, answer }),
  turn: (token: string, revision: number, input: Blob | string | null, guided = false) => {
    const form = new FormData();
    form.set("revision", String(revision));
    form.set("lifecycle", "1");
    if (guided) form.set("guided", "1");
    if (input instanceof Blob) form.set("audio", input, "utterance");
    else if (input === null) form.set("sample", "1");
    else form.set("text", input);
    return json<SettlementState>("/turn", token, form);
  },
  earnings: (token: string, period: EarningsPeriod) => json<EarningsTotals>(`/earnings?period=${period}`, token),
  reminderSchedule: (token: string) => json<ReminderSchedule>("/reminder-dashboard", token),
  paymentReminderMessage: (token: string, batch: string) =>
    json<{ text: string }>(`/payment-reminder-message?batch=${encodeURIComponent(batch)}`, token),
  reminders: (token: string) => json<(Batch & { reminder: NonNullable<Batch["reminder"]>; accepted_balance: number | null; disputed_deduction: number | null; disputed_work: number | null })[]>("/reminders", token),
  details: (token: string, revision: number, contractor_name: string, payment_due: string | null) =>
    json<SettlementState>("/details", token, { revision, contractor_name, payment_due }),
  slip: (token: string, batch?: string) => json<Slip>(batch ? `/slip?batch=${encodeURIComponent(batch)}` : "/slip", token),
  exampleAudio: async (token: string, revision: number) =>
    (await call(`/example-audio?revision=${revision}`, token)).blob(),
  audio: async (token: string, revision: number, batch?: string) =>
    (await call(`/audio?revision=${revision}${batch ? `&batch=${encodeURIComponent(batch)}` : ""}`, token)).blob(),
};
