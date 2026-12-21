// Gráfico de linhas da análise pós-corrida. Todos os carros em cinza; quem está
// selecionado ganha a cor da equipe e o nome na ponta. Companheiros têm a mesma
// cor, então o segundo carro da equipe vai tracejado.

import { useEffect, useState } from "react";
import { corLegivel, sobrenome } from "../lib/corrida";

export interface Serie {
  idx: number;
  nome: string;
  equipe: string;
  cor?: string;
  pontos: { volta: number; v: number }[];
}

const W = 960;
const ML = 64;
const MR = 130;
const MT = 14;
const MB = 34;

interface Props {
  series: Serie[];
  iniciais: number[];
  altura: number;
  dominio: [number, number]; // valor no topo, valor na base
  marcas: number[];
  formato: (v: number) => string;
  rotulo: string;
}

export function LinhasPorVolta({ series, iniciais, altura, dominio, marcas, formato, rotulo }: Props) {
  const [sel, setSel] = useState<number[]>(iniciais);
  const [volta, setVolta] = useState<number | null>(null);
  const chave = iniciais.join();
  useEffect(() => setSel(iniciais), [chave]);

  const maxVolta = Math.max(1, ...series.flatMap((s) => s.pontos.map((p) => p.volta)));
  const porVolta = (W - ML - MR) / Math.max(maxVolta - 1, 1);
  const x = (l: number) => ML + (l - 1) * porVolta;
  const y = (v: number) => MT + ((v - dominio[0]) / (dominio[1] - dominio[0] || 1)) * (altura - MT - MB);
  const equipes = new Set<string>();
  const tracejado = new Set<number>();
  for (const s of series) {
    if (equipes.has(s.equipe)) tracejado.add(s.idx);
    equipes.add(s.equipe);
  }
  const ativos = series.filter((s) => sel.includes(s.idx));

  // nomes na ponta, empurrados pra não encostar um no outro
  const nomes = ativos
    .filter((s) => s.pontos.length)
    .map((s) => ({ s, y: y(s.pontos[s.pontos.length - 1].v) }))
    .sort((a, b) => a.y - b.y);
  for (let i = 1; i < nomes.length; i++) nomes[i].y = Math.max(nomes[i].y, nomes[i - 1].y + 15);

  const passo = Math.max(1, Math.ceil(maxVolta / 10));
  const linha = (s: Serie) => s.pontos.map((p) => `${x(p.volta).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
  const naVolta = volta
    ? ativos.flatMap((s) => {
        const p = s.pontos.find((q) => q.volta === volta);
        return p ? [{ s, v: p.v }] : [];
      })
    : [];
  naVolta.sort((a, b) => a.v - b.v);

  return (
    <div className="grafico">
      <div className="g-area">
        <svg
          viewBox={`0 0 ${W} ${altura}`}
          role="img"
          aria-label={rotulo}
          onMouseMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            const l = Math.round((((e.clientX - r.left) / r.width) * W - ML) / porVolta) + 1;
            setVolta(l >= 1 && l <= maxVolta ? l : null);
          }}
          onMouseLeave={() => setVolta(null)}
        >
          {marcas.map((m) => (
            <g key={m}>
              <line x1={ML} x2={W - MR} y1={y(m)} y2={y(m)} className="g-grade" />
              <text x={ML - 10} y={y(m) + 4} textAnchor="end" className="g-eixo">{formato(m)}</text>
            </g>
          ))}
          {Array.from({ length: maxVolta }, (_, i) => i + 1)
            .filter((l) => l === 1 || l === maxVolta || (l % passo === 0 && maxVolta - l >= passo / 2))
            .map((l) => (
              <text key={l} x={x(l)} y={altura - 10} textAnchor="middle" className="g-eixo">{l === 1 ? "volta 1" : l}</text>
            ))}
          {series.filter((s) => !sel.includes(s.idx)).map((s) => (
            <polyline key={s.idx} points={linha(s)} className="g-fundo" />
          ))}
          {volta && <line x1={x(volta)} x2={x(volta)} y1={MT} y2={altura - MB} className="g-mira" />}
          {ativos.map((s) => (
            <polyline
              key={s.idx}
              points={linha(s)}
              className="g-linha"
              stroke={corLegivel(s.cor)}
              strokeDasharray={tracejado.has(s.idx) ? "7 5" : undefined}
            />
          ))}
          {nomes.map(({ s, y: ny }) => (
            <text key={s.idx} x={W - MR + 10} y={ny + 4} className="g-nome">{sobrenome(s.nome)}</text>
          ))}
          {volta && naVolta.map(({ s, v }) => (
            <circle key={s.idx} cx={x(volta)} cy={y(v)} r={4.5} fill={corLegivel(s.cor)} className="g-ponto" />
          ))}
        </svg>
        {volta && naVolta.length > 0 && (
          <div className="chart-tip" style={{ left: `${(x(volta) / W) * 100}%` }}>
            <b>Volta {volta}</b>
            {naVolta.map(({ s, v }) => (
              <div key={s.idx}>{sobrenome(s.nome)} {formato(v)}</div>
            ))}
          </div>
        )}
      </div>
      <div className="g-legenda">
        {series.map((s) => {
          const on = sel.includes(s.idx);
          return (
            <button
              key={s.idx}
              data-nav
              aria-pressed={on}
              className={on ? "on" : ""}
              onClick={() => setSel(on ? sel.filter((i) => i !== s.idx) : [...sel, s.idx])}
            >
              <svg width="18" height="8" aria-hidden="true">
                <line
                  x1="0" x2="18" y1="4" y2="4" strokeWidth="3"
                  stroke={on ? corLegivel(s.cor) : "#565c69"}
                  strokeDasharray={tracejado.has(s.idx) ? "5 3" : undefined}
                />
              </svg>
              {sobrenome(s.nome)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
