"""Aba Loja: procura itens à venda no site de trade pelos prefixos e sufixos que você quer.

Procura na compra instantânea (loja) e nos jogadores online, junta os resultados e mostra do mais barato
para o mais caro. A compra fica com você: o app só abre a busca no site ou copia a mensagem para o vendedor.
"""
import os
import re
import time
import webbrowser

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import crafting as C
from . import imagens as IMG
from . import tema
from .base import PASTA_DADOS, gravar_json, ler_json, log
from .overlay import Tarefa
from .pricer import fmt_ex, fmt_preco
from .trade import LimiteAtingido, normalizar

ARQ_LOJA = os.path.join(PASTA_DADOS, "loja.json")
ONDE = [("ambos", "Loja e jogadores"), ("securable", "Só a loja (compra instantânea)"), ("online", "Só jogadores online")]
NOME_ONDE = {"securable": "Loja", "online": "Jogador"}
RARIDADES = [("nonunique", "Não único"), ("rare", "Raro"), ("magic", "Mágico"), ("normal", "Normal"),
             ("unique", "Único"), ("", "Qualquer")]
POR_BUSCA = 20     # anúncios lidos em cada busca (2 pedidos de detalhes)
R_MARCA = re.compile(r"\[(?:[^|\]]*\|)?([^\]]*)\]")


def sem_marca(t):
    return R_MARCA.sub(r"\1", t or "")


# ---------------------------------------------------------------- dados (sem tela, dá para testar)
def tipos_crafting(dados=None):
    """{texto normalizado em inglês: {'prefix'/'suffix'}} a partir dos dados de crafting."""
    dados = dados or C.Dados.carregar()
    res = {}
    if not dados:
        return res
    for ts in dados.ts.values():
        for t in ("prefix", "suffix"):
            for lst in ts.get(t, {}).values():
                for mid, _n in lst:
                    md = dados.mods.get(mid)
                    if not md:
                        continue
                    for ln in C.limpo(C.R_FAIXA.sub("1", md["texto"])).split("\n"):
                        res.setdefault(normalizar(ln), set()).add(t)
    return res


def catalogo_mods(trade, idioma, tipos):
    """[{'id', 'texto', 'en', 'tipo'}] dos modificadores explícitos; tipo = prefix/suffix/ambos/''."""
    en = {e["id"]: e["text"] for g in trade.dados("stats", "en") if g.get("id") == "explicit" for e in g["entries"]}
    loc = en if idioma == "en" else \
        {e["id"]: e["text"] for g in trade.dados("stats", idioma) if g.get("id") == "explicit" for e in g["entries"]}
    lista = []
    for sid, txt_en in en.items():
        t = tipos.get(normalizar(txt_en), set())
        tipo = "ambos" if len(t) > 1 else (next(iter(t)) if t else "")
        lista.append({"id": sid, "texto": sem_marca(loc.get(sid, txt_en)), "en": sem_marca(txt_en), "tipo": tipo})
    lista.sort(key=lambda m: (m["tipo"] == "", m["texto"].lower()))
    return lista


def montar_consulta(f, status):
    """f: dict da tela (categoria, base, raridade, ilvl, mods, vazios_p, vazios_s, preco_max, moeda)."""
    filtros = []
    for m in f.get("mods", []):
        val = {k: m[k] for k in ("min", "max") if m.get(k) is not None}
        filtros.append({"id": m["id"], "value": val, "disabled": False})
    for chave, sid in (("vazios_p", "pseudo.pseudo_number_of_empty_prefix_mods"),
                       ("vazios_s", "pseudo.pseudo_number_of_empty_suffix_mods")):
        if f.get(chave):
            filtros.append({"id": sid, "value": {"min": f[chave]}, "disabled": False})
    tipo = {}
    if f.get("categoria"):
        tipo["category"] = {"option": f["categoria"]}
    if f.get("raridade"):
        tipo["rarity"] = {"option": f["raridade"]}
    if f.get("ilvl"):
        tipo["ilvl"] = {"min": f["ilvl"]}
    troca = {"collapse": {"option": "true"}}
    if f.get("preco_max"):
        troca["price"] = {"max": f["preco_max"], "option": f.get("moeda") or "exalted"}
    q = {"status": {"option": status}, "stats": [{"type": "and", "filters": filtros}],
         "filters": {"type_filters": {"filters": tipo}, "trade_filters": {"filters": troca}}}
    if f.get("base"):
        q["type"] = f["base"]
    return {"query": q, "sort": {"price": "asc"}}


