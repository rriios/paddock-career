# Race Control

Captura o que acontece dentro do F1 25 e publica como boletim da direcao de
prova: punicoes, toques, safety car, abandonos, volta mais rapida e o
resultado final de cada corrida.

Funciona em qualquer modo do jogo, inclusive career offline — nao depende de
multiplayer nem de exportar CSV.

```
F1 25  --UDP-->  captura  -->  banco  -->  site
```

---

## Comeco rapido

**1.** Instale o Python em <https://www.python.org/downloads/>.
Na primeira tela do instalador, **marque "Add python.exe to PATH"** — sem isso
os scripts nao acham o Python.

**2.** Descompacte esta pasta em algum lugar fixo (`C:\race-control`, por
exemplo). Nao rode de dentro do .zip.

**3.** Duplo clique em **`instalar.bat`**

**4.** Duplo clique em **`testar-sem-jogo.bat`** — ele simula uma corrida em
Interlagos e abre o site. Se aparecer o boletim com punicoes e safety car,
esta tudo funcionando.

Depois disso, o uso normal e:

| Arquivo | O que faz |
| --- | --- |
| `1-captura.bat` | Escuta o jogo. Deixe aberto enquanto joga. |
| `2-site.bat` | Sobe o site e abre no navegador. |
| `testar-sem-jogo.bat` | Corrida falsa, pra testar sem largar 20 voltas. |
| `nova-temporada.bat` | Zera o campeonato sem apagar as corridas antigas. |
| `modo-tv.bat` | Abre a tela de transmissao no navegador. |
| `redesenhar-mapa.bat` | Apaga um tracado aprendido pra ele ser refeito. |
| `reparar-resultados.bat` | Recupera nomes de piloto em resultados antigos. |
| `configurar-ia.bat` | Explica os modos do gerador de texto. |
| `importar-crewchief.bat` | Copia as vozes do CrewChief pro engenheiro. |
| `backup.bat` | Copia o banco pra pasta `backups`. |
| `liberar-firewall.bat` | So se voce jogar no PS5/Xbox. Veja abaixo. |

As janelas pretas ficam abertas de proposito — sao o programa rodando. Fechar
a janela para o programa.

---

## O que o site tem

**Ao vivo** — torre de tempos durante a corrida: posicao, gap pro lider, pneu
e idade dele, dano de asa e motor, paradas, punicoes pendentes e faixa de
safety car. Vem junto a **previsao do tempo** ate 30 minutos a frente (chance
de chuva, temperatura de pista) e o **mapa da pista** com os carros andando em
tempo real. Atualiza a cada 1,5s. Quando nao tem nada rolando, a aba fica
quieta.

**Mural** — todo incidente de todas as sessoes em ordem, formato boletim.

**Fins de semana** — as sessoes ficam agrupadas por GP. Cada fim de semana
reune treino, quali, sprint e corrida da mesma pista, com abas pra alternar
entre elas. Treino mostra ritmo e setores; quali mostra a classificacao por
melhor volta; sprint e corrida abrem com resultado final, **grafico de evolucao de
posicoes** (clique nos nomes da legenda pra destacar um piloto), **ritmo volta
a volta** dos cinco mais rapidos, **barras de stint** mostrando a estrategia de
pneu de cada um, **setores e consistencia**, e os comunicados daquela corrida.

**Recordes** — volta mais rapida por pista somando todas as temporadas, mais
vitorias, maior recuperacao numa corrida, corrida mais agitada e quem mais
tomou punicao.

**Coletiva de imprensa** — dentro de cada corrida, o botao "Coletiva" gera uma
cobertura completa: uma cronica da prova, quatro **reporteres** cobrindo a
corrida por angulos diferentes, e falas dos principais pilotos. Tudo a partir
do que foi capturado. O texto e ficcao montada sobre os dados reais, e a tela
deixa isso explicito: nem os reporteres nem as falas sao de pessoas reais.
Fica salvo pra nao regerar a cada visita, e o "Refazer" sorteia outra versao.

Os quatro reporteres sao personas ficticias, cada uma com sua pauta:
- **Reporter de pista** — a emocao: vencedor, disputa pelo podio, decepcoes
- **Comentarista de analise** — a estrategia: paradas, undercut, ritmo
- **Setor de direcao de prova** — os incidentes: toques, punicoes, safety car
- **Reporter de bastidores** — as equipes: recuperacoes, quedas, briga por pontos

