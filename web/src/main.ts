interface FanPoint {
  month: number;
  p10: number;
  p50: number;
  p90: number;
}

interface SimResponse {
  p10_mo: number;
  p50_mo: number;
  p90_mo: number;
  survival_18m_pct: number;
  monthly_burn_k: number;
  verdict: string;
  fan: FanPoint[];
}

let state = { cash_k: 450, mrr_k: 28, burn_k: 52, growth_pct: 8.0, churn_pct: 3.0, new_hires: 0 };

function mulberry32(a: number): () => number {
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function localSim(): SimResponse {
  const rng = mulberry32(20261210);
  const paths = 400;
  const horizon = 24;
  const cols: number[][] = Array.from({ length: horizon + 1 }, () => []);
  const rws: number[] = [];
  let surv = 0;

  for (let p = 0; p < paths; p++) {
    let cash = state.cash_k;
    let mrr = state.mrr_k;
    const burn = state.burn_k + state.new_hires * 8.5;
    let rw = horizon;
    let dead = false;
    cols[0].push(cash);
    for (let m = 1; m <= horizon; m++) {
      const u1 = Math.max(1e-9, rng());
      const u2 = rng();
      const z = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
      const effG = state.growth_pct / 100 + z * 0.025;
      const effC = Math.max(0.005, state.churn_pct / 100 - z * 0.008);
      mrr = Math.max(0, mrr * (1 + effG - effC));
      const net = mrr - burn;
      cash += net;
      if (cash <= 0 && !dead) {
        rw = m - 1 + Math.max(0, (cash - net) / Math.max(1e-6, -net));
        dead = true;
        cash = 0;
      }
      cols[m].push(Math.round(cash * 10) / 10);
    }
    if (rw >= 18) surv++;
    rws.push(rw);
  }
  rws.sort((a, b) => a - b);
  const p10 = Math.round(rws[Math.floor(paths * 0.1)] * 10) / 10;
  const p50 = Math.round(rws[Math.floor(paths * 0.5)] * 10) / 10;
  const p90 = Math.round(rws[Math.floor(paths * 0.9)] * 10) / 10;
  const s18 = Math.round((surv * 1000) / paths) / 10;
  const fan: FanPoint[] = cols.map((arr, m) => {
    arr.sort((a, b) => a - b);
    return {
      month: m,
      p10: arr[Math.floor(paths * 0.1)],
      p50: arr[Math.floor(paths * 0.5)],
      p90: arr[Math.floor(paths * 0.9)],
    };
  });
  const verdict = s18 >= 85 ? "DEFAULT_ALIVE_BUFFER" : s18 >= 50 ? "FUNDRAISE_WINDOW_NOW" : "HIGH_CASH_OUT_RISK";
  return { p10_mo: p10, p50_mo: p50, p90_mo: p90, survival_18m_pct: s18, monthly_burn_k: state.burn_k + state.new_hires * 8.5, verdict, fan };
}

function renderFan(res: SimResponse): void {
  const svg = document.getElementById("fan-svg");
  if (!svg) return;
  const maxY = Math.max(600, ...res.fan.map((f) => f.p90)) * 1.08;
  const px = (m: number) => 52 + (m / 24) * 598;
  const py = (v: number) => 265 - (v / maxY) * 230;

  const upper = res.fan.map((f) => `${px(f.month)},${py(f.p90)}`).join(" ");
  const lower = [...res.fan].reverse().map((f) => `${px(f.month)},${py(f.p10)}`).join(" ");
  const med = res.fan.map((f) => `${px(f.month)},${py(f.p50)}`).join(" ");
  const p10Line = res.fan.map((f) => `${px(f.month)},${py(f.p10)}`).join(" ");

  svg.innerHTML = `
    <polygon points="${upper} ${lower}" fill="#0d7680" opacity="0.16" />
    <polyline points="${p10Line}" fill="none" stroke="#990f3d" stroke-width="2" stroke-dasharray="5,4" />
    <polyline points="${med}" fill="none" stroke="#0d7680" stroke-width="3.5" stroke-linejoin="round" />
    <line x1="52" y1="265" x2="650" y2="265" stroke="#990f3d" stroke-width="2" />
    <text x="52" y="288" font-family="JetBrains Mono" font-size="11" fill="#59524b">M0 ($${state.cash_k}k)</text>
    <text x="350" y="288" text-anchor="middle" font-family="JetBrains Mono" font-size="11" fill="#59524b">Month 12</text>
    <text x="650" y="288" text-anchor="end" font-family="JetBrains Mono" font-size="11" fill="#59524b">Month 24</text>
    <text x="646" y="255" text-anchor="end" font-family="JetBrains Mono" font-size="10.5" font-weight="700" fill="#990f3d">$0 CASH-OUT FLOOR</text>
  `;
}

function render(res: SimResponse): void {
  const k10 = document.getElementById("k-p10");
  const k50 = document.getElementById("k-p50");
  const ks = document.getElementById("k-surv");
  const vp = document.getElementById("verdict-pill");
  const sc = document.getElementById("summary-cards");

  if (k10) k10.textContent = `${res.p10_mo.toFixed(1)} mo`;
  if (k50) k50.textContent = `${res.p50_mo.toFixed(1)} mo`;
  if (ks) ks.textContent = `${res.survival_18m_pct.toFixed(1)}%`;
  if (vp) {
    vp.textContent = res.verdict;
    vp.className = res.verdict === "DEFAULT_ALIVE_BUFFER" ? "verdict-pill" : "verdict-pill risk";
  }

  renderFan(res);

  if (sc) {
    const isRisk = res.verdict !== "DEFAULT_ALIVE_BUFFER";
    sc.innerHTML = `
      <div class="scard ${isRisk ? "warn" : ""}">
        <strong>Verdict: ${res.verdict.replace(/_/g, " ")}</strong>
        <span>Monthly gross burn is $${res.monthly_burn_k.toFixed(1)}k (${state.new_hires} new hires). P10 downside hits cash-out at ${res.p10_mo.toFixed(1)} months.</span>
      </div>
      <div class="scard">
        <strong>18-Month Survival Probability: ${res.survival_18m_pct.toFixed(1)}%</strong>
        <span>Median P50 runway is ${res.p50_mo.toFixed(1)} months; P90 upside reaches ${res.p90_mo.toFixed(1)} months.</span>
      </div>
      <div class="scard">
        <strong>Honest Volatility Disclosure</strong>
        <span>Models ±2.5% monthly growth shock and ±0.8% churn shock around ${state.growth_pct}% growth / ${state.churn_pct}% churn.</span>
      </div>
    `;
  }
}

async function runSim(): Promise<void> {
  const vCash = document.getElementById("v-cash");
  const vHires = document.getElementById("v-hires");
  const vChurn = document.getElementById("v-churn");
  if (vCash) vCash.textContent = `$${state.cash_k}k`;
  if (vHires) vHires.textContent = String(state.new_hires);
  if (vChurn) vChurn.textContent = `${state.churn_pct.toFixed(1)}%`;

  try {
    const r = await fetch("/api/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state),
    });
    if (!r.ok) throw new Error("offline");
    render((await r.json()) as SimResponse);
  } catch {
    render(localSim());
  }
}

