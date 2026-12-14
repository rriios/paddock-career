# Race Control — Relatório do Projeto

Documento de continuidade. Cole junto do projeto no Claude Code para retomar
o desenvolvimento com todo o contexto. Escrito em Set/2026.

---

## 1. O que é

**Race Control** é uma ferramenta local que captura a telemetria UDP do jogo
**F1 25** (EA/Codemasters) e publica como um "boletim da direção de prova":
resultados, incidentes, análise de corrida, campeonato, cobertura jornalística
gerada e um engenheiro de pista que narra por voz ao vivo.

É um projeto pessoal do Rodrigo, feito para a comunidade/liga dele. Roda no
**Windows**, jogando **career mode offline** contra a IA. Não tem vínculo com
EA/Codemasters.

Filosofia de design que guiou tudo:
- **Nunca inventar dado.** Todo texto (crônica, entrevista, cobertura) é
  ancorado no que foi capturado. Conteúdo gerado é sempre rotulado como ficção.
- **Degradar com elegância.** Sem os áudios do CrewChief, cai na voz do
  Windows; sem resultado, mostra o que tem; banco antigo migra sozinho.
- **Plug-and-play no Windows.** Tudo via `.bat`, sem terminal.

---

## 2. Arquitetura

```
F1 25  --UDP:20777-->  listener.py  -->  SQLite  -->  api.py (FastAPI)  -->  web/index.html
                                                                          -->  web/tv.html (modo TV)
```

- **Captura** (`listener.py`): escuta UDP, parseia pacotes, grava no banco e
  mantém um "estado ao vivo" (tabela `live`) atualizado ~1x/s.
- **Banco** (`db.py`): SQLite com WAL (captura e API escrevem juntos). Migra
  colunas automaticamente em bancos antigos.
- **API** (`api.py`): FastAPI serve o site e os endpoints REST.
- **Site** (`web/index.html`): arquivo único, sem build. Vanilla JS + SVG.
- **Modo TV** (`web/tv.html`): tela cheia para segunda tela/stream.

Formato UDP suportado: **2025**. Ver seção 6 (bug do formato 2026).

---

## 3. Módulos Python (`racecontrol/`)

| Arquivo | Responsabilidade |
| --- | --- |
| `packets.py` | Parser dos pacotes UDP do F1 25 (structs little-endian). Todos os tamanhos validados contra a spec oficial. |
| `appendix.py` | Tabelas de referência: equipes (inclui IDs 2026), pilotos, pistas, tipos de sessão, categorias, pontos, penalidades. |
| `db.py` | Esquema SQLite, migrações, todas as escritas/leituras. |
| `listener.py` | Socket UDP, monta estado da sessão, grava eventos/resultados/voltas/stints/posições/danos, estado ao vivo, aprende mapa da pista. |
| `api.py` | Endpoints REST + serve o site. |
| `narrator.py` | Transforma evento cru em manchete/corpo/severidade (boletim). |
| `press.py` | Coletiva: crônica + entrevistas. Motores: template (offline), Ollama, API OpenAI-compat. |
| `reporters.py` | 4 repórteres fictícios que cobrem a corrida por ângulos diferentes. |
| `simulate.py` | Simulador que gera corrida/sprint/quali falsas para testar sem o jogo. |
| `maps.py` | Lista/apaga traçados de pista aprendidos. |
| `reparar.py` | Conserta resultados antigos sem nome de piloto ou com equipe genérica. |
| `importar_crewchief.py` | Importa os áudios do CrewChief V4 para o engenheiro de voz. |

---

## 4. Funcionalidades (todas implementadas e testadas)

### Captura e boletim
- Eventos ao vivo viram comunicados da direção de prova (mural), com
  severidade (info/aviso/grave/bom) e carimbo visual.
- Resultado final por sessão, com pontos.

### Análise de corrida (por sessão, na página do fim de semana)
- **Gráfico espaguete** de evolução de posições (SVG, legenda clicável).
- **Ritmo volta a volta** dos 5 mais rápidos + **barras de stint** de pneu.
- **Setores e consistência**: melhor S1/S2/S3, volta ideal, desvio padrão.
- **Melhores momentos**: eventos ranqueados por peso.
- **Estratégia**: detecção heurística de undercut/overcut (rotulada como
  indício, não veredito).

### Fins de semana
- Sessões agrupadas por GP (mesma pista + sequência temporal = 1 fim de
  semana). Abas: Treino / Quali / Sprint / Corrida.
- Cada aba adapta o conteúdo: treino sem resultado (só ritmo/setores), quali
  ordena por melhor volta, sprint/corrida com resultado completo.

### Campeonato
- Pilotos e construtores. Soma **corrida + sprint** (sprint com pontuação
  própria top-8, recalculada pelo Race Control, não confiando no valor do jogo).
- Temporadas isoladas (criar nova zera a tabela sem apagar corridas antigas).
- Perfil de piloto: clica no nome, vê etapa a etapa, grid médio vs chegada.