def ler_anuncio(d, taxas, onde):
    it, ls = d.get("item") or {}, d.get("listing") or {}
    p = ls.get("price") or {}
    em_ex = None
    if p.get("amount") and taxas.get(p.get("currency")):
        em_ex = p["amount"] * taxas[p["currency"]]
    mods = []
    for chave, rotulo in (("implicitMods", "Implícito"), ("runeMods", "Runa"), ("explicitMods", ""),
                          ("desecratedMods", "Profanado"), ("fracturedMods", "Trincado")):
        for m in it.get(chave) or []:
            if isinstance(m, dict):
                tiers = [x.get("tier", "") for x in m.get("mods", []) if x.get("tier")]
                tag = rotulo or ("Prefixo" if tiers and tiers[0].startswith("P") else
                                 "Sufixo" if tiers and tiers[0].startswith("S") else "")
                if tiers and not rotulo:
                    tag += f" T{tiers[0][1:]}"
                mods.append((sem_marca(m.get("description", "")), tag.strip()))
            else:
                mods.append((sem_marca(m), rotulo))
    conta = ls.get("account") or {}
    return {"preco": fmt_preco(p["amount"], p.get("currency", "")) if p.get("amount") else "sem preço",
            "em_ex": em_ex, "nome": it.get("name") or "", "base": it.get("typeLine") or it.get("baseType") or "",
            "raridade": (it.get("rarity") or "").lower(), "ilvl": it.get("ilvl"), "mods": mods,
            "vendedor": conta.get("lastCharacterName") or conta.get("name") or "", "online": bool(conta.get("online")),
            "onde": onde, "whisper": ls.get("whisper") or "", "corrompido": bool(it.get("corrupted")),
            "icone": it.get("icon") or ""}


def procurar(trade, liga, idioma, f, onde, taxas):
    """Faz as buscas (1 ou 2) e devolve (anúncios do mais barato ao mais caro, {status: (total, url)})."""
    status = ["securable", "online"] if onde == "ambos" else [onde]
    anuncios, totais = [], {}
    for st in status:
        r = trade.buscar(liga, montar_consulta(f, st), idioma)
        totais[st] = (r.get("total", 0), trade.url_site(liga, r["id"], idioma))
        ids = r.get("result", [])[:POR_BUSCA]
        if ids:
            for d in trade.detalhes(ids, r["id"], idioma):
                IMG.aprender(d.get("item"))
                anuncios.append(ler_anuncio(d, taxas, st))
    IMG.salvar_aprendidas()
    anuncios.sort(key=lambda a: (a["em_ex"] is None, a["em_ex"] or 0))
    return anuncios, totais


# ---------------------------------------------------------------- tela
class LinhaMod(QWidget):
    def __init__(self, mod, remover, parent=None):
        super().__init__(parent)
        self.mod = mod
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 1, 0, 1)
        h.setSpacing(4)
        lb = QLabel(mod["texto"])
        lb.setWordWrap(True)
        lb.setStyleSheet(f"color:{tema.AZUL_MOD};")
        lb.setToolTip(mod["en"])
        h.addWidget(lb, 1)
        self.ed_min = QLineEdit("" if mod.get("min") is None else f"{mod['min']:g}")
        self.ed_max = QLineEdit("" if mod.get("max") is None else f"{mod['max']:g}")
        for ed, dica in ((self.ed_min, "mín."), (self.ed_max, "máx.")):
            ed.setPlaceholderText(dica)
            ed.setFixedWidth(46)
            ed.setToolTip("Deixe vazio para não limitar")
            h.addWidget(ed)
        bx = QPushButton("tirar")
        bx.setStyleSheet("padding: 2px 6px;")
        bx.setToolTip("Tirar este modificador da busca")
        bx.clicked.connect(lambda: remover(self))
        h.addWidget(bx)

    def valor(self):
        m = {"id": self.mod["id"], "texto": self.mod["texto"], "en": self.mod["en"], "tipo": self.mod.get("tipo", "")}
        for chave, ed in (("min", self.ed_min), ("max", self.ed_max)):
            try:
                m[chave] = float(ed.text().replace(",", ".")) if ed.text().strip() else None
            except ValueError:
                m[chave] = None
        return m


