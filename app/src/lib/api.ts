// Cliente da API local (backend Python embutido como sidecar).

export const API = "http://127.0.0.1:47820";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(API + path, {
    method,
    headers: body !== undefined ? { "content-type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* corpo sem json */
    }
    throw new ApiError(r.status, msg);
  }
  return r.json() as Promise<T>;
}

export const get = <T>(p: string) => req<T>("GET", p);
export const post = <T>(p: string, b?: unknown) => req<T>("POST", p, b ?? {});
export const put = <T>(p: string, b: unknown) => req<T>("PUT", p, b);
export const del = <T>(p: string) => req<T>("DELETE", p);

// ---------------------------------------------------------------- tipos

export interface Team {
  id: number;
  name: string;
  color: string;
  tier: number;
  drivers: string[];
}

export interface SeasonInfo {
  year: number;
  label: string;
  rounds: { round: number; gp: string; track_id: number | null; sprint: boolean }[];
  teams: Team[];
}

export interface Stats {
  corridas: number;
  vitorias: number;
  podios: number;
  poles: number;
  voltas_rapidas: number;
  pontos: number;
  abandonos: number;
  vitorias_sprint: number;
  xp: number;
  nivel: number;
  titulos: number;
}

export interface Round {
  career_id: number;
  round: number;
  gp_name: string;
  track_id: number | null;
  has_sprint: number;
  status: "pending" | "done" | "skipped";
  results?: Record<string, CareerResult>;
}

export interface CareerResult {
  kind: string;
  position: number | null;
  grid: number | null;
  points: number;
  best_lap_ms: number | null;
  fastest_lap: number;
  num_penalties: number;
  dnf: number;
  teammate_pos: number | null;
  source: string;
  session_uid: string | null;
}

export interface LinhaClassificacao {
  piloto: string;
  equipe: string;
  largada: number | null;
  dnf: boolean;
  jogador: boolean;
}

export interface Classificacao {
  round: number;
  kind: "corrida" | "sprint";
  gp: string;
  origem: "manual" | "telemetria" | "grid";
  status: "pending" | "done" | "skipped";
  has_sprint: boolean;
  volta_rapida: boolean;
  punicoes: number;
  equipes: string[];
  linhas: LinhaClassificacao[];
}

export interface Career {
  id: number;
  driver_name: string;
  driver_number: number;
  team_id: number;
  team_name: string;
  season_year: number;
  current_round: number;
  is_active: number;
  finished: number;
  champion: number;
  parent_id: number | null;
  created_at: string;
  updated_at: string;
  stats: Stats;
  team: Team | null;
  teams: Team[];
  grid_do_jogo: boolean;
  calendario_livre: number;
  total_rounds: number;
  next_round: Round | null;
}

// ---------------------------------------------------------------- grid do jogo

export interface GameTeam extends Team {
  nome_padrao: string;
  renomeada: boolean;
  conhecida: boolean;
  tier_manual: boolean;
  visto_em: string | null;
}

export interface GameTrack {
  track_id: number;
  nome: string;
  nome_padrao: string;
  renomeada: boolean;
  conhecida: boolean;
  vezes: number;
  visto_em: string | null;
}

export interface GameGrid {
  equipes: GameTeam[];
  pistas: GameTrack[];
  grid_detectado: Team[];
}

/** Etapa do calendario como o backend recebe (criar/editar). */
export interface Etapa {
  gp: string;
  track_id: number;
  sprint: boolean;
}

export interface Challenge {
  id: number;
  round: number;
  code: string;
  title: string;
  target: number;
  xp: number;
  status: "pending" | "ok" | "fail";
}

export interface Prediction {
  round: number;
  pole: string | null;
  p1: string | null;
  p2: string | null;
  p3: string | null;
  fastest_lap: string | null;
  score: number | null;
  detail: Record<string, { real: string | null; acertou?: boolean; pontos?: number }> | null;
}

export interface Achievement {
  code: string;
  title: string;
  description: string;
  unlocked: boolean;
  unlocked_at: string | null;
  round: number | null;
}

export interface Standings {
  pilotos: { pos: number; piloto: string; equipe: string; pontos: number; vitorias: number; podios: number; jogador: boolean }[];
  construtores: { pos: number; equipe: string; pontos: number; vitorias: number }[];
}

export interface Records {
  melhor_chegada: { gp: string; posicao: number } | null;
  maior_recuperacao: { gp: string; de: number; para: number; ganho: number } | null;
  melhor_largada: { gp: string; posicao: number } | null;
  voltas_por_pista: { gp_name: string; ms: number }[];
  pontos_palpites: number;
}

