import type { Lang } from "./i18n";

export type Role = "worker" | "contractor" | "register";
export type GuideStep = "job" | "handover" | "assessment" | "summary";
export type Command = Role | "new" | "job" | "handover" | "assessment" | "deduction" | "review" | "payment" | "summary" | "slip" | "cancel" | "select" | "edit_quantity" | "edit_rate";
export type Batch = { id: string; number: number; created_at: string };
export type Reply = Record<Lang | "en", string> & { destination?: "slip" | null };
export type LedgerEvent = {
  id: string; kind: string; role: Role; input_method: string; created_at: string; replaces: string | null;
  data: Record<string, string | number | null>;
};
export type Summary = {
  terms: { quantity?: number; rate_paise?: number; description?: string | null; due?: string | null };
  handover: number | null; accepted: number | null; pending: number | null; disputed: number | null;
  deduction_paise: number | null; deduction_status: "open" | "agreed" | "disputed";
  assessment_role: Role | null; deduction_role: Role | null;
  expected_paise: number | null; accepted_paise: number | null; pending_paise: number | null;
  disputed_paise: number | null; contractor_net_paise: number | null; received_paise: number | null;
  unclassified: number | null; count_conflict: boolean; missing: string[]; events: LedgerEvent[];
  count_check: { basis: "assignment" | "handover"; recorded: number; reported: number } | null;
};
export type SettlementState = {
  batch: Batch | null; batches: Batch[]; lang: Lang; revision: number; reply: Reply;
  guide: GuideStep; example: string | null; heard?: string | null; summary: Summary;
  dialog: { role: Role; ask: string | null; mode: string | null; proposal_id: string | null };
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
  turn: (token: string, revision: number, input: Blob | string | null) => {
    const form = new FormData();
    form.set("revision", String(revision));
    if (input instanceof Blob) form.set("audio", input, "utterance");
    else if (input === null) form.set("sample", "1");
    else form.set("text", input);
    return json<SettlementState>("/turn", token, form);
  },
  slip: (token: string, batch?: string) => json<Slip>(batch ? `/slip?batch=${encodeURIComponent(batch)}` : "/slip", token),
  exampleAudio: async (token: string, revision: number) =>
    (await call(`/example-audio?revision=${revision}`, token)).blob(),
  audio: async (token: string, revision: number, batch?: string) =>
    (await call(`/audio?revision=${revision}${batch ? `&batch=${encodeURIComponent(batch)}` : ""}`, token)).blob(),
};
