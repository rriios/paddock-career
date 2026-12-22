# Paddock

Modo carreira para o **F1 25** no PC, montado pela telemetria UDP do jogo. App
desktop para Windows (Tauri) com o **Race Control** embutido.

> Projeto pessoal, sem vínculo com EA, Codemasters ou Formula 1.

## O que faz

- **Hub de carreira:** continuar, nova carreira (temporada 2025 ou 2026),
  carregar save, configurações. Navega por teclado ou controle.
- **Race Weekend automático:** o app detecta o F1 25, liga a captura e liga
  quali, sprint e corrida à etapa atual da carreira sozinho.
- **Campeonato da carreira:** pilotos e construtores só com as corridas que
  você jogou. Etapa sem telemetria pode ser lançada à mão ou pulada.
- **Desafios por etapa** com meta ajustada ao seu ritmo, **palpites**
  (pole, pódio, volta rápida), **recordes** e **21 conquistas**.
- **Overlay no jogo:** painel transparente por cima do F1 25 com posição,
  gap, pneu e desafios ao vivo. Atalho `Ctrl+Shift+O`.
- **Engenheiro no overlay:** mede desgaste de pneu e consumo de combustível a
  cada volta e mostra em que volta o pneu chega no limite (configurável), a
  janela de pit que o próprio jogo sugere e se o combustível fecha a corrida,
  com aviso e meta de consumo quando não fecha.
- **Botões do volante:** mapeie no jogo um botão como "UDP Action" (1 a 12) e
  use para mostrar/esconder o overlay e trocar a página dele, sem teclado.
- **Briefing da etapa:** previsão do tempo (com o jogo na pista), meta da
  equipe, seu histórico e melhor volta na pista, última estratégia usada ali,
  quem está logo à frente e atrás no campeonato, desafios e palpite.
- **Notícias e rumores:** a cada etapa saem manchetes com o que a telemetria
  capturou (vencedor, líder, duelo de companheiros, piloto sob pressão,
  matemática do título, retrospectiva) e rumores de mercado de três veículos
  fictícios com confiabilidade diferente. O Paddock não troca ninguém de
  equipe: quando o grid do jogo muda, vira notícia "OFICIAL" e os rumores são
  marcados como confirmados ou não. Reuniões secretas e propostas do jogo
  (que não saem pelo UDP) podem ser registradas no botão "Aconteceu no jogo".
- **Temporada (Pacote 2):**
  - **Rival:** a partir da 2ª corrida, o piloto da IA mais perto de você na
    tabela (o companheiro não conta). Placar de quali e corrida, rival no
    overlay e no briefing; troca quando ele fica 4+ posições longe.
  - **Metas da equipe:** uma principal (posição no campeonato pelo nível do
    carro) e duas bônus, com "no ritmo" durante o ano.
  - **Reputação 0-100:** resultado x carro, duelo com o companheiro, metas e
    disciplina; carrega de uma temporada para a outra.
  - **Contratos:** no fim do ano chegam propostas como e-mail do empresário
    (salário fictício, anos, 1º/2º piloto). Assinar no Paddock é opcional. A
    troca é feita no jogo: o Paddock detecta pela telemetria (Participants)
    quando você aparece no carro novo em uma etapa da carreira, registra e
    publica a notícia oficial. Assinou e não foi = quebra de contrato.
    Detecção errada (corrida rápida na mesma pista) pode ser desfeita.
  - **Dificuldade da IA por pista:** compara seu ritmo puro com a meta da
    equipe na última quali/corrida ali. Calibra com os seus próprios dados
    (% da volta por nível) quando você corre em 2 dificuldades diferentes.
- **Coletiva de imprensa:** depois de cada corrida, jornalistas fictícios fazem
  até 3 perguntas montadas com o que aconteceu (resultado, punição, duelo com o
  companheiro, campeonato, rumor sobre você, rival). Cada resposta tem um tom
  (diplomática, confiante, polêmica) e mexe na reputação, vira manchete nas
  Notícias, pode abrir rumor de mercado e repercute nas redes. Faltar custa
  reputação.
- **Redes sociais fictícias ("Arquibancada"):** torcedores, páginas, jornalistas,
  equipes e pilotos reagem ao resultado e às suas declarações. Seu perfil ganha
  ou perde seguidores com resultados, título e polêmicas, e leva os seguidores
  para a temporada seguinte. Tem "Em alta" com as hashtags da etapa.
- **Hall da fama:** a história do piloto em todas as temporadas da carreira
  (títulos, vitórias, pódios, poles, temporada a temporada, equipes),
  recordes (sequências, melhor campeonato, maior recuperação, pista favorita) e
  momentos marcantes (estreia, primeiras vezes, hat-tricks, remontadas, trocas
  de equipe, frases polêmicas). Também mostra todas as carreiras juntas.