export interface Settings {
  aceitar_circuito_teste: string;
  overlay_ativo: string;
  udp_porta: string;
  udp_repassar: string;
  udp_compartilhar: string;
  botao_overlay: string;
  botao_pagina: string;
  limite_pneu: string;
  radio_ativo: string;
}

export interface Engenheiro {
  pneu: {
    desgaste: number | null;
    por_volta: number | null;
    limite: number;
    voltas_ate_limite: number | null;
    volta_limite: number | null;
    estado: "medindo" | "ok" | "atencao" | "fim";
  };
  combustivel: {
    kg: number | null;
    por_volta: number | null;
    voltas_faltando: number;
    voltas_no_tanque: number | null;
    sobra_voltas: number | null;
    alvo_por_volta: number | null;
    estado: "medindo" | "ok" | "apertado" | "falta";
  } | null;
  janela_pit: { ideal: number | null; ultima: number | null } | null;
}

export interface ButtonEvents {
  seq: number;
  eventos: { seq: number; acao: number; funcao: string | null }[];
  ultimo: { seq: number; acao: number; em: number } | null;
}

export interface Briefing {
  etapa: Round | null;
  ao_vivo?: boolean;
  clima?: {
    sessao: string | null;
    previsao: { minutos: number; clima: string; chuva: number; pista_c: number; ar_c: number }[];
    dificuldade_ia: number | null;
  } | null;
  historico?: {
    ano: number;
    quali?: { posicao: number; grid: number | null; dnf: boolean; melhor_volta_ms: number | null };
    sprint?: { posicao: number; grid: number | null; dnf: boolean; melhor_volta_ms: number | null };
    corrida?: { posicao: number; grid: number | null; dnf: boolean; melhor_volta_ms: number | null };
  }[];
  melhor_volta_ms?: number | null;
  estrategia_anterior?: { voltas: number; stints: { pneu: string; ate_volta: number | null }[] } | null;
  campeonato?: {
    pos: number;
    pontos: number;
    frente: { piloto: string; equipe: string; pontos: number; diferenca: number } | null;
    atras: { piloto: string; equipe: string; pontos: number; diferenca: number } | null;
  } | null;
  meta_posicao?: number;
  desafios?: Challenge[];
  palpite?: Prediction | null;
  noticias?: NewsItem[];
  rival?: Rival | null;
  dificuldade?: Dificuldade | null;
}

// ---------------------------------------------------------------- temporada (pacote 2)

export interface Rival {
  piloto: string;
  equipe: string;
  desde_round: number;
  pos: number | null;
  pontos: number;
  seus_pontos: number;
  sua_pos: number | null;
  placar: {
    quali: { voce: number; rival: number };
    corrida: { voce: number; rival: number };
    etapas: { round: number; categoria: string; voce: number; rival: number; ganhou: boolean }[];
  };
}

export interface Meta {
  id: number;
  code: string;
  tipo: "principal" | "bonus";
  titulo: string;
  alvo: number;
  equipe: string;
  status: "aberta" | "cumprida" | "falhou";
  atual: number | null;
  no_ritmo: boolean;
}

export interface Reputacao {
  valor: number;
  nivel: string;
  base: number;
  anterior: number | null;
  peso_temporada: number;
  coletiva?: number;
  detalhe: Partial<{
    desempenho: number;
    companheiro: number;
    metas: number;
    disciplina: number;
    media_chegada: number;
    meta_equipe: number;
    corridas: number;
  }>;
}

export type OfertaStatus = "aberta" | "assinada" | "recusada" | "cumprida" | "quebrada" | "expirada";

export interface Oferta {
  id: number;
  career_id: number;
  equipe: string;
  tipo: "renovacao" | "proposta";
  papel: "primeiro" | "segundo";
  anos: number;
  salario_mi: number;
  para_ano: number;
  email: string;
  status: OfertaStatus;
  criada_em: string;
  decidida_em: string | null;
}

export interface TrocaEquipe {
  id: number;
  round: number;
  de: string;
  para: string;
  desfeita: number;
  criada_em: string;
}

export interface Dificuldade {
  pista: string;
  escopo: "pista" | "geral" | null;
  sugerida: number | null;
  atual?: number;
  ajuste?: number;
  ritmo_pos?: number;
  meta?: number;
  delta_pct?: number;
  calibrada?: boolean;
  sessao?: string;
  motivo: string;
}

export interface SeasonSummary {
  rival: Rival | null;
  metas: Meta[];
  reputacao: Reputacao;
  propostas: Oferta[];
  trocas: TrocaEquipe[];
  dificuldade: Dificuldade | null;
}

export type NewsCategoria = "fato" | "rumor" | "futuro" | "oficial";

