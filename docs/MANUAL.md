# Exílio: assistente de Path of Exile 2

Instale pelo **Exilio.exe** da [página de downloads](https://github.com/VHugo-z/exilio/releases/latest). Na primeira vez ele cria uma pasta `dados` ao lado do .exe, com seus ajustes, sua build, o equipamento salvo e o histórico de preços.

## Como usar

1. Abra o `.exe`. Ele fica no ícone da bandeja (perto do relógio). Fechar a janela só esconde o app; para sair, clique com o botão direito no ícone e escolha **Sair**.
2. No jogo, use o modo **Tela cheia em janela** (Windowed Fullscreen).
3. **Ctrl+D** com o mouse em cima de um item abre a janelinha com:
   - os mods do item e o tier de cada um (T1 é o melhor);
   - o preço estimado no mercado da liga, com os anúncios mais baratos;
   - **É bom para a minha build?**: o Claude analisa o item com base na sua build e no seu equipamento;
   - **Salvar como equipado**: guarda o item no seu perfil.

   Na janelinha você pode desmarcar mods ou mudar os mínimos e clicar em **Buscar** de novo. **Esc** fecha.
4. **Ctrl+Shift+F** abre a janela principal:
   - **Personagem**: lista dos seus personagens no estilo da tela de seleção do jogo (nível, classe, ato, área e pontos na árvore). Os personagens aparecem sozinhos quando você joga com eles, porque o jogo registra no `Client.txt`. Para personagens que o log não conhece, use **Adicionar** e cole o código do Path of Building (que importa direto da sua conta) para trazer a árvore; **Importar árvore** troca a árvore do personagem selecionado. Clicar num personagem faz o app inteiro (árvore, builds e conselheiro) olhar para ele.
   - **Árvore de passivas**: a árvore oficial inteira (baixada do GitHub da GGG e atualizada sozinha quando sair versão nova). Os pontos que você pega no jogo acendem sozinhos (o jogo escreve cada ponto no `Client.txt`). A build seguida aparece em azul e os próximos pontos em verde. Os nomes das passivas ficam em inglês (como no jogo e nos guias) e as descrições em português. Clique numa passiva para ver:
     - **Passiva**: o que ela faz, a quantos pontos está e quanto você ganha pegando o caminho até ela, já somado com o que você tem (ex.: "dano de lacaios aumentado em 44% → 64%");
     - **Próximos**: a ordem de pontos da build seguida e o botão **Sugerir notáveis**;
     - **Totais**: tudo o que a sua árvore dá, somado;
     - **Builds**: guias do Maxroll que seguem o mesmo caminho que você (com a porcentagem em comum), filtrados pela passiva clicada, com **Importar e seguir** e um link para ver no poe.ninja jogadores que usam a passiva.

     **Clique duplo** pega a passiva com o caminho até ela (ou solta, se já estiver pega). **Modo planejamento** monta uma árvore de rascunho separada da real: a real fica em dourado, o que você planeja pegar em verde-água e o que o rascunho tira em vermelho; **Copiar a real** recomeça o rascunho e **Limpar rascunho** zera. Fora do modo planejamento, **Resetar árvore** zera a árvore do personagem no app (não mexe no jogo). Botão direito marca ou desmarca à mão; a busca destaca passivas por palavra-chave em inglês ou português.
   - **Mapa**: mostra onde o personagem está, a penalidade de resistência do ato e o que a área tem de permanente (livros de pontos de passiva, Espírito, resistências, vida, provas de ascensão e escolhas que não dá para desfazer). Ao lado fica o checklist da campanha inteira, com FEITO/FALTA por personagem, marcado pelo que o jogo escreve no log quando você recebe o bônus. Ao entrar numa área com bônus que você ainda não pegou, aparece um aviso por cima do jogo por alguns segundos (dá para desligar na própria aba). Recompensas de áreas que o app não conhece (Atos 5 e 6 da 1.0) são aprendidas sozinhas e passam a ser avisadas.
   - **Crafting**: escolha o tipo de item, a base e o nível do item. À direita aparecem todos os prefixos e sufixos que podem vir nela, com os tiers (T1 é o melhor) e o nível de item que cada tier exige; clique na setinha para ver os tiers. O que a build seguida pede naquele espaço vem primeiro, com estrela e em verde, junto com a chance de o próximo Exaltado (ou Transmutação/Aumento) trazer algo útil. No meio, simule as moedas (Transmutação, Aumento, Régio, Alquimia, Exaltado, Caos, Anulação, Divino, nas versões Comum, Maior e Perfeita) e use **Desfazer** à vontade; clique duplo num tier coloca esse modificador à mão, para planejar o item. Embaixo das moedas, um conselho diz se vale continuar ou parar (pela chance de vir algo útil, o custo das moedas no poe.ninja e o que já foi gasto), e **Ver preço** busca itens parecidos no mercado de jogadores para dizer quanto o item vale e se compensa anunciar ou vender ao vendedor do jogo. Os dados vêm do RePoE (exportados dos arquivos do jogo) e são atualizados sozinhos. As chances são estimadas: o jogo não publica os pesos reais, então cada tipo de modificador conta igual. Para deixar o item igual ao seu: no jogo, passe o mouse no item, aperte Ctrl+Alt+C e clique em **Colar item do jogo** (vêm o tipo, o nível, os tiers e os valores exatos); ou acerte à mão com **−** e **+** em cada valor (clique no número para digitar) e **melhor**/**pior** para trocar o tier.
   - **Loja**: procura itens à venda pelos prefixos e sufixos que você quer. Escolha o tipo de item (e, se quiser, a base, a raridade e o nível), adicione prefixos e sufixos com valor mínimo e máximo, o mínimo de espaços livres e o preço máximo. A busca olha a loja (compra instantânea) e os jogadores online e mostra os mais baratos primeiro, com o tier de cada modificador. A compra é feita por você: **Loja no site** abre a busca no site de trade, e **Copiar mensagem** copia a mensagem de compra para colar no chat do jogo. Quando o site pede para esperar (ele deixa poucas buscas por minuto), aparece a contagem.
   - **Builds**: cole o link de um planner do Maxroll (traz a ordem dos pontos e as gemas por ato) ou um código/link do Path of Building (pobb.in, poe.ninja, pastebin…). **Favoritar** (estrela) deixa a build sempre no topo, seguida por todos os personagens que não seguem outra e sempre usada nas recomendações do conselheiro. **Seguir com <personagem>** vale só para aquele personagem. Com isso você vê o progresso, os próximos pontos, os pontos para tirar no respec, as gemas do seu ato, os itens e as metas. **O que melhorar agora?** pede ao conselheiro um plano comparando você com a build.
   - **Conselheiro**: chat com o Claude, que já sabe sua build, seu nível, seus pontos na árvore, a build que você segue e seu equipamento, com botões de perguntas prontas.
   - **Guia**: o básico do PoE 2, resumido do vídeo do Rakin.
   - **Preços**: histórico e cotações do Divine e do Chaos (poe.ninja).
   - **Ajustes**: liga, atalhos, modelo do Claude e caminho do Client.txt.

## De onde vêm os dados

- Preço dos itens: API pública do site oficial de trade (a mesma que o site usa), respeitando o limite de buscas.
- Cotação das moedas: poe.ninja.
- Progresso e pontos da árvore: arquivo `Client.txt` que o próprio jogo grava.
- Árvore de passivas: exportação oficial da GGG (github.com/grindinggear/poe2-skilltree-export).
- Builds: planner público do Maxroll e códigos do Path of Building. O catálogo de "builds parecidas" lê a lista de guias do Maxroll uma vez por dia.
- Janela: arraste pelo topo, redimensione pelas bordas e cantos, e maximize pelo botão ao lado do minimizar (ou clique duplo no topo).
- 1.0: o app confere de hora em hora se a árvore oficial mudou e recarrega sozinho; frases de passivas novas são traduzidas em segundo plano com o Claude. A liga nova aparece sozinha no preço.
- Descrições das passivas em português: tradução oficial do jogo (textos do site de trade) e, para o resto, tradução feita com o Claude usando a oficial como glossário (`forja/recursos/traducao_pt.json`; para gerar de novo depois de um patch: `.venv\Scripts\python gerar_traducao.py`).
- Conselheiro: Claude Code instalado no PC, com o seu login (sem chave de API).

O app não lê a memória do jogo nem automatiza jogadas. O atalho só faz o jogo copiar o item (Ctrl+Alt+C), uma ação por tecla, igual às ferramentas de price check da comunidade.

## Gerar o .exe de novo (depois de mudar o código)

```powershell
.venv\Scripts\python build.py
```


## Filtros

A aba **Filtros** lista os 7 níveis do filtro do NeverSink (e os estilos visuais dele), os filtros que já estão na pasta do jogo e os que você adicionar (arquivo ou link). Clicando num filtro, aparece como os itens ficam no chão (campanha ou mapas), com feixe de luz, ícone do minimapa e o que fica escondido. Filtros velhos aparecem marcados como desatualizados. "Aplicar no jogo" copia o filtro para a pasta do jogo e, com o jogo fechado, já deixa ele escolhido; "Voltar ao filtro anterior" desfaz.

## Instalador para mandar para outras pessoas

`.venv\Scripts\python build_instalador.py` gera `instalador_saida\Instalar Exilio.exe`. Ele leva só o programa (nenhum dado seu), instala em `%LOCALAPPDATA%\Programs\Exilio` sem pedir administrador, cria atalho no Menu Iniciar (e na área de trabalho, se a pessoa quiser) e aparece em "Aplicativos instalados" para desinstalar. Rodar de novo atualiza mantendo os dados.

## Publicar uma versão nova (atualização automática)

`.venv\Scripts\python publicar.py 1.2.2 "o que mudou"` grava a versão, gera o app e o instalador, testa se o app abre e publica tudo em https://github.com/VHugo-z/exilio/releases. Quem tem o Exílio instalado vê a faixa "Versão nova disponível" e atualiza com um clique.