- **Saves exportáveis** em `.json` (levam junto a telemetria das sessões).
- **Configura a telemetria do jogo** sozinho (arquivo de config do F1 25,
  com backup).
- **Race Control:** tela própria no menu, funciona até sem carreira ativa.
  *Ao vivo* tem torre, mapa, clima, danos e direção de prova. *Fins de semana*
  tem resultado, melhores momentos, evolução de posições, estratégia, ritmo e
  setores de cada sessão; uma etapa do Calendário abre direto a análise dela.
- **Exportar o fim de semana:** em *Fins de semana*, "Exportar tudo em texto" junta
  todas as sessões num texto só (resultados, voltas, setores, pneus, posições, clima,
  dano e direção de prova), pronto para copiar ou salvar em .txt.
- **Modo TV:** janela separada, em tela cheia no monitor que você escolher (ou
  em janela, com um monitor só). `Esc` fecha. Na quali mostra a diferença para a
  melhor volta; as cores das equipes são as que o jogo mandou, mod incluso.
  - **Campeonato ao vivo:** a tabela se a corrida acabasse com as posições de
    agora, na TV e na terceira página do overlay. Punição de tempo ainda não
    cumprida não entra na conta.
  - **Destaques automáticos:** brigas a menos de 1 s, seu rival, paradas, volta
    mais rápida, punições e abandonos.
  - **Antes e depois:** grid, previsão e rival até a largada; pódio, manchetes e
    movimento no campeonato por 30 minutos depois da bandeirada.
- **Rádio do engenheiro:** fala na corrida com os áudios importados do seu
  CrewChief (Configurações). Sem áudio para o aviso, fica em silêncio; nunca usa
  voz sintetizada. Vem desligado, para não falar junto com o CrewChief.
- O painel antigo do Race Control continua em Configurações para gerar o card da
  corrida e configurar o gerador de texto.

## Limites (de verdade)

- O F1 25 no PC usa o anticheat **EA Javelin**. O overlay é uma janela
  transparente por cima do jogo, sem injeção. Funciona com o jogo em **tela
  cheia sem borda**; em tela cheia exclusiva o Windows não deixa nada por cima.
- O jogo não manda pela telemetria as corridas que a IA simula nem o save da
  carreira dele. A carreira do Paddock é paralela e só conta o que foi capturado.
- Telemetria nos **formatos UDP 2026** (padrão do 2026 Season Pack, até 24
  carros) e **2025**. Outros formatos (2024, 2023) são ignorados com aviso na
  tela de Configurações, pra não gravar dado errado.

## Quando um GP é concluído (e o que acontece no restart)

- O GP conclui quando o jogo manda a **classificação final**: bandeirada ou
  abandono de verdade. O restart só manda o aviso de fim de sessão, sem
  classificação, e por isso não conclui nada.
- O jogo troca o ID da sessão a cada restart. O Paddock junta todas as
  tentativas no mesmo fim de semana e mostra só a que vale, com o número de
  reinícios. As tentativas continuam no banco; nada é apagado.
- Abandonou, o resultado foi gravado e você reiniciou a corrida em seguida: a
  etapa reabre e o resultado novo substitui o abandono. Corrida completada até
  o fim não é substituída.

A regra está em `backend/racecontrol/fimdesemana.py`.

## Mods: equipes, pilotos e pistas do jogo

O save da carreira do F1 25 é um binário fechado, sem especificação pública, e
o Paddock não lê nem mexe nele. O que vem do jogo é a telemetria: a cada sessão
chegam o ID da pista e, por carro, o ID da equipe, o nome do piloto, o número e
as cores da pintura. O nome da equipe e o calendário não vêm.

- O Paddock aprende o grid pelas sessões (tabelas `game_teams` e
  `game_tracks`). Equipe ou pista de mod com ID desconhecido aparece como
  "Equipe 231" / "Pista 45" e ganha nome em Configurações › Equipes e pistas do
  jogo. O nome vale no app inteiro, inclusive nas corridas já gravadas.
- Piloto da IA com ID conhecido usa o nome completo da tabela oficial; se o
  jogo manda outro nome para aquele ID (mod trocou o piloto), vale o do jogo.
- Nova carreira: grid "Do jogo" (última sessão completa vista) ou o oficial do
  ano; calendário montado a partir do ano (tirar, pôr, reordenar, sprint) ou
  **livre** (cada fim de semana numa pista nova vira etapa; a temporada acaba
  quando o jogador encerra). O calendário das etapas que ainda não aconteceram
  pode ser editado na aba Calendário.