Como olham a mesma corrida por lentes diferentes, os textos se complementam em
vez de repetir. Os nomes sao inventados de proposito, pelo mesmo motivo que as
entrevistas nao se passam por falas de pilotos reais.

**Perfil do piloto** — clique em qualquer nome na tabela do campeonato:
pontos, vitorias, podios, grid medio contra chegada media, ganho medio de
posicoes, punicoes, abandonos e o resultado etapa a etapa.

**Engenheiro de pista (voz)** — na aba Ao vivo tem o botao "Engenheiro". Ligado,
ele narra por voz o que acontece na corrida em tempo real, estilo radio da
equipe: sua posicao e gap, entrada e saida de boxes, punicoes, safety car,
abandonos, novo lider e danos. Prioriza o que e seu e fura a fila pra avisos
urgentes. Usa a voz do proprio Windows pelo navegador — nao instala nada,
funciona offline e sem custo. Como e o navegador que fala, funciona tambem no
modo TV numa segunda tela. O botao precisa de um clique pra ligar (navegadores
exigem interacao do usuario antes de tocar audio). Se a voz sair em ingles,
instale uma voz em portugues em Configuracoes do Windows > Hora e idioma > Voz.

**Modo TV** — em `http://localhost:8000/tv`, ou pelo botao na aba Ao vivo.
Tela cheia escura com torre de tempos, mapa e comunicados, sem menu nenhum.
Feita pra segunda tela, TV da sala ou pra jogar num stream.

**Campeonato** — pontuacao de pilotos e construtores, com vitorias, podios,
poles, abandonos e punicoes. Conta **corrida e sprint**: treino e quali nao
entram. Os pontos da sprint usam a tabela certa dela (top 8: 8-7-6-5-4-3-2-1),
recalculada pelo Race Control em vez de confiar no valor do jogo.

**Card de resultado** — dentro de cada corrida tem o botao "Gerar card", que
baixa um PNG 1080x1350 com o top 10 pra jogar no grupo ou nos stories.

### O que funciona em cada tipo de sessao

Cada sessao do jogo manda um conjunto diferente de dados, entao o Race Control
se adapta:

| Recurso | Treino | Quali | Sprint | Corrida |
| --- | :---: | :---: | :---: | :---: |
| Torre ao vivo | sim | sim (por volta) | sim | sim |
| Ritmo e setores | sim | sim | sim | sim |
| Mapa e clima | sim | sim | sim | sim |
| Grafico de posicoes | nao | nao | sim | sim |
| Resultado e pontos | nao | grid | sim | sim |
| Coletiva e card | nao | nao | sim | sim |
| Entra no campeonato | nao | nao | sim | sim |

No **treino** nao ha resultado nem pontos, entao nada de campeonato, coletiva
ou card — mas ritmo, setores, mapa e clima funcionam pra analisar o carro.

Na **quali** a torre ao vivo troca de comportamento: ordena por melhor volta,
mostra "POLE" pro mais rapido e o gap de cada um pra pole, em vez do gap de
corrida. Grafico de posicoes nao aparece porque o jogo nao envia esse dado em
classificacao.

A **sprint** funciona como uma corrida completa, so que com a pontuacao
propria dela e entrando no campeonato junto com a corrida principal.

### Setores e consistencia

A tabela de setores mostra o melhor S1, S2 e S3 de cada piloto, com o melhor
da sessao em roxo. **Ideal** soma os tres melhores setores do piloto mesmo
vindos de voltas diferentes, e **Perde** e a diferenca pra melhor volta real —
quanto ficou na mesa. **Desvio** e o desvio padrao das voltas dentro de 107% da
melhor: numero baixo significa piloto metronomo, alto significa uma volta
rapida e varias irregulares. O corte de 107% existe pra pit stop e safety car
nao estragarem a conta.

### Mapa da pista

O mapa e aprendido sozinho: na primeira vez que voce roda uma corrida num
circuito, a captura segue o seu carro por uma volta inteira e guarda o
tracado. Da segunda vez em diante ele ja aparece pronto.

Antes de salvar, o tracado passa por uma conferencia: o comprimento medido
tem que bater com o comprimento oficial que o proprio jogo informa, com
tolerancia de 15% pra menos e 25% pra mais. Volta com rodada, flashback ou
saida de pista gera um desenho fora dessa faixa e e descartada — a captura
avisa no console e tenta de novo na volta seguinte.