export interface NewsItem {
  id: number;
  round: number | null;
  categoria: NewsCategoria;
  tipo: string;
  manchete: string;
  texto: string;
  veiculo: string | null;
  confiabilidade: "alta" | "media" | "baixa" | null;
  sujeito: string | null;
  equipe_origem: string | null;
  equipe_alvo: string | null;
  status: "aberto" | "confirmado" | "nao_confirmado" | null;
  urgente: number;
  lida: number;
  criada_em: string;
}

export interface NewsList {
  noticias: NewsItem[];
  nao_lidas: number;
  placar: { veiculo: string; confiabilidade: string; confirmados: number; nao_confirmados: number; abertos: number }[];
}

export interface TelemetryStatus {
  config_encontrada: boolean;
  caminho: string | null;
  jogo_aberto: boolean;
  porta_app: number;
  ok: boolean;
  mensagem: string;
  pendente?: Record<string, { atual: string; desejado: string }>;
  captura?: CapturaStatus;
}

export interface CapturaStatus {
  escutando: boolean;
  host: string | null;
  porta: number | null;
  erro: string | null;
  formato: number | null;
  formato_ok: boolean | null;
  pacotes: number;
  recebendo: boolean;
  repasse: string[];
  repasse_erros: number;
  compartilhada: boolean;
  dono: string | null;
}

/** Linha do campeonato projetado: pos_antes é a posição antes desta corrida. */
export interface LinhaCampeonato {
  piloto: string;
  equipe: string;
  pontos: number;
  ganho?: number;
  pos: number;
  pos_antes: number | null;
  jogador: boolean;
  cor?: string;
}

export interface RadioStatus {
  disponivel: boolean;
  frases: number;
  numeros: boolean;
  nomes: number;
  crewchief: string | null;
}

export interface Overlay {
  carreira: { id: number; piloto: string; equipe: string; numero: number; ano: number } | null;
  etapa: Round | null;
  ao_vivo: boolean;
  sessao: string | null;
  categoria: string | null;
  volta: number | null;
  total_voltas: number | null;
  safety_car: string | null;
  jogador: {
    pos: number;
    grid_pos: number;
    gap_lider_ms: number;
    gap_frente_ms: number;
    pneu: string;
    pneu_voltas: number;
    punicao_s: number;
    melhor_volta_ms: number;
  } | null;
  desafios: { title: string; status: string; xp: number; ao_vivo: boolean | null }[];
  palpite: Prediction | null;
  conquistas_novas: string[];
  noticias_urgentes: string[];
  coletiva_pendente?: { id: number; round: number; gp: string } | null;
  cerimonia_pendente?: boolean;
  engenheiro: Engenheiro | null;
  pagina: "corrida" | "estrategia" | "campeonato";
  campeonato: { pos: number; pos_antes: number | null; pontos: number; ganho: number; perto: LinhaCampeonato[] } | null;
  rival: { piloto: string; pos: number | null; diferenca_ms: number | null } | null;
}

// ---------------------------------------------------------------- coletiva

export type Tom = "diplomatica" | "confiante" | "polemica";

export interface PressQuestion {
  id: number;
  ordem: number;
  tema: string;
  jornalista: string;
  veiculo: string;
  pergunta: string;
  opcoes: { tom: Tom; texto: string }[];
  escolha: number | null;
  rep_delta: number;
  fas_delta: number;
  resposta?: string;
  tom?: Tom;
}

export interface Press {
  id: number;
  round: number;
  gp_name: string;
  status: "pendente" | "respondida" | "pulada";
  rep_delta: number;
  perguntas: PressQuestion[];
  repercussao: Repercussao | null;
}

export interface Repercussao {
  reputacao: number;
  torcida: number;
  seguidores: number;
  posts: number;
  manchetes: string[];
  relacoes: { alvo: string; efeito: "atrito" | "encerrado" | "interesse" | "lealdade"; intensidade?: number }[];
}

export interface Relacao {
  id: number;
  alvo: string;
  tipo: "piloto" | "companheiro" | "equipe" | "comissarios";
  round_inicio: number;
  round_ultima: number;
  intensidade: number;
  status: "ativa" | "encerrada";
  estado: string;
}

export interface PressList {
  pendente: Press | null;
  historico: Press[];
  ajuste_reputacao: number;
  tons: Record<Tom, number>;
  relacoes: Relacao[];
  jornalistas: { nome: string; veiculo: string; especialidade: string }[];
}

// ---------------------------------------------------------------- redes sociais

export interface SocialPost {
  id: number;
  round: number;
  origem: "resultado" | "coletiva" | "temporada" | "jogador" | "marco";
  tipo_autor: "fa" | "torcida" | "jornalista" | "equipe" | "piloto" | "jogador";
  autor: string;
  handle: string | null;
  texto: string;
  hashtags: string;
  curtidas: number;
  repostagens: number;
  humor: "positivo" | "negativo" | "neutro";
}