- Carreira com grid do jogo: equipe nova que aparecer nas sessões entra no
  grid sozinha, e a próxima temporada leva grid e calendário adiante.

## Usando junto com SimHub, CrewChief e outros programas de telemetria

O F1 25 manda a telemetria pra **um** IP e **uma** porta. Dois programas não
dividem a mesma porta UDP: no Windows, quando os dois tentam (com
`SO_REUSEADDR`), cada pacote vai pra só um deles, sem regra, e todo mundo
funciona pela metade. Era isso que fazia o Paddock e os outros mods brigarem.

Agora o Paddock abre a porta em modo **exclusivo**: ou ela é dele, ou ele avisa
na hora em Configurações › Telemetria qual programa está segurando a porta. E
ele **repassa** uma cópia exata de cada pacote pra quantas portas você quiser.

Montagem recomendada (tudo no mesmo PC):

| Programa | Porta |
| --- | --- |
| F1 25 (Telemetria UDP) | manda pra `127.0.0.1:20777` |
| Paddock | escuta `20777`, campo "Repassar" = `20778, 20779` |
| SimHub (configuração do jogo F1 25 dentro dele) | `20778` |
| CrewChief (porta UDP do F1 nas propriedades) | `20779` |

Regras: cada programa numa porta diferente, só o Paddock na porta que o jogo
usa, e o mesmo número de porta no repasse do Paddock e no outro programa.
Outro PC na rede (ex.: um tablet de dashboard): use `ip:porta` no repasse.

### Alternativa: compartilhar a porta (modo broadcast)

Em Configurações › Telemetria, **Compartilhar porta (modo broadcast)** faz o
Paddock dividir a porta com os outros programas em vez de prendê-la só pra ele.
Pra isso funcionar:

1. No jogo, ligue **UDP Broadcast** (o IP deixa de importar; "Configurar
   automaticamente" faz isso quando a opção está ligada).
2. Todos os programas na mesma porta (ex.: 20777).
3. Os outros programas também precisam abrir a porta em modo compartilhado. Se
   algum prende a porta só pra ele, o Paddock avisa e aí o caminho é o repasse.

Sem o broadcast, compartilhar não resolve: o Windows entrega cada pacote
unicast pra um programa só, e todos perdem dado. Por isso o padrão continua
sendo porta exclusiva + repasse.

Se preferir que outro programa fique na porta do jogo e repasse pro Paddock
(SimHub tem repasse próprio), mude a porta do Paddock em Configurações pra que
ela bata com a porta de saída dele. Mudar a porta ou o repasse vale na hora,
sem reiniciar o app.

## Estrutura

```
backend/   Python: Race Control (captura UDP, banco, API) + modo carreira
  racecontrol/career.py       regras da carreira (ligação, desafios, palpites...)
  racecontrol/news.py         notícias, rumores e confirmação pelo grid real
  racecontrol/season.py       rival, metas, reputação, contratos, dificuldade da IA
  racecontrol/coletiva.py     coletiva de imprensa pós-corrida
  racecontrol/social.py       rede social fictícia e seguidores
  racecontrol/halldafama.py   hall da fama (todas as temporadas e carreiras)
  racecontrol/career_api.py   endpoints /api/careers, /api/career/*, /api/system/*
  racecontrol/system.py       leitura/ajuste da telemetria do F1 25
  paddock_backend.py          processo único: captura + API + sync da carreira
  paddock-backend.spec        PyInstaller -> sidecar .exe
app/       Tauri 2 + React
  src/                        telas (hub, nova carreira, carreira, overlay)
  src-tauri/src/lib.rs        sidecar, overlay, detecção do jogo, atalho global
```

## Desenvolvimento

```bash
# backend
cd backend
pip install -r requirements.txt pytest
python -m pytest -q tests
python paddock_backend.py --data-dir ./dados-dev      # API em 127.0.0.1:47820
python -m racecontrol.simulate corrida                # corrida falsa via UDP (formato 2026)
python -m racecontrol.simulate corrida 2025           # mesma coisa no formato 2025

# interface no navegador (sem compilar o app)
cd app && npm install && npm run dev                  # http://localhost:1420
#   atalhos: #/career/palpites, #/settings, #/overlay

# app completo (Windows)
cd backend && pyinstaller paddock-backend.spec
copy dist\paddock-backend.exe ..\app\src-tauri\binaries\paddock-backend-x86_64-pc-windows-msvc.exe
cd ..\app && npx tauri build
```

Para testar a carreira com o simulador, ligue em Configurações
"Simulador conta na carreira".

## Build e release

O GitHub Actions (`.github/workflows/build.yml`) roda os testes, empacota o
backend, compila o app e publica o instalador `.exe` como artefato. Uma tag
`v*` publica uma release.