Se o desenho sair errado mesmo assim, rode o **`redesenhar-mapa.bat`**: ele
lista o que ja foi aprendido, voce escolhe qual apagar, e a proxima corrida
naquela pista redesenha do zero. Pela linha de comando e
`py -m racecontrol.maps` pra listar e `py -m racecontrol.maps --apagar 16`
pra apagar.

A corrida de teste do `testar-sem-jogo.bat` roda num "Circuito de Teste"
ficticio, entao ela nunca sobrescreve o mapa de uma pista de verdade.

### Danos

A captura acompanha asa, assoalho, cambio, motor e falhas de DRS/ERS de todo
mundo. Quando um dano cruza um limiar relevante, vira comunicado no boletim —
"Fulano danificou a asa dianteira", "Ciclano esta com o motor no limite". Cada
limiar dispara uma vez por piloto por corrida, senao o mural viraria spam.

### Melhores momentos e estrategia

Cada corrida ganha um resumo com os momentos que a definiram. Os comunicados
sao ranqueados por peso — bandeira vermelha e abandono valem mais que uma
ultrapassagem comum — e os melhores entram em ordem cronologica.

Junto vem a leitura de **undercut e overcut**. O jogo nao avisa quando um
acontece; o Race Control deduz cruzando a volta de cada parada (tirada do fim
de cada stint) com a troca de posicao depois dela. Se A para antes de B,
estava atras, e aparece na frente depois que B tambem parou, isso e um
undercut. Safety car, abandono e punicao tambem mudam posicao, entao o site
rotula como indicio e nao como veredito.

### Gerador de texto

A coletiva funciona em tres modos, configuraveis na aba Mural pelo botao
"Configurar gerador de texto":

- **Template** (padrao) — escreve por combinacao de frases, offline e na hora.
  Nao precisa de nada instalado. As falas variam com o humor do piloto (quem
  venceu nao fala como quem bateu) e com os fatos da corrida (punicao,
  abandono, undercut).
- **Ollama** — usa um modelo de IA rodando no seu proprio PC. Instale de
  ollama.com, rode `ollama pull llama3.1:8b`, e escolha Ollama na tela. Texto
  mais natural, tudo local, sem mandar nada pra fora.
- **API externa** — qualquer servico no formato da OpenAI. Voce informa URL,
  chave e modelo.

Nos tres casos a instrucao ao modelo e a mesma: usar somente os fatos da ficha
da corrida, sem inventar. Se a IA estiver fora do ar, o sistema cai
automaticamente no template. A chave da API fica so no `config.json` da sua
maquina, nunca aparece no site.

### Por que rotular como ficcao

Os pilotos da IA tem nome de gente real. Uma fala inventada do Leclerc, se
repostada sem contexto, vira algo que ele nao disse. Por isso toda cronica e
entrevista aparece com aviso na tela e cada fala leva o selo "coletiva". E
divertido pra liga, mas nao se passa por declaracao real.

### Temporadas

O campeonato e por temporada. Quando voce comeca uma nova, as corridas
anteriores continuam gravadas e visiveis — so saem da conta da tabela atual.
Da pra criar pelo botao no site ou pelo `nova-temporada.bat`, e o seletor no
topo do campeonato deixa voltar pra qualquer temporada anterior.

---

## Ligar a telemetria no jogo

No F1 25: **Opcoes -> Configuracoes -> Telemetria UDP**

| Opcao | Valor |
| --- | --- |
| UDP Telemetry | Ligado |
| UDP Broadcast | Desligado |
| UDP IP Address | `127.0.0.1` |
| UDP Port | `20777` |
| UDP Send Rate | 20Hz |
| UDP Format | **2025** |

O formato precisa ser 2025 — este parser segue a spec desse ano. Em 2024 ou
2023 os dados chegam desalinhados e nada aparece.

**Jogando com o 2026 Season Pack?** O DLC de 2026 usa por padrao o formato UDP
"2026", que tem um layout de pacote diferente e faz os resultados sairem
errados (pontos e posicoes trocados). O Race Control le o formato **2025**, que
o jogo continua oferecendo mesmo com o DLC instalado. Entao, mesmo jogando a
temporada 2026, deixe **UDP Format em 2025** nas configuracoes de telemetria.
Os pilotos e equipes de 2026 aparecem normalmente; so o formato do pacote que
volta pro layout que o Race Control entende. A captura avisa no console se
detectar um formato diferente de 2025.

