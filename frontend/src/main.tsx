import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { resolveSession } from "./api";
import { App } from "./App";
import { ParchiPage } from "./components/ParchiPage";
import { Settlement } from "./components/Settlement";
import { SettlementSlip } from "./components/SettlementSlip";
import "./styles.css";
import "./settlement.css";

const session = resolveSession();
const path = window.location.pathname.replace(/\/+$/, "");
const query = new URLSearchParams(window.location.search);
const legacy = path === "/demo" || (!path && (query.has("session") || query.get("fresh") === "1"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>{path === "/parchi" ? <ParchiPage session={session} />
    : legacy ? <App session={session} />
    : path === "/settlement-slip" ? <SettlementSlip /> : <Settlement />}</StrictMode>,
);
