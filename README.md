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
- O painel completo do **Race Control** (boletim, mapa ao vivo, coletiva,
  modo TV) continua disponível em Configurações.

## Limites (de verdade)

- O F1 25 no PC usa o anticheat **EA Javelin**. O overlay é uma janela
  transparente por cima do jogo, sem injeção. Funciona com o jogo em **tela
  cheia sem borda**; em tela cheia exclusiva o Windows não deixa nada por cima.
- O jogo não manda pela telemetria as corridas que a IA simula nem o save da
  carreira dele. A carreira do Paddock é paralela e só conta o que foi capturado.
- Telemetria no **formato UDP 2025** (vale também com o pacote 2026).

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
python -m racecontrol.simulate corrida                # corrida falsa via UDP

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