### Jogando no PS5 ou Xbox

Mudam duas coisas:

1. No campo **UDP IP Address**, em vez de `127.0.0.1`, coloque o IP do PC que
   vai rodar a captura. Pra descobrir: abra o `cmd`, digite `ipconfig` e
   procure o **Endereco IPv4** (comeca com `192.168.`).
2. Rode **`liberar-firewall.bat` como administrador** (botao direito ->
   Executar como administrador). O Windows bloqueia conexao vinda de fora por
   padrao, e o console conta como "de fora".

Console e PC precisam estar na mesma rede.

### Editando o XML direto (opcional)

Se preferir mexer no arquivo em vez do menu:

```
%USERPROFILE%\Documents\My Games\F1 25\hardwaresettings\hardware_settings_config.xml
```

Procure a tag `<udp ... />`. So lembre que o jogo sobrescreve isso toda vez que
voce salva as configuracoes pelo menu — mexer pelo menu e mais seguro.

---

## Compartilhando com a galera

O site ja sobe em `0.0.0.0`, entao qualquer PC ou celular na sua rede acessa
por `http://SEU-IP:8000` (o mesmo IP do `ipconfig`). Precisa do
`liberar-firewall.bat` pra isso funcionar.

Pra abrir pra internet sem mexer no roteador, o caminho mais facil e o
Cloudflare Tunnel:

```
cloudflared tunnel --url http://localhost:8000
```

Ele devolve uma URL publica temporaria. Pra algo permanente, hospedar a API
num VPS barato e o proximo passo.

---

## Se der problema

**"py nao e reconhecido como um comando"**
O Python nao entrou no PATH. Reinstale marcando a caixinha, ou use a opcao
"Modify" do instalador.

**O site abre mas fica vazio**
A captura precisa estar rodando *e* voce precisa estar numa sessao no jogo.
Menu principal nao manda telemetria — tem que estar na pista.

**Nao aparece nada mesmo com o jogo rodando**
Confira o UDP Format em 2025. Depois confira se so tem *uma* coisa escutando a
porta 20777 — SimHub, F1Laps e afins brigam pela mesma porta. Feche os outros
ou mude a porta nos dois lados.

**Console nao chega no PC**
Firewall. Rode o `liberar-firewall.bat` como administrador.

**Nomes de piloto estranhos em sessao online**
Esperado: o jogo manda o ID da Steam nesses casos. Em career offline contra a
IA, os nomes vem da tabela oficial e ficam certinhos.

**Equipes aparecem como "Equipe 228", "Equipe 221"...**
Acontece depois que o jogo atualiza o grid (como no update de 2026) e traz IDs
de equipe que a sua versao do Race Control ainda nao conhecia. Baixe a versao
mais nova e rode o **`reparar-resultados.bat`** — ele re-resolve as equipes das
corridas ja gravadas a partir do ID que ficou salvo.

**Resultado aparece como "Carro #1", "Carro #2"...**
A classificacao final foi gravada antes dos nomes estarem prontos — costuma
acontecer quando a captura comeca com a corrida ja em andamento. Os nomes
ficam salvos na sessao, entao rode o **`reparar-resultados.bat`** que ele
reconstroi sem voce precisar correr de novo. Pra evitar de vez, ligue a
captura antes de entrar na sessao (ainda no menu ou na garagem).

---

## O que cada arquivo faz

| Arquivo | Responsabilidade |
| --- | --- |
| `racecontrol/packets.py` | Desempacota os bytes UDP conforme a spec do F1 25 |
| `racecontrol/appendix.py` | Traduz IDs (equipe 2 = Red Bull, infracao 17 = pit speeding) |
| `racecontrol/narrator.py` | Transforma evento cru em manchete e texto |
| `racecontrol/db.py` | Esquema e escrita no banco |
| `racecontrol/listener.py` | Socket UDP, junta tudo e grava |
| `racecontrol/api.py` | Endpoints REST pro site |
| `racecontrol/simulate.py` | Corrida falsa pra testes |
| `web/index.html` | O site (arquivo unico, sem build) |

O banco e um arquivo so, `racecontrol.db`, criado na raiz do projeto. Pra
zerar tudo, e so apagar — ele se recria sozinho. Pra guardar a temporada,
copie esse arquivo.

## Endpoints

