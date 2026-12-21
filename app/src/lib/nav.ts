// Navegacao estilo console: setas/D-pad movem o foco entre elementos com
// [data-nav], Enter/A seleciona, Esc/B volta. Funciona com teclado e com
// qualquer controle que o navegador reconheca (Xbox, DualSense, volante com botoes).

import { useEffect, useRef } from "react";

type Dir = "up" | "down" | "left" | "right";

function candidatos(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>("[data-nav]")).filter(
    (el) => !el.hasAttribute("disabled") && el.offsetParent !== null,
  );
}

function centro(el: HTMLElement) {
  const r = el.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2, r };
}

export function mover(dir: Dir) {
  const els = candidatos();
  if (!els.length) return;
  const atual = document.activeElement as HTMLElement | null;
  if (!atual || !els.includes(atual)) {
    els[0].focus();
    return;
  }
  const a = centro(atual);
  let melhor: HTMLElement | null = null;
  let melhorScore = Infinity;
  for (const el of els) {
    if (el === atual) continue;
    const b = centro(el);
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const ok =
      (dir === "right" && dx > 4) ||
      (dir === "left" && dx < -4) ||
      (dir === "down" && dy > 4) ||
      (dir === "up" && dy < -4);
    if (!ok) continue;
    // distancia no eixo principal pesa menos que o desvio lateral
    const principal = dir === "left" || dir === "right" ? Math.abs(dx) : Math.abs(dy);
    const lateral = dir === "left" || dir === "right" ? Math.abs(dy) : Math.abs(dx);
    const score = principal + lateral * 2.5;
    if (score < melhorScore) {
      melhorScore = score;
      melhor = el;
    }
  }
  if (melhor) {
    melhor.focus();
    melhor.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}

const EDITAVEL = new Set(["INPUT", "TEXTAREA", "SELECT"]);

export function useConsoleNav(onBack?: () => void) {
  const back = useRef(onBack);
  back.current = onBack;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const alvo = e.target as HTMLElement;
      const editando = EDITAVEL.has(alvo.tagName);
      if (e.key === "Escape") {
        if (editando) {
          alvo.blur();
          return;
        }
        back.current?.();
        return;
      }
      if (editando) return;
      const mapa: Record<string, Dir> = {
        ArrowUp: "up",
        ArrowDown: "down",
        ArrowLeft: "left",
        ArrowRight: "right",
      };
      const d = mapa[e.key];
      if (d) {
        e.preventDefault();
        mover(d);
      }
    };
    window.addEventListener("keydown", onKey);

    // controle: polling do Gamepad API com repeticao ao segurar
    let raf = 0;
    // estado por dispositivo: com volante e controle ligados juntos, um nao pode
    // apagar o "ja estava pressionado" do outro
    const porPad: Record<number, { antes: Record<number, boolean>; repetir: Record<number, number> }> =
      {};
    const loop = (t: number) => {
      const pads = navigator.getGamepads?.() ?? [];
      for (const gp of pads) {
        if (!gp) continue;
        const botao = (i: number) => !!gp.buttons[i]?.pressed;
        const { antes, repetir } = (porPad[gp.index] ??= { antes: {}, repetir: {} });
        // So no mapeamento "standard" os eixos 0/1 sao o analogico esquerdo. Em
        // volante e pedaleira eles sao direcao e pedais (a embreagem rolava a tela).
        const analogico = gp.mapping === "standard";
        const eixoX = analogico ? (gp.axes[0] ?? 0) : 0;
        const eixoY = analogico ? (gp.axes[1] ?? 0) : 0;
        const estados: Record<number, boolean> = {
          12: botao(12) || eixoY < -0.6,
          13: botao(13) || eixoY > 0.6,
          14: botao(14) || eixoX < -0.6,
          15: botao(15) || eixoX > 0.6,
          0: botao(0),
          1: botao(1),
        };
        for (const [k, pressionado] of Object.entries(estados)) {
          const n = Number(k);
          const novo = pressionado && !antes[n];
          const segurando = pressionado && antes[n] && t > (repetir[n] ?? Infinity);
          if (novo || segurando) {
            repetir[n] = t + (novo ? 400 : 120);
            if (n === 12) mover("up");
            if (n === 13) mover("down");
            if (n === 14) mover("left");
            if (n === 15) mover("right");
            if (n === 0 && novo) (document.activeElement as HTMLElement | null)?.click();
            if (n === 1 && novo) back.current?.();
          }
          antes[n] = pressionado;
        }
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);

    return () => {
      window.removeEventListener("keydown", onKey);
      cancelAnimationFrame(raf);
    };
  }, []);
}

/** Foca o primeiro [data-nav] da tela ao montar. */
export function useAutoFocus(dep?: unknown) {
  useEffect(() => {
    const t = setTimeout(() => {
      const ativo = document.activeElement;
      if (ativo && ativo !== document.body && (ativo as HTMLElement).dataset.nav !== undefined)
        return;
      const alvo =
        document.querySelector<HTMLElement>("[data-autofocus]") ??
        document.querySelector<HTMLElement>("[data-nav]");
      alvo?.focus();
    }, 50);
    return () => clearTimeout(t);
  }, [dep]);
}