function syncSliders(): void {
  (document.getElementById("s-cash") as HTMLInputElement).value = String(state.cash_k);
  (document.getElementById("s-hires") as HTMLInputElement).value = String(state.new_hires);
  (document.getElementById("s-churn") as HTMLInputElement).value = String(state.churn_pct);
}

document.getElementById("s-cash")?.addEventListener("input", (e) => {
  state.cash_k = Number((e.target as HTMLInputElement).value);
  void runSim();
});
document.getElementById("s-hires")?.addEventListener("input", (e) => {
  state.new_hires = Number((e.target as HTMLInputElement).value);
  void runSim();
});
document.getElementById("s-churn")?.addEventListener("input", (e) => {
  state.churn_pct = Number((e.target as HTMLInputElement).value);
  void runSim();
});

function setPreset(id: string, next: Partial<typeof state>): void {
  state = { ...state, ...next };
  document.querySelectorAll(".fbtn").forEach((b) => b.classList.remove("active"));
  document.getElementById(id)?.classList.add("active");
  syncSliders();
  void runSim();
}

document.getElementById("p-base")?.addEventListener("click", () => setPreset("p-base", { cash_k: 450, growth_pct: 8, churn_pct: 3, new_hires: 0 }));
document.getElementById("p-hire")?.addEventListener("click", () => setPreset("p-hire", { cash_k: 450, growth_pct: 8, churn_pct: 3, new_hires: 4 }));
document.getElementById("p-churn")?.addEventListener("click", () => setPreset("p-churn", { cash_k: 450, growth_pct: 2, churn_pct: 11, new_hires: 2 }));

void runSim();
