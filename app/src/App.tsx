import { useCallback, useEffect, useRef, useState } from "react";
import { get, type Career, type Overlay as OverlayData } from "./lib/api";
import { native, onGameStatus } from "./lib/native";
import { useConsoleNav } from "./lib/nav";
import Home from "./pages/Home";
import NewCareer from "./pages/NewCareer";
import LoadCareer from "./pages/LoadCareer";
import SettingsPage from "./pages/Settings";
import CareerPage from "./pages/Career";
import RaceControl from "./pages/RaceControl";

export type Route =
  | { name: "home" }
  | { name: "new" }
  | { name: "load" }
  | { name: "settings" }
  | { name: "racecontrol"; sessao?: string }
  | { name: "career"; tab?: string };

export interface AppCtx {
  go: (r: Route) => void;
  back: () => void;
  active: Career | null;
  refresh: () => Promise<void>;
  toast: (msg: string) => void;
  gameRunning: boolean;
  live: boolean;
}

function Backdrop() {
  // traçado generico de circuito só como textura de fundo
  return (
    <div className="backdrop">
      <svg viewBox="0 0 600 400" fill="none" stroke="#ff5a1f" strokeWidth="6" strokeLinejoin="round">
        <path d="M60 300 L140 120 Q160 80 200 90 L330 120 Q370 130 380 90 L400 50 Q420 20 460 40 L540 100 Q570 130 540 160 L470 210 Q440 230 460 260 L500 320 Q510 360 470 360 L110 360 Q50 360 60 300 Z" />
      </svg>
    </div>
  );
}

// atalho de desenvolvimento: abre direto numa tela (#/career/palpites, #/settings...)
function rotaInicial(): Route[] {
  const [, nome, tab] = window.location.hash.split("/");
  const base: Route[] = [{ name: "home" }];
  if (nome === "career") return [...base, { name: "career", tab }];
  if (nome === "racecontrol") return [...base, { name: "racecontrol", sessao: tab }];
  if (nome === "new" || nome === "load" || nome === "settings") return [...base, { name: nome }];
  return base;
}