export interface SocialFeed {
  rede: string;
  perfil: { nome: string; handle: string; equipe: string; seguidores: number };
  historico: { round: number; seguidores: number; delta: number; motivo: string }[];
  posts: SocialPost[];
  em_alta: { tag: string; posts: number; curtidas: number }[];
  termometro: { atual: number; rotulo: string; por_etapa: { round: number; valor: number }[] };
  meu_post: {
    round: number;
    gp: string;
    opcoes: { id: string; texto: string; alcance: string; alvo?: string }[];
  } | null;
}

// ---------------------------------------------------------------- hall da fama

export interface HallTotais {
  corridas: number;
  vitorias: number;
  podios: number;
  poles: number;
  voltas_rapidas: number;
  pontos: number;
  abandonos: number;
  vitorias_sprint: number;
  titulos: number;
  temporadas: number;
  premios: number;
}

export interface HallSeason {
  career_id: number;
  ano: number;
  equipe: string;
  numero: number;
  terminada: boolean;
  campeao: boolean;
  posicao: number | null;
  posicao_equipe: number | null;
  corridas: number;
  vitorias: number;
  podios: number;
  poles: number;
  voltas_rapidas: number;
  pontos: number;
  abandonos: number;
  premios: string[];
}

export interface Hall {
  raiz: number;
  piloto: string;
  numero: number;
  equipe_atual: string;
  temporadas: HallSeason[];
  totais: HallTotais;
  equipes: string[];
  momentos: { ano: number; round: number; gp: string; tipo: string; titulo: string; texto: string }[];
  recordes: { titulo: string; valor: string | number; detalhe: string }[];
  seguidores: number;
}

export interface HallAll {
  carreiras: {
    raiz: number;
    piloto: string;
    numero: number;
    equipe_atual: string;
    totais: HallTotais;
    equipes: string[];
    seguidores: number;
    anos: number[];
  }[];
  geral: { corridas: number; vitorias: number; podios: number; poles: number; pontos: number; titulos: number; temporadas: number; premios: number };
}

// ---------------------------------------------------------------- cerimonia

export interface Premio {
  codigo: string;
  titulo: string;
  vencedor: string;
  equipe: string;
  detalhe: string;
  criterio: string;
  jogador: boolean;
  finalistas: { piloto: string; equipe: string; nota: number }[];
}

export interface Ceremony {
  nome: string;
  ano: number;
  piloto: string;
  equipe: string;
  numero: number;
  campeao_jogador: boolean;
  posicao: number | null;
  posicao_equipe: number | null;
  pontos: number;
  stats: Stats;
  top3: { piloto: string; equipe: string; pontos: number; vitorias: number; pos: number; jogador: boolean }[];
  evolucao: { round: number; gp: string; pos: number; pontos: number }[];
  melhor_corrida: { gp: string; round: number; pos: number; grid: number | null } | null;
  rival: { piloto: string; equipe: string; pos: number | null; placar: { quali: { voce: number; rival: number }; corrida: { voce: number; rival: number } } } | null;
  momentos: { ano: number; round: number; gp: string; tipo: string; titulo: string; texto: string }[];
  premios: Premio[];
  avaliacao: {
    nota: number;
    veredito: string;
    fala: string;
    fala_autor: string;
    componentes: { metas: number; desempenho: number; companheiro: number };
    metas: { titulo: string; tipo: string; status: string; atual: number | null }[];
    reputacao: { valor: number; nivel: string; anterior: number | null };
  };
  frase_do_ano: { texto: string; manchete: string; gp: string; jornalista: string; veiculo: string } | null;
  coletiva: { tons: Record<Tom, number>; respondidas: number; puladas: number; ajuste_reputacao: number };
  relacoes: Relacao[];
  redes: { inicio: number; fim: number; delta: number; humor_medio: number | null; post_do_ano: SocialPost | null };
  propostas: { equipe: string; tipo: string; papel: string; status: string }[];
  proxima_temporada: boolean;
  vista: boolean;
}

export function compacto(n: number): string {
  if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(1).replace(".", ",")} mi`;
  if (Math.abs(n) >= 1_000) return `${(n / 1_000).toFixed(n >= 100_000 ? 0 : 1).replace(".", ",")} mil`;
  return String(n);
}

// ---------------------------------------------------------------- util

export function lapTime(ms: number | null | undefined): string {
  if (!ms) return "-";
  const m = Math.floor(ms / 60000);
  const s = ((ms % 60000) / 1000).toFixed(3).padStart(6, "0");
  return `${m}:${s}`;
}

export function gap(ms: number | null | undefined): string {
  if (!ms) return "-";
  return `+${(ms / 1000).toFixed(1)}s`;
}
