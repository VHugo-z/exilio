"""Aba Crafting: escolhe uma base, vê todos os prefixos e sufixos que podem vir nela e simula as moedas.
O que a build seguida pede para aquele espaço aparece destacado."""
import re

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import (QLabel, QComboBox, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QSpinBox, QStyledItemDelegate, QStyleOptionViewItem, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import crafting as C
from . import imagens as IMG
from . import tema
from .foco import GRUPOS, NOME as NOME_GRUPO
from .overlay import CabecalhoItem, Tarefa
from .traducao import modelo

REGEX_GRUPO = {g: re.compile(rx, re.I) for g, _n, _rg, rx in GRUPOS}
VERSOES = [("comum", "Comum"), ("maior", "Maior"), ("perfeita", "Perfeita")]
PROXIMA = {"normal": "transmutar", "magico": "aumentar", "raro": "exaltar"}


def _h(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class RotuloAlto(QLabel):
    """Rótulo com quebra de linha que sempre reserva a altura do texto inteiro."""

    def _ajustar(self):
        h = self.heightForWidth(max(50, self.width()))
        if h > 0 and h != self.minimumHeight():
            self.setMinimumHeight(h)

    def setText(self, t):
        super().setText(t)
        QTimer.singleShot(0, self._ajustar)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._ajustar()


class QuebraLinha(QStyledItemDelegate):
    """Linhas da lista com o texto quebrado em várias linhas (o Qt sozinho só corta com "…")."""

    def __init__(self, arvore):
        super().__init__(arvore)
        self.arv = arvore

    def initStyleOption(self, opt, idx):
        super().initStyleOption(opt, idx)
        opt.features |= QStyleOptionViewItem.WrapText
        opt.textElideMode = Qt.ElideNone

    def sizeHint(self, opt, idx):
        s = super().sizeHint(opt, idx)
        if idx.column() != 0:
            return s
        o = QStyleOptionViewItem(opt)
        self.initStyleOption(o, idx)
        nivel = 1 if idx.parent().isValid() else 0
        larg = self.arv.header().sectionSize(0) - self.arv.indentation() * (nivel + 1) - 16
        r = o.fontMetrics.boundingRect(QRect(0, 0, max(60, larg), 10000), Qt.TextWordWrap, o.text)
        return QSize(s.width(), max(s.height(), r.height() + 10))


class AbaCrafting(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.dados = None
        self.sim = None
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        raiz.setSpacing(10)

        # ---- esquerda: escolher a base
        esq = tema.Moldura()
        tema.lateral(esq, 190, 300)
        v = QVBoxLayout(esq)
        v.setContentsMargins(6, 6, 6, 6)
        v.addWidget(tema.Secao("Item base"))
        self.cb_classe = QComboBox()
        for c, n, _ in C.CLASSES:
            self.cb_classe.addItem(n, c)
        self.cb_classe.currentIndexChanged.connect(self._listar_bases)
        v.addWidget(self.cb_classe)
        self.ed_busca = QLineEdit()
        self.ed_busca.setPlaceholderText("Buscar base (ex.: Greaves)")
        self.ed_busca.textChanged.connect(self._listar_bases)
        v.addWidget(self.ed_busca)
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(26, 26))
        self.lista.currentItemChanged.connect(lambda a, b: self._escolher_base())
        v.addWidget(self.lista, 1)
        h = QHBoxLayout()
        h.addWidget(tema.Rotulo("Nível do item", tema.BEGE, 10.5, versalete=False))
        self.sp_nivel = QSpinBox()
        self.sp_nivel.setRange(1, 100)
        self.sp_nivel.setValue(82)
        self.sp_nivel.setToolTip("O nível do item decide quais tiers podem vir: cada tier exige um nível mínimo.")
        self.sp_nivel.valueChanged.connect(self._mudou_nivel)
        h.addWidget(self.sp_nivel)
        v.addLayout(h)
        self.bt_colar = QPushButton("Colar item do jogo")
        self.bt_colar.setToolTip("Deixa o item igual ao seu: no jogo, passe o mouse no item, aperte Ctrl+Alt+C\n"
                                 "e clique aqui. Vêm o tipo, o nível, os tiers e os valores exatos.")
        self.bt_colar.clicked.connect(self._colar_jogo)
        v.addWidget(self.bt_colar)
        self.lb_build = tema.Rotulo("", tema.BEGE, 10, versalete=False)
        self.lb_build.setWordWrap(True)
        self.lb_build.setTextFormat(Qt.RichText)
        v.addWidget(self.lb_build)
        raiz.addWidget(esq)

        # ---- meio: o item e as moedas
        meio = tema.Moldura()
        vm = QVBoxLayout(meio)
        vm.setContentsMargins(8, 8, 8, 8)
        vm.setSpacing(6)
        self.cab = CabecalhoItem()
        vm.addWidget(self.cab)
        self.card = QTextBrowser()
        self.card.setMinimumHeight(64)
        self.card.setOpenLinks(False)
        self.card.anchorClicked.connect(self._link_card)
        self.card.document().setDefaultStyleSheet(f"a {{ color:{tema.OURO}; text-decoration:none; }}")
        vm.addWidget(self.card, 1)
        hv = QHBoxLayout()
        hv.addWidget(tema.Rotulo("Versão", tema.BEGE, 10, versalete=False))
        self.cb_versao = QComboBox()
        for k, n in VERSOES:
            self.cb_versao.addItem(n, k)
        self.cb_versao.setToolTip("Versões Maior e Perfeita só sorteiam modificadores de nível alto:\n"
                                  "Transmutação e Aumento: 55 / 70.  Régio, Exaltado e Caos: 35 / 50.")
        self.cb_versao.currentIndexChanged.connect(self._render)
        hv.addWidget(self.cb_versao)
        self.bt_desfazer = QPushButton("Desfazer")
        self.bt_desfazer.clicked.connect(lambda: self.sim and self.sim.desfazer() and self._render())
        self.bt_limpar = QPushButton("Recomeçar")
        self.bt_limpar.setToolTip("Volta o item para normal (não é uma moeda do jogo)")
        self.bt_limpar.clicked.connect(lambda: self.sim and (self.sim.recomecar(), self._render()))
        hv.addStretch(1)
        hv.addWidget(self.bt_desfazer)
        hv.addWidget(self.bt_limpar)
        vm.addLayout(hv)
        self.grade = QGridLayout()
        self.grade.setSpacing(4)
        self.botoes = {}
        for mid, nome, dica in C.MOEDAS:
            b = QPushButton(nome)
            b.setToolTip(dica)
            b.clicked.connect(lambda _=False, m=mid: self._usar(m))
            self.botoes[mid] = b
        self._cols = 0
        self._arrumar_moedas(4)
        vm.addLayout(self.grade)
        # conselho: vale continuar ou parar e vender?
        self.lb_conselho = RotuloAlto()
        self.lb_conselho.setFont(tema.fonte(10, versalete=False))
        self.lb_conselho.setStyleSheet(f"color:{tema.BEGE}; background:transparent;")
        self.lb_conselho.setWordWrap(True)
        self.lb_conselho.setTextFormat(Qt.RichText)
        vm.addWidget(self.lb_conselho)
        self._hp = hp = QHBoxLayout()
        self.lb_gastos = tema.Rotulo("", tema.APAGADO, 9.5, versalete=False)
        self.lb_gastos.setWordWrap(True)
        hp.addWidget(self.lb_gastos, 1)
        self.bt_preco = QPushButton("Ver preço")
        self.bt_preco.setToolTip("Quanto o item vale agora no mercado de jogadores e onde vender.\n"
                                 "Busca itens parecidos no site de trade (usa 1 busca do limite do site).")
        self.bt_preco.clicked.connect(self._ver_preco)
        vm.addLayout(hp)
        self._cols = 0
        self._arrumar_moedas(4)
        raiz.addWidget(meio, 2)

        # ---- direita: o que pode vir
        dir_ = tema.Moldura()
        dir_.setMinimumWidth(300)
        vd = QVBoxLayout(dir_)
        vd.setContentsMargins(6, 6, 6, 6)
        vd.addWidget(tema.Secao("O que pode vir neste item"))
        self.lb_chance = tema.Rotulo("", tema.BEGE, 10, versalete=False)
        self.lb_chance.setWordWrap(True)
        self.lb_chance.setTextFormat(Qt.RichText)
        vd.addWidget(self.lb_chance)
        self.abas = QTabWidget()
        self.arv = {}
        for tipo, nome in (("prefix", "Prefixos"), ("suffix", "Sufixos")):
            t = QTreeWidget()
            t.setColumnCount(3)
            t.setHeaderLabels(["Modificador", "Tier", "Chance"])
            t.setRootIsDecorated(True)
            t.setUniformRowHeights(False)
            t.setWordWrap(True)
            t.setTextElideMode(Qt.ElideNone)
            t.setIndentation(14)
            t.header().setStretchLastSection(False)
            t.header().setSectionResizeMode(0, t.header().ResizeMode.Stretch)
            for col in (1, 2):
                t.header().setSectionResizeMode(col, t.header().ResizeMode.ResizeToContents)
            t.headerItem().setToolTip(1, "Tier (T1 é o melhor) e o nível de item que ele exige")
            t.headerItem().setToolTip(2, "Chance de vir na próxima moeda que adiciona modificador")
            t.setItemDelegate(QuebraLinha(t))
            t.header().sectionResized.connect(lambda *_a, t=t: QTimer.singleShot(0, t.doItemsLayout))
            t.itemDoubleClicked.connect(self._colocar)
            self.arv[tipo] = t
            self.abas.addTab(t, nome)
        vd.addWidget(self.abas, 1)
        self.lb_nota = tema.Rotulo(
            "Clique duplo num tier para colocá-lo à mão (planejar o item). No item: − e + acertam os valores (clique "
            "no número para digitar), e melhor/pior troca o tier, para deixar igual ao do jogo. Chances estimadas: o jogo não publica os "
            "pesos reais, então cada tipo de modificador conta igual.", tema.APAGADO, 9, versalete=False)
        self.lb_nota.setWordWrap(True)
        vd.addWidget(self.lb_nota)
        raiz.addWidget(dir_, 3)

        self._custos = {}        # (moeda, versão) -> preço em Exalted (poe.ninja)
        self._div = None
        self._preco = None       # (assinatura do item, ex típico ou None, total de anúncios)
        self._icones_lista = {}   # url da imagem -> [itens da lista de bases]
        IMG.carregador().pronto.connect(self._imagem_pronta)
        self._carregar()
        self._carregar_custos()

    def _url_base(self, b):
        return IMG.url_da_arte(b.get("art")) or IMG.url_item(b.get("nome"))

    def _imagem_pronta(self, url):
        pm = IMG.carregador().pixmap(url, 26)
        for li in self._icones_lista.pop(url, []):
            try:
                if pm:
                    li.setIcon(QIcon(pm))
            except RuntimeError:     # item já saiu da lista
                pass
        if self.sim and self._url_base(self.dados.bases[self.sim.item.base]) == url:
            self._render()

    def _arrumar_moedas(self, cols):
        if cols == self._cols:
            return
        self._cols = cols
        for i, b in enumerate(self.botoes.values()):
            self.grade.addWidget(b, i // cols, i % cols)
        if hasattr(self, "bt_preco"):
            if cols == 3:      # tela estreita: usa o espaço vago da grade
                self.grade.addWidget(self.bt_preco, len(self.botoes) // 3, len(self.botoes) % 3)
            else:
                self._hp.addWidget(self.bt_preco)

    def resizeEvent(self, e):
        self._arrumar_moedas(4 if self.width() >= 1150 else 3)   # janela estreita: 3 por linha
        super().resizeEvent(e)

    # ---------------------------------------------------------------- dados
    def _carregar(self):
        self.dados = C.Dados.carregar()
        if self.dados:
            self._esconder_vazias()
            self._listar_bases()
        else:
            self.card.setHtml(f"<p style='color:{tema.APAGADO}'>Baixando os dados de crafting do jogo "
                              "(só na primeira vez, cerca de 16 MB)...</p>")
        if not self.dados or C.precisa_atualizar():
            self._t = Tarefa(C.atualizar)
            self._t.ok.connect(lambda novo: (novo or not self.dados) and self._recarregar())
            self._t.falha.connect(lambda m: None if self.dados else self.card.setHtml(
                f"<p style='color:{tema.VERMELHO}'>Não consegui baixar os dados de crafting: {_h(m)}</p>"))
            self._t.start()

    def _recarregar(self):
        atual = self.lista.currentItem().data(Qt.UserRole) if self.lista.currentItem() else None
        self.dados = C.Dados.carregar()
        IMG.esquecer_artes()
        self._esconder_vazias()
        self._listar_bases(selecionar=atual)

    def _esconder_vazias(self):
        """Mostra só os tipos de item que existem nos dados (os novos da 1.0 aparecem quando o RePoE trouxer)."""
        atual = self.cb_classe.currentData()
        tem = {b["classe"] for b in self.dados.bases.values()}
        self.cb_classe.blockSignals(True)
        self.cb_classe.clear()
        for c, n, _ in C.CLASSES:
            if c in tem:
                self.cb_classe.addItem(n, c)
        i = self.cb_classe.findData(atual)
        self.cb_classe.setCurrentIndex(max(0, i))
        self.cb_classe.blockSignals(False)

    def _listar_bases(self, *_, selecionar=None):
        if not self.dados:
            return
        classe = self.cb_classe.currentData()
        busca = self.ed_busca.text().strip().lower()
        self.lista.blockSignals(True)
        self.lista.clear()
        self._icones_lista = {}
        for bid, b in self.dados.bases_da_classe(classe):
            if busca and busca not in b["nome"].lower():
                continue
            li = QListWidgetItem(f"{b['nome']}  ({b['nivel']})")
            li.setData(Qt.UserRole, bid)
            url = self._url_base(b)
            pm = IMG.carregador().pixmap(url, 26) if url else None
            if pm:
                li.setIcon(QIcon(pm))
            elif url:
                self._icones_lista.setdefault(url, []).append(li)
            li.setToolTip(self._dica_base(b))
            self.lista.addItem(li)
        self.lista.blockSignals(False)
        alvo = 0
        for i in range(self.lista.count()):
            if self.lista.item(i).data(Qt.UserRole) == selecionar:
                alvo = i
        if self.lista.count():
            self.lista.setCurrentRow(alvo if selecionar else self.lista.count() - 1)
        self._escolher_base()

    def _dica_base(self, b):
        partes = [b["nome"], f"Cai a partir do nível {b['nivel']}"]
        nomes = {"armour": "Armadura", "evasion": "Evasão", "energy_shield": "Escudo de energia"}
        for k, val in (b.get("def") or {}).items():
            partes.append(f"{nomes.get(k, k)}: {val}")
        partes += [C.limpo(i) for i in b.get("impl", [])]
        return "\n".join(partes)

    def _escolher_base(self):
        li = self.lista.currentItem()
        if not li or not self.dados:
            return
        self.sim = C.Simulador(self.dados, li.data(Qt.UserRole), self.sp_nivel.value())
        self._render()

    def _mudou_nivel(self, n):
        if self.sim:
            self.sim.item.ilvl = n
            self._render()

    # ---------------------------------------------------------------- preços
    def _carregar_custos(self):
        av = getattr(self.ctx, "avaliador", None)
        if not av:
            return

        def buscar():
            liga = av.liga()
            custos = {k: self.ctx.trade.valor_ninja_ex(liga, sid) for k, sid in C.NINJA.items()}
            return {k: v for k, v in custos.items() if v}, self.ctx.trade.taxas(liga).get("divine")
        self._t_custos = Tarefa(buscar)
        self._t_custos.ok.connect(lambda r: (setattr(self, "_custos", r[0]), setattr(self, "_div", r[1]),
                                             self._render()))
        self._t_custos.start()

    def _assinatura(self):
        it = self.sim.item
        return (it.base, it.ilvl, it.raridade, tuple((m["id"], tuple(m["vals"])) for m in it.mods))

    def _texto_jogo(self):
        """O item simulado no formato da cópia avançada do jogo (Ctrl+Alt+C), para a busca de preço."""
        it, base = self.sim.item, self.dados.bases[self.sim.item.base]
        rar = {"normal": "Normal", "magico": "Magic", "raro": "Rare"}[it.raridade]
        partes = [f"Item Class: {base['classe']}\nRarity: {rar}\n" + ("Crafted Item\n" if rar == "Rare" else "")
                  + base["nome"], f"Item Level: {it.ilvl}"]
        mods = []
        for m in it.mods:
            md = self.dados.mods[m["id"]]
            tier = self._tier_de(base, m["id"], m["tipo"])
            tipo = "Prefix" if m["tipo"] == "prefix" else "Suffix"
            mods.append(f'{{ {tipo} Modifier "{md["nome"]}" (Tier: {tier}) }}\n' + C.texto_rolado(md, m["vals"]))
        if mods:
            partes.append("\n".join(mods))
        return "\n--------\n".join(partes)

    def _ver_preco(self):
        if not self.sim or not self.sim.item.mods:
            self.lb_gastos.setText("Coloque modificadores no item antes de ver o preço.")
            return
        from .itemparser import ler
        from .trade import LimiteAtingido
        item = ler(self._texto_jogo())
        av = self.ctx.avaliador
        assin = self._assinatura()
        self.bt_preco.setEnabled(False)
        self.lb_gastos.setText("Buscando itens parecidos no mercado...")

        def buscar():
            try:
                r = av.avaliar(item, av.filtros_padrao(item), afrouxar=True)
            except LimiteAtingido as e:
                return ("limite", e.segundos)
            return ("ok", r)

        def pronto(res):
            self.bt_preco.setEnabled(True)
            if res[0] == "limite":
                self.lb_gastos.setText(f"O site de trade pediu para esperar {res[1]} s antes da próxima busca.")
                return
            r = res[1]
            self._preco = (assin, r.tipico_ex, r.total)
            self._render()
        self._t_preco = Tarefa(buscar)
        self._t_preco.ok.connect(pronto)
        self._t_preco.falha.connect(lambda m: (self.bt_preco.setEnabled(True),
                                               self.lb_gastos.setText(f"Não consegui buscar o preço: {m}")))
        self._t_preco.start()

    def _gasto_ex(self):
        total, falta = 0.0, False
        for chave, q in self.sim.gastos.items():
            v = self._custos.get(chave)
            if v is None:
                falta = True
            else:
                total += v * q
        return total, falta

    # ---------------------------------------------------------------- build
    def _grupos_build(self):
        """(nome do espaço, [grupos que a build pede nele]) para a classe escolhida."""
        slot = C.SLOT_CLASSE.get(self.cb_classe.currentData(), "")
        foco = self.ctx.foco_equip() if hasattr(self.ctx, "foco_equip") else {}
        f = foco.get(slot) or (foco.get("Anel direito") if slot == "Anel esquerdo" else None) or {}
        return slot, f.get("grupos", [])

    def _quer(self, texto, grupos):
        t = C.limpo(texto)
        return [g for g in grupos if g in REGEX_GRUPO and REGEX_GRUPO[g].search(t)]

    # ---------------------------------------------------------------- tradução
    def _pt(self, texto):
        """Texto do modificador em português, quando a tradução oficial existe (faixas como (10-19) mantidas)."""
        trad = getattr(self.ctx, "trad", None)
        en = C.limpo(texto)
        if not trad:
            return en
        linhas = []
        for linha in en.split("\n"):
            faixas = C.R_FAIXA.findall(linha)
            # cada faixa "(a-b)" vira um número-sentinela, que depois volta a ser a faixa já em português
            sentinelas = {}

            def marcar(m):
                n = str(98710 + len(sentinelas))
                sentinelas[n] = f"({m.group(1)}-{m.group(2)})"
                return n
            amostra = C.R_FAIXA.sub(marcar, linha)
            mod, nums = modelo(amostra)
            pt = trad.mapa.get(mod)
            if pt is None:
                linhas.append(linha)
                continue
            valores = []
            for n in nums:
                nu = n.lstrip("+-")
                valores.append((n[:len(n) - len(nu)] + sentinelas[nu]) if nu in sentinelas else n)
            try:
                linhas.append(pt.format(*valores))
            except (IndexError, KeyError, ValueError):
                linhas.append(linha)
        return "\n".join(linhas)

    def _pt_rolado(self, md, vals):
        texto = self._pt(md["texto"])
        it = iter(vals)
        return C.R_FAIXA.sub(lambda m: str(next(it, m.group(0))), texto)

    # ---------------------------------------------------------------- ações
    def _usar(self, moeda):
        if not self.sim:
            return
        self.sim.usar(moeda, self.cb_versao.currentData())
        self._render()

    def _colocar(self, li, col):
        dado = li.data(0, Qt.UserRole)
        if not dado or not self.sim or dado[0] != "tier":
            return
        _, mid, tipo, nivel_req = dado
        if nivel_req > self.sim.item.ilvl:
            self.lb_gastos.setText(f"Esse tier precisa de item nível {nivel_req}.")
            return
        if not self.sim.colocar(mid, tipo):
            self.lb_gastos.setText("Não cabe: o item já tem esse tipo de modificador ou está sem espaço.")
            return
        self._render()

    # ---------------------------------------------------------------- desenho
    def _render(self):
        if not self.sim:
            return
        d, it = self.dados, self.sim.item
        base = d.bases[it.base]
        slot, grupos = self._grupos_build()
        nome_rar = {"normal": "Normal", "magico": "Mágico", "raro": "Raro"}[it.raridade]
        if it.raridade == "normal":
            self.cab.definir(base["nome"], "", "normal")
        else:
            self.cab.definir(f"Item {nome_rar.lower()}", base["nome"], it.raridade)
        self.lb_build.setText(self._texto_build(slot, grupos))
        self.card.setHtml(self._html_item(base, it, grupos))
        versao = self.cb_versao.currentData()
        for m, b in self.botoes.items():
            b.setEnabled(self.sim.pode(m))
        self.bt_desfazer.setEnabled(bool(self.sim.historico))
        g = self.sim.gastos
        if g:
            gasto, falta = self._gasto_ex()
            texto = "Usado: " + ", ".join(f"{C.nome_moeda(m, v)} x{q}" for (m, v), q in g.items())
            if gasto:
                texto += f"  (~{C._fmt(gasto)}{' ou mais' if falta else ''})"
            self.lb_gastos.setText(texto)
        else:
            self.lb_gastos.setText("Escolha uma moeda para começar. Os resultados são sorteados.")
        p_bom = self._render_listas(base, it, grupos, versao)
        self._render_conselho(base, it, grupos, versao, p_bom)

    def _texto_build(self, slot, grupos):
        if not grupos:
            return (f"<span style='color:{tema.APAGADO}'>Siga uma build (aba Builds) para ver aqui o que ela pede "
                    f"em {slot.lower() or 'este espaço'}.</span>")
        return (f"<span style='color:{tema.OURO}'>A build pede em {slot.lower()}:</span> "
                + ", ".join(NOME_GRUPO.get(g, g) for g in grupos))

    def _html_item(self, base, it, grupos):
        css = f"color:{tema.TEXTO};"
        linhas = []
        img = IMG.html_img(self._url_base(base), 78)
        if img:
            linhas.append(f"<div style='text-align:center'>{img}</div>")
        nomes = {"armour": "Armadura", "evasion": "Evasão", "energy_shield": "Escudo de energia"}
        for k, val in (base.get("def") or {}).items():
            linhas.append(f"<div style='text-align:center;color:{tema.APAGADO}'>{nomes.get(k, k)}: "
                          f"<span style='color:{tema.BRANCO}'>{val}</span></div>")
        linhas.append(f"<div style='text-align:center;color:{tema.APAGADO}'>Nível do item: "
                      f"<span style='color:{tema.BRANCO}'>{it.ilvl}</span></div>")
        if base.get("impl"):
            linhas.append("<hr>")
            for i in base["impl"]:
                linhas.append(f"<div style='text-align:center;color:{tema.AZUL_MOD}'>{_h(self._pt(i))}</div>")
        if it.mods:
            linhas.append("<hr>")
            for tipo in ("prefix", "suffix"):
                for i, m in [(i, x) for i, x in enumerate(it.mods) if x["tipo"] == tipo]:
                    md = self.dados.mods[m["id"]]
                    tier = self._tier_de(base, m["id"], tipo)
                    quer = self._quer(md["texto"], grupos)
                    cor = tema.VERDE if quer else tema.AZUL_MOD
                    marca = f"<span style='color:{tema.OURO}'>&#9733; </span>" if quer else ""
                    etiqueta = (f"<span style='color:{tema.APAGADO};font-size:9pt'>"
                                f"{'Prefixo' if tipo == 'prefix' else 'Sufixo'} · T{tier} "
                                f"(<a href='t:{i}:1'>melhor</a> · <a href='t:{i}:0'>pior</a>) · {_h(md['nome'])} · "
                                f"<a href='x:{i}'>tirar</a></span><br>")
                    txt = self._html_rolado(md, m["vals"], i)
                    linhas.append(f"<div style='text-align:center;margin-bottom:6px'>{etiqueta}{marca}"
                                  f"<span style='color:{cor}'>{txt}</span></div>")
        livres = it.espacos_livres()
        if it.raridade != "normal":
            linhas.append(f"<div style='text-align:center;color:{tema.APAGADO};font-size:9pt'>Espaços livres: "
                          f"{livres['prefix']} prefixo(s), {livres['suffix']} sufixo(s)</div>")
        return f"<div style='{css}'>" + "".join(linhas) + "</div>"

    def _html_rolado(self, md, vals, i):
        """Texto do modificador com − e + em volta de cada valor (e o número clicável para digitar)."""
        texto = self._pt(md["texto"])
        cont = iter(range(len(vals)))
        marcado = C.R_FAIXA.sub(lambda _m: f"\x01{next(cont, 0)}\x01", texto)
        caixa = f"background-color:{tema.BORDA};color:{tema.OURO_CLARO};"
        def ctrl(mm):
            j = int(mm.group(1))
            v = vals[j] if j < len(vals) else "?"
            return (f" <a href='v:{i}:{j}:-1' style='{caixa}'>&nbsp;&minus;&nbsp;</a>&nbsp;"
                    f"<a href='e:{i}:{j}' style='color:{tema.BRANCO}'><b>{v}</b></a>"
                    f"&nbsp;<a href='v:{i}:{j}:1' style='{caixa}'>&nbsp;+&nbsp;</a> ")
        return re.sub("\x01(\\d+)\x01", ctrl, _h(marcado)).replace("\n", "<br>")

    def _link_card(self, url):
        if not self.sim:
            return
        partes = url.toString().split(":")
        try:
            acao, i = partes[0], int(partes[1])
            if i >= len(self.sim.item.mods):
                return
            if acao == "v":
                self.sim.ajustar(i, int(partes[2]), passo=int(partes[3]))
            elif acao == "e":
                j = int(partes[2])
                a, b, inteiro = self.sim.faixa(i, j)
                atual = self.sim.item.mods[i]["vals"][j]
                if inteiro:
                    v, ok = QInputDialog.getInt(self, "Valor do modificador", f"Valor no seu item ({a:g} a {b:g}):",
                                                int(atual), int(a), int(b))
                else:
                    v, ok = QInputDialog.getDouble(self, "Valor do modificador", f"Valor no seu item ({a:g} a {b:g}):",
                                                   float(atual), a, b, 1)
                if not ok:
                    return
                self.sim.ajustar(i, j, valor=v)
            elif acao == "t":
                msg = self.sim.trocar_tier(i, partes[2] == "1")
                if msg:
                    self.lb_gastos.setText(msg)
                    return
            elif acao == "x":
                self.sim.tirar(i)
        except (IndexError, ValueError):
            return
        self._render()

    def _colar_jogo(self):
        from .itemparser import ler
        if not self.dados:
            return
        item = ler(QGuiApplication.clipboard().text() or "")
        if not item:
            self.lb_gastos.setText("A área de transferência não tem um item. No jogo, passe o mouse no item e aperte Ctrl+Alt+C.")
            return
        if item.raridade not in ("magico", "raro", "normal"):
            self.lb_gastos.setText("Só dá para copiar itens normais, mágicos ou raros.")
            return
        # junta as linhas de cada modificador (os híbridos têm 2 linhas com o mesmo cabeçalho)
        grupos = []
        for m in item.mods:
            if m.tipo != "explicit" or m.afixo not in ("prefixo", "sufixo"):
                continue
            chave = (m.afixo, m.nome, m.tier)
            if grupos and grupos[-1][0] == chave:
                grupos[-1][1].append(m.texto)
            else:
                grupos.append((chave, [m.texto]))
        if any(m.tipo == "explicit" for m in item.mods) and not grupos:
            self.lb_gastos.setText("Use Ctrl+Alt+C (cópia avançada) no jogo: o Ctrl+C simples não traz os tiers.")
            return
        g_mods = [("prefix" if a == "prefixo" else "suffix", t, tx) for (a, _n, t), tx in grupos]
        atual = self.lista.currentItem().data(Qt.UserRole) if self.lista.currentItem() else None
        bid = C.achar_base(self.dados, item.base if item.idioma == "en" else None, item.categoria, item.texto,
                           item.ilvl, g_mods, preferida=atual)
        if not bid:
            self.lb_gastos.setText(f"Não achei a base “{item.base}” nos dados de crafting.")
            return
        base = self.dados.bases[bid]
        mods, faltou = [], []
        for (afixo, nome, tier), textos in grupos:
            tipo = "prefix" if afixo == "prefixo" else "suffix"
            r = C.achar_mod(self.dados, base, tipo, tier, textos)
            if r:
                mods.append((r[0], tipo, r[1]))
            else:
                faltou.append(nome or textos[0])
        # mostra a base certa na lista
        self.cb_classe.blockSignals(True)
        self.cb_classe.setCurrentIndex(max(0, self.cb_classe.findData(base["classe"])))
        self.cb_classe.blockSignals(False)
        self.ed_busca.blockSignals(True)
        self.ed_busca.clear()
        self.ed_busca.blockSignals(False)
        if item.ilvl:
            self.sp_nivel.blockSignals(True)
            self.sp_nivel.setValue(item.ilvl)
            self.sp_nivel.blockSignals(False)
        self._listar_bases(selecionar=bid)
        self.sim.copiar_do_jogo(mods, item.raridade)
        self._render()
        if faltou:
            self.lb_gastos.setText("Copiado, menos: " + ", ".join(faltou) + " (não achei nos dados de crafting).")
        else:
            self.lb_gastos.setText(f"Copiado do jogo: {len(mods)} modificador(es) com os valores exatos.")
        if item.idioma != "en":
            self.lb_gastos.setText(self.lb_gastos.text() + f" Base: {base['nome']}. Se no jogo for outra, escolha a "
                                   "certa na lista e clique em Colar de novo.")

    def _tier_de(self, base, mid, tipo):
        for lst in self.dados.tiers(base, tipo).values():
            for m, _n, t in lst:
                if m == mid:
                    return t
        return "?"

    def _render_listas(self, base, it, grupos, versao):
        moeda = self._proxima(it)
        if it.raridade == "raro" and len(it.mods) >= 6:
            moeda = None
        chances = self.sim.chances(moeda, versao) if moeda else {}
        nome_moeda = dict((m, n) for m, n, _ in C.MOEDAS).get(moeda, "")
        # chance de vir algo que a build pede
        boa = sum(c for mid, c in chances.items() if self._bom(base, mid, grupos))
        if moeda and grupos:
            self.lb_chance.setText(f"Chance de o próximo <b>{nome_moeda}</b> trazer algo que a build pede: "
                                   f"<b style='color:{tema.VERDE}'>{boa * 100:.0f}%</b>")
        elif moeda:
            self.lb_chance.setText(f"A coluna Chance mostra o próximo <b>{nome_moeda}</b>.")
        else:
            self.lb_chance.setText("O item está cheio (6 modificadores): use Caos ou Anulação para trocar.")
        ocupados = set()
        for m in it.mods:
            ocupados.update(self.dados.mods[m["id"]]["grupos"])
        negrito = QFont()
        negrito.setBold(True)
        for tipo, arv in self.arv.items():
            arv.clear()
            linhas = []
            for g, tiers in self.dados.tiers(base, tipo).items():
                if not tiers:
                    continue
                melhor = tiers[-1]
                md = self.dados.mods[melhor[0]]
                quer = self._quer(md["texto"], grupos)
                possiveis = [t for t in tiers if t[1] <= it.ilvl]
                soma = sum(chances.get(m, 0) for m, _n, _t in tiers)
                tem = bool(ocupados & set(md["grupos"]))
                linhas.append((not quer, -soma, g, tiers, possiveis, quer, soma, tem))
            linhas.sort(key=lambda x: (x[0], x[7], x[1], x[2]))
            for _a, _b, g, tiers, possiveis, quer, soma, tem in linhas:
                topo = possiveis[-1] if possiveis else tiers[0]
                md = self.dados.mods[topo[0]]
                texto = self._pt(md["texto"])
                pai = QTreeWidgetItem([("★ " if quer else "") + texto.replace("\n", " / "),
                                       f"{len(possiveis)}/{len(tiers)}", "já tem" if tem else
                                       (f"{soma * 100:.1f}%" if soma else "-")])
                pai.setToolTip(0, C.limpo(md["texto"]) + ("\n\nA build pede: " + ", ".join(NOME_GRUPO.get(x, x) for x in quer)
                                                         if quer else ""))
                pai.setToolTip(1, "Tiers que podem vir neste nível de item / total de tiers")
                cor = QColor(tema.VERDE if quer else (tema.APAGADO if tem or not possiveis else tema.TEXTO))
                for c in range(3):
                    pai.setForeground(c, cor)
                if quer:
                    pai.setFont(0, negrito)
                for mid, nivel_req, t in reversed(tiers):
                    mdt = self.dados.mods[mid]
                    faixas = C.R_FAIXA.findall(mdt["texto"])
                    curto = " / ".join(f"({x}-{y})" for x, y in faixas) if faixas else \
                        self._pt(mdt["texto"]).replace(chr(10), " / ")
                    filho = QTreeWidgetItem([curto,
                                             f"T{t} · nv {nivel_req}",
                                             f"{chances[mid] * 100:.1f}%" if mid in chances else "-"])
                    filho.setData(0, Qt.UserRole, ("tier", mid, tipo, nivel_req))
                    filho.setToolTip(0, f"{mdt['nome']} (T{t})\n" + C.limpo(mdt["texto"]) + f"\nPrecisa de item nível {nivel_req}."
                                     "\nClique duplo para colocar à mão.")
                    corf = QColor(tema.APAGADO if nivel_req > it.ilvl else (tema.VERDE if quer else tema.BEGE))
                    for c in range(3):
                        filho.setForeground(c, corf)
                    pai.addChild(filho)
                arv.addTopLevelItem(pai)
        return boa

    # ---------------------------------------------------------------- conselho
    def _proxima(self, it):
        if it.raridade == "magico" and not sum(max(0, v) for v in it.espacos_livres().values()):
            return "regal"
        return PROXIMA[it.raridade]

    def _bom(self, base, mid, grupos, tipo=None):
        """Modificador "bom": o que a build pede; sem build, um dos 3 melhores tiers do tipo."""
        md = self.dados.mods[mid]
        if grupos:
            return bool(self._quer(md["texto"], grupos))
        t = self._tier_de(base, mid, tipo or ("prefix" if self._eh_prefixo(base, mid) else "suffix"))
        return isinstance(t, int) and t <= 3

    def _eh_prefixo(self, base, mid):
        return any(mid == m for lst in self.dados.ts[base["ts"]]["prefix"].values() for m, _n in lst)

    def _render_conselho(self, base, it, grupos, versao, p_bom):
        d = self.dados
        bons = [m for m in it.mods if self._bom(base, m["id"], grupos, m["tipo"])]
        otimos = [m for m in bons if isinstance(self._tier_de(base, m["id"], m["tipo"]), int)
                  and self._tier_de(base, m["id"], m["tipo"]) <= 3]
        livres = sum(max(0, v) for v in it.espacos_livres().values())
        prox = self._proxima(it)
        info = {"raridade": it.raridade, "n_mods": len(it.mods), "livres": livres, "tem_build": bool(grupos),
                "bons": len(bons), "otimos": len(otimos), "p_bom": p_bom, "prox": C.nome_moeda(prox, versao),
                "custo_prox": self._custos.get((prox, versao if prox in C.NIVEL_MOEDA else "comum")),
                "custo_caos": self._custos.get(("caos", versao))}
        if it.raridade == "raro" and len(it.mods) >= 6:
            # Caos: tira 1 ao acaso e coloca outro no espaço que abriu
            nivel = C.NIVEL_MOEDA["caos"].get(versao, 0)
            traz = 0.0
            for m in it.mods:
                cands = d.candidatos(it, nivel_min=nivel, sem=m)
                total = sum(w for _, _, w in cands)
                if total:
                    traz += sum(w for mid, _, w in cands if self._bom(base, mid, grupos)) / total
            info["caos_traz_bom"] = traz / len(it.mods)
            info["caos_tira_bom"] = len(bons) / len(it.mods)
        C.TAXA_DIV = self._div
        titulo, cor, texto = C.conselho(info)
        preco = ""
        if self._preco and self._preco[0] == self._assinatura():
            gasto, _f = self._gasto_ex()
            preco = "<br>" + _h(C.onde_vender(self._preco[1], gasto, self._div))
        elif it.raridade != "normal":
            preco = f" <span style='color:{tema.APAGADO}'>Ver preço: quanto vale e onde vender.</span>"
        self.lb_conselho.setText(f"<b style='color:{cor}'>{_h(titulo)}</b> &nbsp;{_h(texto)}{preco}")