### Recordes
- Volta mais rápida por pista, mais vitórias, maior recuperação, corrida mais
  agitada, mais punições.

### Ao vivo
- **Torre de tempos** atualizada ~1x/s: posição, gap, pneu+idade, dano de asa
  e motor, paradas, punições, safety car.
- **Mapa da pista** aprendido automaticamente (segue o carro do jogador 1
  volta; validado contra o comprimento oficial antes de salvar).
- **Previsão do tempo** até 30min à frente.
- Modo quali: torre ordena por melhor volta, mostra POLE e gap pra pole.

### Modo TV (`/tv`)
- Tela cheia escura para segunda tela/stream.

### Card de resultado
- Botão gera PNG 1080x1350 (canvas) do top 10 para compartilhar.

### Coletiva de imprensa (por corrida)
- Crônica + entrevistas dos pilotos + 4 repórteres com ângulos distintos.
- 3 motores: template (offline, padrão), Ollama local, API OpenAI-compat.
- Tudo rotulado como ficção. Cache no banco; botão "Refazer".

### Engenheiro de pista (voz ao vivo) — VER SEÇÃO 6, TEM BUG PENDENTE
- Na aba Ao vivo, botão liga/desliga. Compara snapshots do `/api/live` e narra
  o que MUDOU (não lê o placar inteiro).
- Voz via Web Speech API (voz do Windows) OU clipes de áudio.
- Suporta importar os áudios do **CrewChief V4**: frases + números + posições,
  com encaixe ("gap de dois vírgula três segundos") na voz do CrewChief.

---

## 5. Scripts .bat (raiz do projeto)

| Script | Função |
| --- | --- |
| `instalar.bat` | Instala dependências Python. |
| `1-captura.bat` | Liga a captura UDP. |
| `2-site.bat` | Sobe o site (uvicorn) e abre no navegador. |
| `testar-sem-jogo.bat` | Roda o simulador (corrida) sem precisar do jogo. |
| `nova-temporada.bat` | Cria/ativa nova temporada. |
| `backup.bat` | Copia o banco para `backups/`. |
| `liberar-firewall.bat` | Libera UDP 20777 e TCP 8000 (admin) — para captura de console PS5/Xbox. |
| `modo-tv.bat` | Abre a tela de transmissão. |
| `redesenhar-mapa.bat` | Apaga traçado de pista para refazer. |
| `reparar-resultados.bat` | Conserta nomes/equipes em resultados antigos. |
| `configurar-ia.bat` | Explica os modos do gerador de texto. |
| `importar-crewchief.bat` | Importa as vozes do CrewChief. |

Detalhes de execução: usa `py` (launcher oficial). Scripts em CRLF, prints sem
acento (evita UnicodeEncodeError no cmp codepage 850).

---

## 6. BUGS E PENDÊNCIAS CONHECIDOS

### 6.1 [PENDENTE - PRIORIDADE] Voz do Windows sai JUNTO com o CrewChief

**Sintoma:** com os áudios do CrewChief importados, o engenheiro toca o clipe
do CrewChief E a voz sintetizada do Windows ao mesmo tempo, sobrepostas.

**Já foi feita uma correção parcial** (trava `concluido` em `engProcessarFila`
no `web/index.html`) que resolveu o disparo duplo de `onerror`+`catch`. Mas o
usuário reporta que AINDA sai a voz do Windows junto.

**Decisão do usuário:** ele NÃO quer fallback para a voz do Windows. Quer
**apenas o CrewChief**, e **silêncio** quando não houver clipe para o evento.

**Solução a implementar (no `web/index.html`):**
Remover a síntese de voz como fallback. Concretamente:
- Na função `engProcessarFila`, todos os caminhos que hoje chamam
  `fallbackSintese()` devem passar a apenas encerrar (`proximo()`), sem
  sintetizar.
- Avaliar adicionar um "modo de voz" (só clipes / só síntese / híbrido) como
  opção, mas o comportamento pedido AGORA é: só clipes, sem Windows.
- Cuidado: `engFalarGap` também tem caminho de síntese quando não há números
  importados — revisar para não falar pelo Windows ali também.
- Funções envolvidas: `engProcessarFila`, `engSintetizar`, `fallbackSintese`,
  `engFalarGap`, `engFalar`, `engFalarSequencia` (todas em `web/index.html`,
  aprox. linhas 315-410).
- O botão inicial "Rádio da equipe ativo" também usa síntese se não houver
  clipe `radio_ativo` — considerar.

**Observação sobre o ambiente:** o container do Claude web reinicia com
frequência e perde `/tmp` e pacotes pip. No Claude Code local isso não é
problema. Testar a lógica de voz com um script Node isolado funciona bem
(stub de `Audio` e `SpeechSynthesisUtterance`).

### 6.2 Formato UDP 2026 (contornado, não resolvido nativamente)

O F1 25 com o 2026 Season Pack usa por padrão o "formato UDP 2026", com
structs diferentes. O parser atual lê o **formato 2025**. Sintoma quando em
2026: pontos e posições saem trocados (ex: pontos vindo como 8-7-6-5...).

