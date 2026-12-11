# Exílio

Assistente de Path of Exile 2 para Windows, em português: preço de itens com Ctrl+D, árvore de passivas com o plano da build, guia de gemas por etapa, bônus da campanha por área, simulador de crafting, filtros de item com prévia e dicas de modificadores por espaço de equipamento.

Não é afiliado à Grinding Gear Games.

## Instalar

1. Abra a página de [downloads (Releases)](https://github.com/VHugo-z/exilio/releases/latest).
2. Baixe o **Exilio.exe** e abra: ele instala o app (dá para escolher a pasta e o disco).
3. Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** e depois **Executar assim mesmo** (o programa não tem assinatura digital paga).

Quem já tem o Exílio recebe o aviso de versão nova dentro do app e atualiza com um clique.

O manual completo está em [docs/MANUAL.md](docs/MANUAL.md).

## O que o app acessa

Para quem quiser conferir no código:

- **Lê** o `Client.txt` do jogo (log de texto que o próprio jogo escreve) para saber personagem, nível, área e passivas pegas: [forja/clientlog.py](forja/clientlog.py).
- **Ctrl+D**: o app envia ao jogo o atalho de cópia avançada do próprio jogo (Ctrl+Alt+C), lê o texto do item na área de transferência e depois devolve o que estava nela: [forja/app.py](forja/app.py), [forja/itemparser.py](forja/itemparser.py). É a única tecla que ele envia.
- **Não** injeta nada no jogo, não lê a memória do jogo e não joga por você.
- **Internet**, só para:
  - site de trade oficial (preços), respeitando os limites de busca do site: [forja/trade.py](forja/trade.py);
  - poe.ninja (cotações), Maxroll (guias de build) e GitHub (árvore oficial da GGG, nomes de gemas do Path of Building, filtros do NeverSink e atualizações do app): [forja/arvore.py](forja/arvore.py), [forja/catalogo.py](forja/catalogo.py), [forja/gemas_db.py](forja/gemas_db.py), [forja/filtros.py](forja/filtros.py), [forja/atualizador.py](forja/atualizador.py);
  - RePoE (bases e modificadores exportados dos arquivos do jogo, para o simulador de crafting): [forja/crafting.py](forja/crafting.py).
- **Grava** só na pasta `dados` ao lado do app e, quando você aplica um filtro, na pasta de filtros do jogo (`Documentos\My Games\Path of Exile 2`).
- O **conselheiro** usa o Claude Code instalado no seu PC, se houver: [forja/advisor.py](forja/advisor.py).
- As atualizações conferem o SHA-256 publicado em cada versão antes de instalar.

## Estrutura

| Pasta/arquivo | O que tem |
|---|---|
| `main.py` | ponto de entrada |
| `forja/` | o app: janela e abas (`app.py`, `aba_*.py`), leitura do log, árvore, builds, preços, filtros, tema visual |
| `forja/recursos/` | tabela de gemas e traduções das passivas |
| `forja/conhecimento/` | guia básico do jogo usado pelo conselheiro |
| `instalador/` | instalador e desinstalador (só Python e Windows, sem programas de terceiros) |
| `build.py` | gera o `Exilio.exe` |
| `build_instalador.py` | gera o instalador |
| `publicar.py` | gera tudo, testa se o app abre e publica a versão nos Releases |
| `docs/MANUAL.md` | manual de uso |

## Rodar e compilar a partir do código

Precisa de Windows e Python 3.13.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Para gerar o executável: `.venv\Scripts\python build.py` (sai em `dist\Exilio.exe`). O logo oficial do jogo não está no repositório; sem ele, o app usa o ícone próprio.