| Rota | Retorna |
| --- | --- |
| `/api/live` | Retrato da corrida agora: torre, clima, mapa, danos |
| `/api/tracks/{id}/map` | Tracado aprendido de uma pista |
| `/api/records` | Hall de recordes |
| `/api/feed?limit=50` | Ultimos comunicados de todas as sessoes |
| `/api/sessions` | Lista de sessoes gravadas |
| `/api/weekends` | Sessoes agrupadas por fim de semana (GP) |
| `/api/sessions/{uid}` | Uma corrida com eventos e resultado |
| `/api/sessions/{uid}/positions` | Posicao de cada piloto em cada volta |
| `/api/sessions/{uid}/pace` | Tempos de volta e stints de pneu |
| `/api/sessions/{uid}/sectors` | Setores, volta ideal e consistencia |
| `/api/standings?season_id=` | Campeonato de pilotos e construtores |
| `/api/seasons` | Temporadas cadastradas |
| `/api/drivers` | Pilotos com corrida na temporada |
| `/api/drivers/{nome}` | Perfil completo de um piloto |
| `/api/sessions/{uid}/strategy` | Undercuts e overcuts detectados |
| `/api/sessions/{uid}/highlights` | Melhores momentos da corrida |
| `/tv` | Modo transmissao |
| `/api/sessions/{uid}/press` | Cronica e entrevistas (POST gera, GET le) |
| `/api/ia` | Configuracao do gerador de texto |
| `/api/sessions/{uid}/story-prompt` | Prompt pronto pra gerar a materia num LLM |
| `/api/docs` | Documentacao interativa |

## Gerando materia com IA

O narrador atual e template puro — roda offline e e instantaneo. Se quiser
texto mais solto, `/api/sessions/{uid}/story-prompt` devolve um prompt montado
com os fatos da corrida, pronto pra mandar pro Ollama local ou pra API que
voce preferir. A instrucao ja pede pra usar so os eventos listados, o que
segura bastante a invencao de detalhe.

## Limitacoes conhecidas

- **UDP nao garante entrega.** Um pacote de evento perdido e um comunicado que
  nunca chega. Cabo de rede em vez de Wi-Fi praticamente elimina isso.
- **Flashback**: o jogo emite `FLBK` mas os eventos ja gravados continuam no
  banco. Se voce usa flashback muito, o boletim pode registrar coisa que voce
  desfez.
- **Uma corrida por vez.** Pra liga com varios pilotos gravando ao mesmo
  tempo, cada um precisa rodar a captura local e mandar pra uma API central —
  isso ainda nao esta implementado.
- **A torre ao vivo e por polling, nao push.** O site pergunta ao servidor a
  cada 1,5s em vez de receber atualizacao instantanea. Na pratica nao da pra
  perceber, e evita a complicacao de WebSocket.
- **Gaps sao os do jogo.** O F1 25 manda o delta pro lider ja calculado; ele
  congela sob safety car e em volta de pit, igual acontece na TV.
- **Grafico de posicoes so aparece em corrida.** O pacote Lap Positions nao e
  enviado em treino nem em classificacao.
- **O mapa depende do pacote de movimento.** Se voce baixar o Send Rate pra
  economizar CPU, o tracado sai mais grosseiro. 20Hz ja da um desenho bom.
- **A previsao e a do jogo.** Com "Forecast Accuracy" em Approximate nas
  configuracoes de corrida, ela erra de proposito — igual na vida real.
- **Danos de outros carros em online.** Quem estiver com "Your Telemetry" em
  Restricted aparece com dano zerado. Contra a IA vem tudo.
- **A leitura de undercut e heuristica.** Ela cruza parada com troca de
  posicao, e nao sabe distinguir de uma ultrapassagem em pista que aconteceu
  no mesmo intervalo. Erra mais em corrida com muito safety car.
- **Undercut precisa de dados de posicao**, que so existem em corrida, e de
  stints, que so chegam quando o jogo envia o historico de cada carro. Em
  corrida curta demais pode nao dar tempo.

## Proximos passos possiveis

- Comparacao direta entre dois pilotos: delta acumulado volta a volta
- Grafico de evolucao do campeonato ao longo da temporada
- Bot que publica o boletim automaticamente num grupo
- Upload de sessoes de varios membros pra um servidor central
- Sistema de pontos configuravel (hoje usa o do jogo)

## Licenca

Projeto pessoal, sem vinculo com a EA, Codemasters ou a Formula 1.