export default function App() {
  const [ready, setReady] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const [stack, setStack] = useState<Route[]>(rotaInicial);
  const [active, setActive] = useState<Career | null>(null);
  const [toasts, setToasts] = useState<{ id: number; msg: string }[]>([]);
  const [gameRunning, setGameRunning] = useState(false);
  const [live, setLive] = useState(false);
  const vistos = useRef(new Set<string>());

  const route = stack[stack.length - 1];
  const go = useCallback((r: Route) => setStack((s) => [...s, r]), []);
  const back = useCallback(() => setStack((s) => (s.length > 1 ? s.slice(0, -1) : s)), []);
  useConsoleNav(back);

  const toast = useCallback((msg: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, msg }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000);
  }, []);

  const refresh = useCallback(async () => {
    setActive(await get<Career | null>("/api/careers/active"));
  }, []);

  // espera o backend subir (o sidecar leva alguns segundos na primeira vez)
  useEffect(() => {
    let vivo = true;
    const inicio = Date.now();
    const tentar = async () => {
      try {
        await get("/api/health");
        if (!vivo) return;
        await refresh();
        const s = await get<{ overlay_ativo: string }>("/api/system/settings");
        native.setOverlayEnabled(s.overlay_ativo === "1");
        setReady(true);
      } catch {
        if (!vivo) return;
        if (Date.now() - inicio > 45000)
          setBootError("O motor do Paddock não respondeu. Feche e abra o app de novo.");
        else setTimeout(tentar, 600);
      }
    };
    tentar();
    return () => {
      vivo = false;
    };
  }, [refresh]);

  useEffect(() => onGameStatus(setGameRunning), []);

  // pulso do app: sessão ao vivo, conquistas novas, carreira atualizada
  useEffect(() => {
    if (!ready) return;
    const t = setInterval(async () => {
      try {
        const o = await get<OverlayData>("/api/career/overlay");
        setLive(o.ao_vivo);
        for (const c of o.conquistas_novas) {
          if (!vistos.current.has(c)) {
            vistos.current.add(c);
            toast(`Conquista desbloqueada: ${c}`);
          }
        }
        for (const n of o.noticias_urgentes ?? []) {
          if (!vistos.current.has(n)) {
            vistos.current.add(n);
            toast(`URGENTE · ${n}`);
          }
        }
        const col = o.coletiva_pendente;
        if (col && !vistos.current.has(`coletiva:${col.id}`)) {
          vistos.current.add(`coletiva:${col.id}`);
          toast(`Coletiva de imprensa · ${col.gp}: os jornalistas estão te esperando`);
        }
        if (o.cerimonia_pendente && o.carreira && !vistos.current.has(`gala:${o.carreira.id}`)) {
          vistos.current.add(`gala:${o.carreira.id}`);
          toast("Temporada encerrada · a Gala do Paddock está pronta");
        }
        if (o.carreira) await refresh();
      } catch {
        /* backend reiniciando */
      }
    }, 5000);
    return () => clearInterval(t);
  }, [ready, refresh, toast]);

  if (!ready) {
    return (
      <div className="app">
        <Backdrop />
        <div className="splash" style={{ position: "relative", zIndex: 1 }}>
          <div>
            <div className="eyebrow">Modo carreira para F1 25</div>
            <h1 className="display hero-title">
              Pad<span>dock</span>
            </h1>
            {bootError ? <p className="error">{bootError}</p> : <div className="loader" />}
          </div>
        </div>
      </div>
    );
  }

  const ctx: AppCtx = { go, back, active, refresh, toast, gameRunning, live };

  return (
    <div className="app">
      <Backdrop />
      <header className="topbar">
        <div className="brand" onClick={() => setStack([{ name: "home" }])} style={{ cursor: "pointer" }}>
          <div className="brand-mark">P</div>
          PADDOCK <small>v0.1</small>
        </div>
        {active && (
          <span className="status-chip">
            {active.driver_name} · {active.season_year} · {active.team_name}
          </span>
        )}
        <div className="spacer" />
        <span className="status-chip">
          <span className={`dot ${gameRunning ? "on" : ""}`} /> F1 25 {gameRunning ? "aberto" : "fechado"}
        </span>
        <button className="status-chip chip-btn" onClick={() => route.name !== "racecontrol" && go({ name: "racecontrol" })}>
          <span className={`dot ${live ? "live" : ""}`} /> {live ? "Sessão ao vivo" : "Sem sessão"}
        </button>
      </header>

      <main className="main">
        {route.name === "home" && <Home ctx={ctx} />}
        {route.name === "new" && <NewCareer ctx={ctx} />}
        {route.name === "load" && <LoadCareer ctx={ctx} />}
        {route.name === "settings" && <SettingsPage ctx={ctx} />}
        {route.name === "racecontrol" && <RaceControl ctx={ctx} sessao={route.sessao} />}
        {route.name === "career" && <CareerPage ctx={ctx} tab={route.tab} />}
      </main>

      <footer className="footer">
        <span>
          {live
            ? "Race Weekend ativo: os resultados entram na carreira sozinhos."
            : "Ligue a telemetria UDP do F1 25 e jogue: treino, quali e corrida entram na etapa atual."}
        </span>
        <div className="spacer" />
        <span><span className="key">←→</span>Mover</span>
        <span><span className="key">Enter</span>Selecionar</span>
        <span><span className="key">Esc</span>Voltar</span>
        <span><span className="key">Ctrl+Shift+O</span>Overlay</span>
      </footer>

      <div className="toast-stack">
        {toasts.map((t) => (
          <div key={t.id} className="toast">{t.msg}</div>
        ))}
      </div>
    </div>
  );
}