class DialogoMod(QDialog):
    """Escolher um modificador da lista do site, com busca."""

    def __init__(self, catalogo, tipo, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Adicionar " + ("prefixo" if tipo == "prefix" else "sufixo"))
        self.setStyleSheet(f"QDialog {{ background: {tema.FUNDO}; background-image: url(\"{tema.TEX.get('pedra', '')}\"); }}")
        self.resize(560, 520)
        self.catalogo, self.tipo, self.escolhido = catalogo, tipo, None
        v = QVBoxLayout(self)
        v.addWidget(tema.Secao("Adicionar " + ("prefixo" if tipo == "prefix" else "sufixo")))
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Digite parte do texto, em português ou inglês (ex.: vida, resistência, life)")
        self.ed.textChanged.connect(self._filtrar)
        v.addWidget(self.ed)
        self.chk = QCheckBox("Mostrar também os modificadores que não vêm de crafting (únicos, corrupções...)")
        self.chk.toggled.connect(self._filtrar)
        v.addWidget(self.chk)
        self.lista = QListWidget()
        self.lista.itemDoubleClicked.connect(lambda _i: self._ok())
        v.addWidget(self.lista, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        bc = QPushButton("Cancelar")
        bc.clicked.connect(self.reject)
        bo = QPushButton("Adicionar")
        bo.setObjectName("principal")
        bo.clicked.connect(self._ok)
        h.addWidget(bc)
        h.addWidget(bo)
        v.addLayout(h)
        self._filtrar()
        self.ed.setFocus()

    def _filtrar(self, *_):
        termos = self.ed.text().strip().lower().split()
        todos = self.chk.isChecked()
        self.lista.clear()
        n = 0
        for m in self.catalogo:
            if m["tipo"] not in (self.tipo, "ambos") and not (todos and m["tipo"] == ""):
                continue
            alvo = (m["texto"] + " " + m["en"]).lower()
            if termos and not all(t in alvo for t in termos):
                continue
            li = QListWidgetItem(m["texto"])
            li.setToolTip(m["en"])
            li.setData(Qt.UserRole, m)
            if m["tipo"] == "":
                li.setForeground(QColor(tema.APAGADO))
            self.lista.addItem(li)
            n += 1
            if n >= 400:
                break
        if self.lista.count():
            self.lista.setCurrentRow(0)

    def _ok(self):
        li = self.lista.currentItem()
        if li:
            self.escolhido = li.data(Qt.UserRole)
            self.accept()


class AbaLoja(QWidget):
    esperando = Signal(float)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.catalogo = None
        self.anuncios, self.totais = [], {}
        self.tarefa = None
        self._buscando = False
        self._fim_espera = 0
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        raiz.setSpacing(10)

        # ---- esquerda: o que procurar
        esq = tema.Moldura()
        tema.lateral(esq, 300, 420)
        ve = QVBoxLayout(esq)
        ve.setContentsMargins(6, 6, 6, 6)
        ve.setSpacing(5)
        ve.addWidget(tema.Secao("O que procurar"))
        self.cb_cat = QComboBox()
        self.cb_cat.setToolTip("Tipo de item")
        ve.addWidget(self.cb_cat)
        self.ed_base = QLineEdit()
        self.ed_base.setPlaceholderText("Base (opcional), ex.: Coroa com Chifres")
        ve.addWidget(self.ed_base)
        h = QHBoxLayout()
        self.cb_rar = QComboBox()
        for k, n in RARIDADES:
            self.cb_rar.addItem(n, k)
        h.addWidget(self.cb_rar, 1)
        h.addWidget(tema.Rotulo("Nível ≥", tema.BEGE, 10, versalete=False))
        self.sp_ilvl = QSpinBox()
        self.sp_ilvl.setRange(0, 100)
        self.sp_ilvl.setSpecialValueText("qualquer")
        h.addWidget(self.sp_ilvl)
        ve.addLayout(h)

        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QScrollArea.NoFrame)
        rolagem.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget { background: transparent; }")
        miolo = QWidget()
        vm = QVBoxLayout(miolo)
        vm.setContentsMargins(0, 0, 4, 0)
        vm.setSpacing(4)
        self.caixas = {}
        for tipo, nome in (("prefix", "Prefixos"), ("suffix", "Sufixos")):
            vm.addWidget(tema.Secao(nome, tam=11))
            caixa = QVBoxLayout()
            caixa.setSpacing(2)
            vm.addLayout(caixa)
            self.caixas[tipo] = caixa
            hb = QHBoxLayout()
            b = QPushButton("+ Adicionar " + ("prefixo" if tipo == "prefix" else "sufixo"))
            b.clicked.connect(lambda _=False, t=tipo: self._adicionar(t))
            hb.addWidget(b, 1)
            hb.addWidget(tema.Rotulo("Livres ≥", tema.BEGE, 10, versalete=False))
            sp = QSpinBox()
            sp.setRange(0, 3)
            sp.setToolTip("Mínimo de " + ("prefixos" if tipo == "prefix" else "sufixos") +
                          " vazios no item (para você mesmo craftar depois)")
            hb.addWidget(sp)
            vm.addLayout(hb)
            if tipo == "prefix":
                self.sp_vp = sp
            else:
                self.sp_vs = sp
        vm.addStretch(1)
        rolagem.setWidget(miolo)
        ve.addWidget(rolagem, 1)

        h2 = QHBoxLayout()
        h2.addWidget(tema.Rotulo("Até", tema.BEGE, 10, versalete=False))
        self.sp_preco = QSpinBox()
        self.sp_preco.setRange(0, 100000)
        self.sp_preco.setSpecialValueText("sem limite de preço")
        h2.addWidget(self.sp_preco, 1)
        self.cb_moeda = QComboBox()
        self.cb_moeda.addItem("Exalted", "exalted")
        self.cb_moeda.addItem("Divine", "divine")
        h2.addWidget(self.cb_moeda)
        ve.addLayout(h2)
        self.cb_onde = QComboBox()
        for k, n in ONDE:
            self.cb_onde.addItem(n, k)
        self.cb_onde.setToolTip("Loja: compra instantânea, sem falar com ninguém.\nJogadores online: você manda mensagem e troca no jogo.\n"
                                "Loja e jogadores usa 2 buscas do limite do site.")
        ve.addWidget(self.cb_onde)
        hb = QHBoxLayout()
        self.bt_limpar = QPushButton("Limpar")
        self.bt_limpar.clicked.connect(self._limpar)
        self.bt_buscar = QPushButton("Buscar")
        self.bt_buscar.setObjectName("principal")
        self.bt_buscar.clicked.connect(self.buscar)
        hb.addWidget(self.bt_limpar)
        hb.addWidget(self.bt_buscar, 1)
        ve.addLayout(hb)
        raiz.addWidget(esq)

        # ---- direita: resultados
        dir_ = tema.Moldura()
        vd = QVBoxLayout(dir_)
        vd.setContentsMargins(8, 8, 8, 8)
        vd.addWidget(tema.Secao("À venda"))
        self.lb_info = tema.Rotulo("Escolha o tipo de item e os prefixos e sufixos que você quer, e clique em Buscar.",
                                   tema.BEGE, 10, versalete=False)
        self.lb_info.setWordWrap(True)
        self.lb_info.setTextFormat(Qt.RichText)
        vd.addWidget(self.lb_info)
        self.tab = QTableWidget(0, 6)
        self.tab.setHorizontalHeaderLabels(["", "Preço", "Item", "Modificadores", "Vendedor", "Onde"])
        self.tab.setIconSize(QSize(44, 44))
        self.tab.verticalHeader().hide()
        self.tab.setSelectionBehavior(QTableWidget.SelectRows)
        self.tab.setSelectionMode(QTableWidget.SingleSelection)
        self.tab.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tab.setWordWrap(True)
        cab = self.tab.horizontalHeader()
        for c, modo in ((0, QHeaderView.Fixed), (1, QHeaderView.ResizeToContents), (2, QHeaderView.Interactive),
                        (3, QHeaderView.Stretch), (4, QHeaderView.Interactive), (5, QHeaderView.ResizeToContents)):
            cab.setSectionResizeMode(c, modo)
        self.tab.setColumnWidth(0, 54)
        self.tab.setColumnWidth(2, 160)
        self.tab.setColumnWidth(4, 110)
        self.tab.itemSelectionChanged.connect(self._selecao)
        vd.addWidget(self.tab, 1)
        hr = QHBoxLayout()
        self.bt_site = QPushButton("Abrir no site")
        self.bt_site.setToolTip("Abre a mesma busca no site de trade, onde dá para comprar na loja")
        self.bt_site.clicked.connect(self._abrir_site)
        self.bt_site2 = QPushButton("Jogadores no site")
        self.bt_site2.clicked.connect(lambda: self._abrir_site("online"))
        self.bt_msg = QPushButton("Copiar mensagem")
        self.bt_msg.setToolTip("Copia a mensagem de compra. No jogo, aperte Enter, cole (Ctrl+V) e envie.")
        self.bt_msg.clicked.connect(self._copiar_msg)
        for b in (self.bt_site, self.bt_site2, self.bt_msg):
            b.setEnabled(False)
            hr.addWidget(b)
        hr.addStretch(1)
        vd.addLayout(hr)
        raiz.addWidget(dir_, 1)

        self._icones = {}    # url -> [células da tabela esperando a imagem]
        IMG.carregador().pronto.connect(self._imagem_pronta)
        self._timer = QTimer(self, interval=500, timeout=self._contar)
        self.esperando.connect(self._comecar_espera)
        trade = getattr(ctx, "trade", None)
        if trade is not None:
            trade.lim.ouvintes.append(lambda seg: self._buscando and self.esperando.emit(seg))
        self._carregar_listas()

    # ---------------------------------------------------------------- dados
    def _idioma(self):
        return "en" if (self.ctx.cfg.get("idioma_cliente") == "en") else "pt"

    def _carregar_listas(self):
        idioma = self._idioma()

        def ler():
            tr = self.ctx.trade
            cats = []
            for g in tr.dados("filters", idioma):
                for fl in g.get("filters", []):
                    if fl.get("id") == "category":
                        cats = [(o.get("id"), o.get("text")) for o in fl["option"]["options"]]
            bases = sorted({e["type"] for g in tr.dados("items", idioma) for e in g.get("entries", []) if not e.get("name")})
            return cats, bases, catalogo_mods(tr, idioma, tipos_crafting())
        self._t_listas = Tarefa(ler, self)
        self._t_listas.ok.connect(self._listas_prontas)
        self._t_listas.falha.connect(lambda m: self.lb_info.setText(f"Não consegui ler as listas do site de trade: {m}"))
        self._t_listas.start()

    def _listas_prontas(self, r):
        cats, bases, self.catalogo = r
        self.cb_cat.clear()
        for k, n in cats:
            if k is None or not str(k).startswith(("currency", "card", "sanctum", "map.barya")):
                self.cb_cat.addItem(n, k)
        comp = QCompleter(bases, self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.ed_base.setCompleter(comp)
        self._restaurar()

    def _restaurar(self):
        f = ler_json(ARQ_LOJA, {})
        if not f:
            return
        i = self.cb_cat.findData(f.get("categoria"))
        self.cb_cat.setCurrentIndex(max(0, i))
        self.ed_base.setText(f.get("base", ""))
        self.cb_rar.setCurrentIndex(max(0, self.cb_rar.findData(f.get("raridade", "nonunique"))))
        self.sp_ilvl.setValue(f.get("ilvl") or 0)
        self.sp_vp.setValue(f.get("vazios_p") or 0)
        self.sp_vs.setValue(f.get("vazios_s") or 0)
        self.sp_preco.setValue(int(f.get("preco_max") or 0))
        self.cb_moeda.setCurrentIndex(max(0, self.cb_moeda.findData(f.get("moeda", "exalted"))))
        self.cb_onde.setCurrentIndex(max(0, self.cb_onde.findData(f.get("onde", "ambos"))))
        for m in f.get("mods", []):
            self._por_linha(m, m.get("tipo_caixa") or ("suffix" if m.get("tipo") == "suffix" else "prefix"))

    def filtros(self):
        mods = []
        for tipo, caixa in self.caixas.items():
            for i in range(caixa.count()):
                w = caixa.itemAt(i).widget()
                if isinstance(w, LinhaMod):
                    mods.append(dict(w.valor(), tipo_caixa=tipo))
        return {"categoria": self.cb_cat.currentData(), "base": self.ed_base.text().strip(),
                "raridade": self.cb_rar.currentData(), "ilvl": self.sp_ilvl.value(), "mods": mods,
                "vazios_p": self.sp_vp.value(), "vazios_s": self.sp_vs.value(),
                "preco_max": self.sp_preco.value(), "moeda": self.cb_moeda.currentData(), "onde": self.cb_onde.currentData()}

    # ---------------------------------------------------------------- mods
    def _adicionar(self, tipo):
        if not self.catalogo:
            self.lb_info.setText("Ainda carregando a lista de modificadores do site. Tente de novo em instantes.")
            return
        d = DialogoMod(self.catalogo, tipo, self)
        self._dlg = d
        if d.exec() and d.escolhido:
            self._por_linha(d.escolhido, tipo)

    def _por_linha(self, mod, tipo):
        caixa = self.caixas[tipo]
        caixa.addWidget(LinhaMod(mod, self._remover))

    def _remover(self, linha):
        linha.setParent(None)
        linha.deleteLater()

    def _limpar(self):
        for caixa in self.caixas.values():
            while caixa.count():
                w = caixa.takeAt(0).widget()
                if w:
                    w.setParent(None)
                    w.deleteLater()
        self.ed_base.clear()
        self.sp_ilvl.setValue(0)
        self.sp_vp.setValue(0)
        self.sp_vs.setValue(0)
        self.sp_preco.setValue(0)

    # ---------------------------------------------------------------- busca
    def buscar(self):
        if self._buscando:
            return
        f = self.filtros()
        if not f["categoria"] and not f["base"] and not f["mods"]:
            self.lb_info.setText("Escolha pelo menos o tipo de item, uma base ou um modificador.")
            return
        gravar_json(ARQ_LOJA, f)
        av = self.ctx.avaliador
        idioma = self._idioma()
        self._buscando = True
        self.bt_buscar.setEnabled(False)
        self.lb_info.setText("Buscando no site de trade...")

        def fazer():
            liga = av.liga()
            return procurar(self.ctx.trade, liga, idioma, f, f["onde"], av._taxas_seguro(liga)), av._taxas_seguro(liga)
        self.tarefa = Tarefa(fazer, self)
        self.tarefa.ok.connect(self._pronto)
        self.tarefa.falha.connect(self._falhou)
        self.tarefa.start()

    def _fim(self):
        self._buscando = False
        self._timer.stop()
        self.bt_buscar.setEnabled(True)

    def _falhou(self, msg):
        self._fim()
        self.lb_info.setText(f"<span style='color:{tema.VERMELHO}'>{msg}</span>")

    def _comecar_espera(self, seg):
        self._fim_espera = time.time() + seg
        self._contar()
        self._timer.start()

    def _contar(self):
        falta = self._fim_espera - time.time()
        if falta <= 0 or not self._buscando:
            self._timer.stop()
            if self._buscando:
                self.lb_info.setText("Buscando no site de trade...")
            return
        self.lb_info.setText(f"Esperando o limite de buscas do site: {falta:.0f} s "
                             f"<span style='color:{tema.APAGADO}'>(o site deixa poucas buscas por minuto)</span>")

    def _pronto(self, r):
        self._fim()
        (self.anuncios, self.totais), taxas = r
        partes = []
        for st, (total, _url) in self.totais.items():
            partes.append(f"{NOME_ONDE.get(st, st)}: <b>{total}</b> anúncio(s)")
        mostrados = len(self.anuncios)
        info = " · ".join(partes)
        if mostrados:
            info += f" · mostrando os {mostrados} mais baratos"
            if taxas.get("divine"):
                info += f" · 1 div ≈ {taxas['divine']:.0f} ex"
        else:
            info += ". Nada à venda com esses filtros: tire um modificador ou baixe os mínimos."
        self.lb_info.setText(info)
        self._mostrar(taxas)
        self.bt_site.setEnabled(bool(self.totais))
        self.bt_site2.setEnabled("online" in self.totais and len(self.totais) > 1)
        self.bt_site.setText("Loja no site" if "securable" in self.totais else "Abrir no site")

    def _imagem_pronta(self, url):
        pm = IMG.carregador().pixmap(url, 44)
        for ti in self._icones.pop(url, []):
            try:
                if pm:
                    ti.setIcon(QIcon(pm))
            except RuntimeError:
                pass

    def _mostrar(self, taxas):
        self.tab.setRowCount(0)
        self._icones = {}
        cor_rar = {"rare": tema.COR_RARIDADE["raro"], "magic": tema.COR_RARIDADE["magico"],
                   "unique": tema.COR_RARIDADE["unico"], "normal": tema.COR_RARIDADE["normal"]}
        for a in self.anuncios:
            r = self.tab.rowCount()
            self.tab.insertRow(r)
            preco = a["preco"] + (f"\n≈ {fmt_ex(a['em_ex'], taxas)}" if a["em_ex"] is not None and
                                  not a["preco"].endswith(" ex") else "")
            item = (a["nome"] + "\n" if a["nome"] else "") + a["base"] + (f"\nNível {a['ilvl']}" if a["ilvl"] else "") \
                + ("\nCorrompido" if a["corrompido"] else "")
            mods = "\n".join((f"[{t}] " if t else "") + txt for txt, t in a["mods"])
            onde = NOME_ONDE.get(a["onde"], a["onde"])
            ic = QTableWidgetItem()
            pm = IMG.carregador().pixmap(a["icone"], 44) if a["icone"] else None
            if pm:
                ic.setIcon(QIcon(pm))
            elif a["icone"]:
                self._icones.setdefault(a["icone"], []).append(ic)
            self.tab.setItem(r, 0, ic)
            for c0, txt in enumerate((preco, item, mods, a["vendedor"], onde)):
                c = c0 + 1
                ti = QTableWidgetItem(txt)
                if c == 1:
                    ti.setForeground(QColor(tema.OURO_CLARO))
                elif c == 2:
                    ti.setForeground(QColor(cor_rar.get(a["raridade"], tema.TEXTO)))
                elif c == 3:
                    ti.setForeground(QColor(tema.AZUL_MOD))
                elif c == 5:
                    ti.setForeground(QColor(tema.VERDE if a["onde"] == "securable" else tema.BEGE))
                self.tab.setItem(r, c, ti)
        self.tab.resizeRowsToContents()
        self.tab.resizeColumnToContents(5)

    def _selecao(self):
        r = self.tab.currentRow()
        a = self.anuncios[r] if 0 <= r < len(self.anuncios) else None
        self.bt_msg.setEnabled(bool(a and a["whisper"]))

    def _abrir_site(self, st=None):
        if not self.totais:
            return
        st = st if st in self.totais else next(iter(self.totais))
        webbrowser.open(self.totais[st][1])

    def _copiar_msg(self):
        r = self.tab.currentRow()
        if 0 <= r < len(self.anuncios) and self.anuncios[r]["whisper"]:
            QGuiApplication.clipboard().setText(self.anuncios[r]["whisper"])
            self.bt_msg.setText("Copiada: cole no chat do jogo")
            QTimer.singleShot(2500, lambda: self.bt_msg.setText("Copiar mensagem"))