**Contorno atual:** o usuário deve deixar **UDP Format = 2025** nas config do
jogo (funciona mesmo com o DLC 2026). O listener avisa no console se detectar
formato != 2025.

**Solução definitiva (não feita):** implementar o parser do formato 2026.
Precisa da spec oficial dos novos structs (a página da EA é JS puro, não deu
para extrair via fetch). Se o Rodrigo baixar o PDF da spec 2026 do fórum EA,
dá para implementar um parser paralelo e detectar o formato pelo
`packet_format` do header.

Os **IDs de equipe 2026 já foram adicionados** ao `appendix.py` (deduzidos dos
dados reais do Rodrigo): 220=Mercedes, 221=Ferrari, 222=Red Bull, 223=Williams,
224=Aston Martin, 225=Alpine, 226=RB, 227=Haas, 228=McLaren, 229=Audi,
230=Cadillac.

### 6.3 Limitações inerentes (não são bugs)

- **Campeonato na carreira:** o Race Control só vê as corridas que o jogador
  disputa ao vivo. As que a IA simula nos bastidores não vêm por telemetria,
  então o campeonato do Race Control diverge do campeonato interno do jogo.
  Ideia futura: "modo carreira" que monta um campeonato paralelo só das
  corridas do jogador (sem tentar espelhar o do jogo).
- **Gráfico de posições** só existe em corrida (jogo não envia em treino/quali).
- **Undercut** é heurístico; erra mais em corrida com muito safety car.
- **Mapa** depende do pacote de movimento; a 20Hz sai bom.

---

## 7. Histórico de bugs já resolvidos (para não repetir)

- **LapData struct** tinha 1 byte a mais no format string → corrigido.
- **Resultados como "Carro #N"** sem nome: a sessão trocava de UID entre
  corrida e tela de resultado, e a gravação lia nomes da memória (vazia).
  Corrigido: agora busca nomes no banco como reserva. `reparar.py` conserta
  os antigos.
- **Equipes "Equipe 22X"** após update 2026: IDs novos não mapeados. Corrigido
  no `appendix.py`; `reparar.py` re-resolve os antigos.
- **trackId int8**: usar 250 como pista fictícia do simulador estourava (int8
  max 127). Trocado para 99.
- **Mapa "bola"**: o simulador gravava um oval como se fosse Interlagos (mesmo
  track_id). Corrigido: simulador usa pista fictícia 99; validação de
  comprimento antes de salvar.
- **Perda de pacote UDP**: buffer do socket pequeno. Aumentado para 4MB.
- **Faixa "SEM SAFETY CAR"** aparecia porque `0` traduzia para string truthy.
- **Áudio duplo (parcial)**: trava `concluido` — mas ver 6.1, ainda pendente.

---

## 8. Como rodar (desenvolvimento)

```bash
pip install -r requirements.txt           # fastapi, uvicorn
python -m racecontrol.listener            # terminal 1: captura
python -m racecontrol.api                 # ou: uvicorn racecontrol.api:app --port 8000
python -m racecontrol.simulate corrida    # gera corrida de teste (tb: sprint, quali)
```

Site em http://localhost:8000 . Banco: `racecontrol.db` (WAL) na raiz.

Simulador tem 3 modos: `corrida` (padrão), `sprint`, `quali`.

Teste de UI: dá para usar Playwright headless (chromium) para validar que a
página carrega sem erro de JS e capturar screenshots.

---

## 9. Próximas ideias (backlog)

1. **[prioridade] Resolver 6.1** — engenheiro só com voz do CrewChief.
2. Parser nativo do formato UDP 2026.
3. "Modo carreira": campeonato paralelo só das corridas do jogador.
4. Comparação direta entre dois pilotos (delta volta a volta).
5. Plugar ElevenLabs para resumo pós-corrida com voz humana (o gancho de
   fila de fala já existe).
6. Bot que publica o boletim num grupo (o usuário descartou Discord por ora).

---

## 10. Contexto do CrewChief (para a seção 6.1)

Os áudios do CrewChief V4 ficam em
`%LOCALAPPDATA%\CrewChiefV4\Sounds\voice\<categoria>\<evento>\N.wav`.
Cada evento é uma pasta com variações (1.wav, 2.wav...). O importador
(`importar_crewchief.py`) copia as variações das frases mapeadas para
`web/audio/<chave>_N.wav`, os números/posições para `web/audio/num/`, e gera
`web/audio/crewchief_index.json` que o site lê.

Categorias úteis já mapeadas: flags, mandatory_pit_stops, penalties, position
(p1..p56), numbers (gaps com decimais), opponents, lap_times, lap_counter,
damage_reporting, timings, push_now.

**Licença:** os áudios do CrewChief são para uso dentro do CrewChief. Uso
pessoal na máquina do Rodrigo é ok. NÃO empacotar/redistribuir os áudios com
o projeto — cada pessoa roda o importador e copia os seus. O zip distribuído
vai sempre SEM áudios (só o `LEIA-ME.txt` e o importador).
