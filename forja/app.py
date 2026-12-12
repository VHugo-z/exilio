"""Exílio: janela principal, bandeja do Windows e atalhos."""
import ctypes
import os
import re
import sys
import time

import keyboard
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QPainter, QPen
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QSpinBox, QSplitter,
                               QSystemTrayIcon, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import tema
from . import arvore as ARV
from . import builds as B
from . import catalogo as CAT
from .aba_arvore import AbaArvore
from .aba_gemas import AbaGemas
from .aba_mapa import AbaMapa, AvisoMapa
from .aba_filtros import AbaFiltros
from .aba_crafting import AbaCrafting
from .aba_loja import AbaLoja
from . import atualizador as ATU
from .aba_personagem import AbaPersonagem
from . import campanha as CAMP
from . import gemas_db as GDB
from .contexto import Contexto
from .traducao import Tradutor, traduzir_com_claude
from .aba_builds import AbaBuilds
from .advisor import Conselheiro, achar_claude, guia_basico, montar_contexto
from .base import (APP_NOME, ARQ_HISTORICO, ARQ_PERFIL, PASTA_DADOS, VERSAO, Config, gravar_json, ler_json, log)
from .clientlog import LeitorLog, achar_client_txt
from .itemparser import ler, parece_item
from .overlay import SLOTS, Overlay, Tarefa
from .pricer import Avaliador, fmt_ex
from .trade import Trade

user32 = ctypes.windll.user32
TITULO_JOGO = "Path of Exile 2"
NOME_INSTANCIA = "ForjaDoExilio-instancia"


def janela_em_foco():
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return hwnd, buf.value


class Ponte(QObject):
    """Leva os atalhos (que chegam em outra thread) para a thread da interface."""
    preco = Signal()
    janela = Signal()
    progresso = Signal(int)


# ====================================================================== abas
class AbaConselheiro(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.historico = []
        self.trab = None
        self._atual = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 14, 14, 14)
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.chat.document().setDefaultStyleSheet(tema.CSS_DOC)
        v.addWidget(self.chat, 1)
        rapidas = QGridLayout()
        perguntas = [
            ("O que pegar na árvore agora?", "Com base na minha build e no meu nível, quais passivas/notáveis devo mirar agora e por quê? Considere as tags da minha skill."),
            ("Gemas de suporte ideais", "Quais gemas de suporte combinam melhor com a minha skill principal agora, considerando as tags dela? Monte a ordem de prioridade."),
            ("Revisar meu equipamento", "Olhe meu equipamento salvo e diga quais slots são os mais fracos e o que procurar no mercado para cada um (mods e valores mínimos)."),
            ("Estou morrendo muito", "Estou morrendo muito. Com base na minha build e equipamento, o que está faltando de defesa e como resolver rápido e barato?"),
            ("Próximo passo da campanha", "Estou nessa área/ato. O que não posso pular aqui (bônus permanentes, ascensão) e o que fazer a seguir?"),
            ("Ideia de skills de apoio", "Que skills de apoio (maldição, buff, marca, geração de cargas) aumentariam o dano da minha skill principal?"),
        ]
        for i, (rot, txt) in enumerate(perguntas):
            b = QPushButton(rot)
            b.clicked.connect(lambda _=False, t=txt: self.perguntar(t))
            rapidas.addWidget(b, i // 3, i % 3)
        v.addLayout(rapidas)
        h = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Pergunte qualquer coisa sobre a sua build, itens, mecânicas…")
        self.entrada.returnPressed.connect(lambda: self.perguntar(self.entrada.text()))
        self.bt = QPushButton("Enviar")
        self.bt.setObjectName("principal")
        self.bt.clicked.connect(lambda: self.perguntar(self.entrada.text()))
        self.bt_parar = QPushButton("Parar")
        self.bt_parar.clicked.connect(self.parar)
        self.bt_parar.setEnabled(False)
        self.chk_web = QCheckBox("Pesquisar na web")
        self.chk_web.setChecked(self.ctx.cfg.get("pesquisar_web", True))
        self.chk_web.setToolTip("Mais lento, mas confere nomes e números do patch atual")
        self.chk_web.toggled.connect(self._web)
        bt_limpar = QPushButton("Nova conversa")
        bt_limpar.clicked.connect(self.limpar)
        h.addWidget(self.entrada, 1)
        h.addWidget(self.bt)
        h.addWidget(self.bt_parar)
        h.addWidget(self.chk_web)
        h.addWidget(bt_limpar)
        v.addLayout(h)
        self.limpar()

    def _web(self, on):
        self.ctx.cfg["pesquisar_web"] = on
        self.ctx.cfg.salvar()

    def limpar(self):
        self.historico = []
        self._render(extra=f"<p style='color:{tema.APAGADO}'>Pergunte sobre a sua build. O conselheiro já sabe o seu nível, a sua área "
                           "(pelo jogo), os pontos da árvore, a build que você segue na aba Builds e o equipamento salvo.</p>")

    def _render(self, atual=None, extra=""):
        md = []
        for q, r in self.historico:
            md.append(f"#### Você\n\n{q}\n\n#### Conselheiro\n\n{r}\n\n---\n")
        if atual is not None:
            md.append(f"#### Você\n\n{atual[0]}\n\n#### Conselheiro\n\n{atual[1] or '_Pensando…_'}\n")
        if extra and not md:
            self.chat.setHtml(extra)
            return
        txt = "\n".join(md)
        tema.markdown_destacado(self.chat, txt + ("\n\n" + tema.LEGENDA_DESTAQUE if "⟦" in txt else ""))
        sb = self.chat.verticalScrollBar()
        sb.setValue(sb.maximum())

    def perguntar(self, texto):
        texto = (texto or "").strip()
        if not texto or (self.trab and self.trab.isRunning()):
            return
        self.entrada.clear()
        self._pergunta, self._atual = texto, ""
        self._render((texto, ""))
        self.bt.setEnabled(False)
        self.bt_parar.setEnabled(True)
        ctx = montar_contexto(self.ctx.perfil, self.ctx.estado_log(), self.ctx.resumo_build(), self.ctx.equipamento())
        self.trab = Conselheiro(self.ctx.cfg, texto, ctx, self.historico, self)
        self.trab.pedaco.connect(self._pedaco)
        self.trab.status.connect(lambda s: self._render((self._pergunta, self._atual + f"\n\n_{s}_")))
        self.trab.terminou.connect(self._fim)
        self.trab.start()

    def _pedaco(self, s):
        self._atual += s
        self._render((self._pergunta, self._atual))

    def _fim(self, texto, erro):
        self.bt.setEnabled(True)
        self.bt_parar.setEnabled(False)
        resp = texto or f"**Erro:** {erro}"
        self.historico.append((self._pergunta, resp))
        self._render()

    def parar(self):
        if self.trab:
            self.trab.parar()


class AbaGuia(QWidget):
    def __init__(self):
        super().__init__()
        v = QHBoxLayout(self)
        v.setContentsMargins(14, 14, 14, 14)
        sp = QSplitter()
        self.cap = QListWidget()
        self.cap.setMaximumWidth(260)
        self.txt = QTextBrowser()
        self.txt.setOpenExternalLinks(True)
        self.txt.document().setDefaultStyleSheet(tema.CSS_DOC)
        sp.addWidget(self.cap)
        sp.addWidget(self.txt)
        sp.setStretchFactor(1, 1)
        v.addWidget(sp)
        md = guia_basico()
        partes = re.split(r"(?m)^## ", md)
        self.secoes = [("Introdução", partes[0])] + [(p.split("\n", 1)[0].strip(), "## " + p) for p in partes[1:]]
        for t, _ in self.secoes:
            self.cap.addItem(t)
        self.cap.currentRowChanged.connect(lambda i: self.txt.setMarkdown(self.secoes[i][1]) if i >= 0 else None)
        self.cap.setCurrentRow(1 if len(self.secoes) > 1 else 0)


class AbaPrecos(QWidget):
    avaliar_clip = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 14, 14, 14)
        topo = QHBoxLayout()
        self.lb_taxas = QLabel("Cotações: carregando…")
        self.lb_taxas.setObjectName("cartao")
        topo.addWidget(self.lb_taxas, 1)
        b = QPushButton("Atualizar cotações")
        b.clicked.connect(self.atualizar_taxas)
        topo.addWidget(b)
        b2 = QPushButton("Avaliar item copiado")
        b2.setObjectName("principal")
        b2.setToolTip("Use quando copiar um item com Ctrl+C (ou Ctrl+Alt+C) fora do atalho")
        b2.clicked.connect(self.avaliar_clip.emit)
        topo.addWidget(b2)
        v.addLayout(topo)
        v.addWidget(tema.Secao("Últimas avaliações"))
        self.tab = QTableWidget(0, 4)
        self.tab.setHorizontalHeaderLabels(["Hora", "Item", "Preço típico", "Anúncios"])
        self.tab.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tab.verticalHeader().hide()
        self.tab.setEditTriggers(QTableWidget.NoEditTriggers)
        v.addWidget(self.tab, 1)
        self.hist = ler_json(ARQ_HISTORICO, [])
        self._preencher()

    def registrar(self, item, res):
        self.hist.insert(0, {"hora": time.strftime("%d/%m %H:%M"), "item": item.titulo,
                             "preco": fmt_ex(res.tipico_ex, res.taxas) if res.tipico_ex is not None else "sem preço",
                             "total": res.total})
        self.hist = self.hist[:200]
        gravar_json(ARQ_HISTORICO, self.hist)
        self._preencher()
        self._mostrar_taxas(res.taxas)

    def _preencher(self):
        self.tab.setRowCount(len(self.hist))
        for i, h in enumerate(self.hist):
            for j, k in enumerate(("hora", "item", "preco", "total")):
                self.tab.setItem(i, j, QTableWidgetItem(str(h.get(k, ""))))

    def atualizar_taxas(self):
        self.lb_taxas.setText("Cotações: carregando…")
        self.ctx.trade._taxas = None
        self._t = Tarefa(lambda: (self.ctx.avaliador.liga(), self.ctx.trade.taxas(self.ctx.avaliador.liga())), self)
        self._t.ok.connect(lambda r: self._mostrar_taxas(r[1]))
        self._t.falha.connect(lambda m: self.lb_taxas.setText(f"Cotações indisponíveis: {m}"))
        self._t.start()

    def _mostrar_taxas(self, t):
        if not t:
            return
        liga = t.get("_liga", "")
        partes = [f"<b style='color:{tema.OURO_CLARO}'>{liga}</b>"]
        if t.get("divine"):
            partes.append(f"1 Divine ≈ <b>{t['divine']:.0f}</b> Exalted")
        if t.get("chaos"):
            partes.append(f"1 Chaos ≈ <b>{t['chaos']:.1f}</b> Exalted")
        self.lb_taxas.setText(" &nbsp;·&nbsp; ".join(partes))


class AbaAjustes(QWidget):
    salvo = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        c = ctx.cfg
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 6, 10, 6)
        f = QFormLayout()
        f.setLabelAlignment(Qt.AlignRight)

        self.cb_liga = QComboBox()
        self.cb_liga.addItem("Automática (liga mais nova)", "")
        if c.get("liga"):
            self.cb_liga.addItem(c["liga"], c["liga"])
            self.cb_liga.setCurrentIndex(1)
        bt_ligas = QPushButton("Atualizar lista")
        bt_ligas.clicked.connect(self.carregar_ligas)
        h = QHBoxLayout()
        h.addWidget(self.cb_liga, 1)
        h.addWidget(bt_ligas)
        f.addRow("Liga do mercado", h)

        self.cb_status = QComboBox()
        for t, d in (("Compra instantânea", "securable"), ("Vendedor online", "online"), ("Qualquer", "any")):
            self.cb_status.addItem(t, d)
        self.cb_status.setCurrentIndex(max(0, self.cb_status.findData(c["status_mercado"])))
        f.addRow("Anúncios", self.cb_status)

        self.sp_pct = QSpinBox()
        self.sp_pct.setRange(50, 100)
        self.sp_pct.setSuffix(" % do valor do item")
        self.sp_pct.setValue(int(c["porcentagem_minima"]))
        f.addRow("Mínimo de cada mod", self.sp_pct)

        self.ed_atalho = QLineEdit(c["atalho_preco"])
        f.addRow("Atalho do preço", self.ed_atalho)
        self.ed_atalho_j = QLineEdit(c["atalho_janela"])
        f.addRow("Atalho desta janela", self.ed_atalho_j)
        self.chk_foco = QCheckBox("Só funcionar com o Path of Exile 2 em foco")
        self.chk_foco.setChecked(c["so_com_jogo_em_foco"])
        f.addRow("", self.chk_foco)
        self.chk_clip = QCheckBox("Devolver o que estava na área de transferência depois de ler o item")
        self.chk_clip.setChecked(c["restaurar_clipboard"])
        f.addRow("", self.chk_clip)

        self.ed_log = QLineEdit(c["client_txt"])
        self.ed_log.setPlaceholderText("detectar automaticamente")
        bl1 = QPushButton("Procurar…")
        bl1.clicked.connect(self.procurar_log)
        bl2 = QPushButton("Detectar")
        bl2.clicked.connect(lambda: self.ed_log.setText(achar_client_txt()))
        h2 = QHBoxLayout()
        h2.addWidget(self.ed_log, 1)
        h2.addWidget(bl1)
        h2.addWidget(bl2)
        f.addRow("Client.txt do jogo", h2)

        self.cb_modelo = QComboBox()
        for t, d in (("Sonnet (equilibrado)", "sonnet"), ("Opus (mais inteligente, mais lento)", "opus"),
                     ("Haiku (mais rápido)", "haiku")):
            self.cb_modelo.addItem(t, d)
        self.cb_modelo.setCurrentIndex(max(0, self.cb_modelo.findData(c["modelo_claude"])))
        f.addRow("Modelo do conselheiro", self.cb_modelo)
        self.ed_claude = QLineEdit(c["claude_exe"])
        self.ed_claude.setPlaceholderText(achar_claude() or "não encontrado")
        f.addRow("claude.exe", self.ed_claude)
        v.addLayout(f)

        bt = QPushButton("Salvar ajustes")
        bt.setObjectName("principal")
        bt.clicked.connect(self.salvar)
        v.addWidget(bt, 0, Qt.AlignRight)
        dica = QLabel(
            "Dicas: deixe o jogo em <b>Tela cheia em janela</b> (Windowed Fullscreen) para a janelinha aparecer por cima. "
            "O app só lê o texto que o próprio jogo copia (Ctrl+Alt+C) e o arquivo Client.txt; ele não mexe na memória do jogo. "
            f"Seus dados ficam em <code>{PASTA_DADOS}</code>.")
        dica.setObjectName("dica")
        dica.setWordWrap(True)
        v.addWidget(dica)
        v.addStretch()

    def carregar_ligas(self):
        self._t = Tarefa(lambda: [l["id"] for l in self.ctx.trade.ligas()], self)
        self._t.ok.connect(self._ligas)
        self._t.falha.connect(lambda m: QMessageBox.warning(self, APP_NOME, m))
        self._t.start()

    def _ligas(self, ligas):
        atual = self.cb_liga.currentData()
        self.cb_liga.clear()
        self.cb_liga.addItem("Automática (liga mais nova)", "")
        for l in ligas:
            self.cb_liga.addItem(l, l)
        self.cb_liga.setCurrentIndex(max(0, self.cb_liga.findData(atual)))

    def procurar_log(self):
        p, _ = QFileDialog.getOpenFileName(self, "Client.txt", "", "Client.txt (Client.txt);;Texto (*.txt)")
        if p:
            self.ed_log.setText(p)

    def salvar(self):
        c = self.ctx.cfg
        c["liga"] = self.cb_liga.currentData() or ""
        c["status_mercado"] = self.cb_status.currentData()
        c["porcentagem_minima"] = self.sp_pct.value()
        c["atalho_preco"] = self.ed_atalho.text().strip().lower() or "ctrl+d"
        c["atalho_janela"] = self.ed_atalho_j.text().strip().lower() or "ctrl+shift+f"
        c["so_com_jogo_em_foco"] = self.chk_foco.isChecked()
        c["restaurar_clipboard"] = self.chk_clip.isChecked()
        c["client_txt"] = self.ed_log.text().strip()
        c["modelo_claude"] = self.cb_modelo.currentData()
        c["claude_exe"] = self.ed_claude.text().strip()
        c.salvar()
        self.salvo.emit()
        QMessageBox.information(self, APP_NOME, "Ajustes salvos.")


# ====================================================================== janela
class _SemAlturaPorLargura(QWidget):
    """Envolve a aba para a rolagem usar a altura mínima dela (e não a "ideal" dos textos que quebram linha);
    assim a barra de rolagem só aparece quando a aba realmente não cabe."""

    # sem QLayout de propósito: o QScrollArea pergunta ao layout se ele tem altura-por-largura
    def __init__(self, aba):
        super().__init__()
        self.aba = aba
        aba.setParent(self)

    def minimumSizeHint(self):
        return self.aba.minimumSizeHint()

    def sizeHint(self):
        return self.aba.minimumSizeHint()

    def resizeEvent(self, e):
        self.aba.setGeometry(0, 0, self.width(), self.height())
        super().resizeEvent(e)


class AbasRolaveis(QTabWidget):
    """Abas que ganham barra de rolagem quando a tela é pequena demais, em vez de encavalar o conteúdo.
    currentWidget/widget/setCurrentWidget continuam falando da aba em si, não da rolagem."""

    def __init__(self):
        super().__init__()
        self._por_rolagem = {}
        self._por_aba = {}

    def addTab(self, w, nome):
        r = QScrollArea()
        r.setWidgetResizable(True)
        r.setFrameShape(QScrollArea.NoFrame)
        r.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        r.setWidget(_SemAlturaPorLargura(w))
        self._por_rolagem[r] = w
        self._por_aba[w] = r
        return super().addTab(r, nome)

    def widget(self, i):
        r = super().widget(i)
        return self._por_rolagem.get(r, r)

    def currentWidget(self):
        r = super().currentWidget()
        return self._por_rolagem.get(r, r)

    def setCurrentWidget(self, w):
        super().setCurrentWidget(self._por_aba.get(w, w))


class Janela(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NOME} — assistente de Path of Exile 2")
        self.setWindowIcon(tema.icone())
        # cabe em telas pequenas (ex.: 1366x768 com zoom de 125%): tamanho inicial pela área livre da tela
        livre = QApplication.primaryScreen().availableGeometry() if QApplication.primaryScreen() else None
        larg = min(1280, livre.width() - 20) if livre else 1280
        alt = min(820, livre.height() - 20) if livre else 820
        self.setMinimumSize(min(900, larg), min(540, alt))
        self.resize(larg, alt)
        if livre:
            self.move(livre.x() + (livre.width() - larg) // 2, livre.y() + (livre.height() - alt) // 2)
        self.setWindowFlag(Qt.FramelessWindowHint)
        self._arrasto = None
        central = tema.Fundo()
        central.setMouseTracking(True)
        central.installEventFilter(self)
        self._central = central
        v = QVBoxLayout(central)
        v.setContentsMargins(12, 6, 12, 12)
        v.setSpacing(4)
        cab = QHBoxLayout()
        cab.setContentsMargins(4, 0, 0, 0)
        logo = QLabel()
        logo.setPixmap(tema.logo(44))
        cab.addWidget(logo)
        self.lb_status = tema.Rotulo("", tema.APAGADO, 9.5)
        cab.addWidget(self.lb_status, 1)
        self.placa = tema.PlacaTitulo(APP_NOME, largura=380)
        cab.addWidget(self.placa)
        cab.addSpacing(6)
        self.bt_procurar = tema.BotaoProcurar("Procurar atualização")
        self.bt_procurar.setToolTip("Confere agora no GitHub se saiu uma versão nova do Exílio")
        cab.addWidget(self.bt_procurar)
        cab.addStretch(1)
        bmin = tema.BotaoJanela()
        bmin.setToolTip("Minimizar")
        bmin.clicked.connect(self.showMinimized)
        self.bmax = tema.BotaoJanela("max")
        self.bmax.setToolTip("Maximizar")
        self.bmax.clicked.connect(self.alternar_max)
        bfe = tema.BotaoFechar()
        bfe.setToolTip("Fechar (continua na bandeja)")
        bfe.clicked.connect(self.close)
        cab.addWidget(bmin)
        cab.addSpacing(4)
        cab.addWidget(self.bmax)
        cab.addSpacing(4)
        cab.addWidget(bfe)
        self._cab = cab
        v.addLayout(cab)
        # faixa de "versão nova disponível" (fica escondida até haver uma)
        self.faixa_atu = tema.Moldura()
        fh = QHBoxLayout(self.faixa_atu)
        fh.setContentsMargins(10, 4, 6, 4)
        self.lb_atu = tema.Rotulo("", tema.OURO_CLARO, 11, versalete=False)
        self.lb_atu.setWordWrap(True)
        fh.addWidget(self.lb_atu, 1)
        self.bt_atu = QPushButton("Atualizar agora")
        self.bt_atu.setObjectName("principal")
        fh.addWidget(self.bt_atu)
        self.faixa_atu.hide()
        v.addWidget(self.faixa_atu)
        self.abas = AbasRolaveis()
        self.a_pers = AbaPersonagem(ctx)
        self.a_arv = AbaArvore(ctx)
        self.a_craft = AbaCrafting(ctx)
        self.a_loja = AbaLoja(ctx)
        self.a_builds = AbaBuilds(ctx)
        self.a_gemas = AbaGemas(ctx)
        self.a_mapa = AbaMapa(ctx)
        self.a_filt = AbaFiltros(ctx)
        self.a_cons = AbaConselheiro(ctx)
        self.a_guia = AbaGuia()
        self.a_prec = AbaPrecos(ctx)
        self.a_aj = AbaAjustes(ctx)
        for w, n in ((self.a_pers, "Personagem"), (self.a_arv, "Árvore de passivas"), (self.a_craft, "Crafting"), (self.a_loja, "Loja"), (self.a_builds, "Builds"), (self.a_gemas, "Gemas"), (self.a_mapa, "Mapa"), (self.a_filt, "Filtros"),
                     (self.a_cons, "Conselheiro"), (self.a_guia, "Guia"), (self.a_prec, "Preços"), (self.a_aj, "Ajustes")):
            self.abas.addTab(w, n)
        self.abas.tabBar().setFont(tema.fonte(11.5))
        # caixas de texto e listas podem ficar mais baixas que o padrão do Qt (84 px): ajuda em telas pequenas
        from PySide6.QtWidgets import QAbstractScrollArea, QGraphicsView
        for w in (self.a_pers, self.a_arv, self.a_craft, self.a_loja, self.a_builds, self.a_gemas, self.a_mapa, self.a_filt, self.a_cons,
                  self.a_guia, self.a_prec, self.a_aj):
            for c in w.findChildren(QAbstractScrollArea):
                if not isinstance(c, QGraphicsView) and c.minimumHeight() == 0:
                    c.setMinimumHeight(44)
        v.addWidget(self.abas, 1)
        grip = QSizeGrip(central)
        grip.setFixedSize(14, 14)
        v.addWidget(grip, 0, Qt.AlignRight | Qt.AlignBottom)
        v.setSpacing(2)
        self.setCentralWidget(central)
        self.a_arv.perguntar.connect(self.perguntar)
        self.a_builds.perguntar.connect(self.perguntar)
        self.a_builds.ver_arvore.connect(lambda: self.abas.setCurrentWidget(self.a_arv))
        self.a_pers.personagem_mudou.connect(self._personagem_mudou)
        self.a_arv.build_importada.connect(lambda: (self.a_builds.recarregar(), self.a_pers.atualizar_cartao()))
        self.a_arv.personagem_mudou.connect(self._personagem_mudou)
        self.a_builds.mudou.connect(lambda: (self.a_pers.atualizar_cartao(), self.a_pers.atualizar_lista()))
        self.abas.currentChanged.connect(self._aba_mudou)
        tema.aplicar_versalete(self)

    def perguntar(self, texto):
        self.abas.setCurrentWidget(self.a_cons)
        self.a_cons.perguntar(texto)

    def _personagem_mudou(self, nome):
        self.a_mapa._assin = None
        if self.abas.currentWidget() is self.a_gemas:
            self.a_gemas.atualizar()
        self.a_pers.atualizar_lista()
        self.a_pers.atualizar_cartao()
        self.a_arv.atualizar(forcar=True)
        self.a_builds.recarregar()

    def _aba_mudou(self, i):
        w = self.abas.widget(i)
        if w is self.a_arv:
            self.a_arv.atualizar()
        elif w is self.a_builds:
            self.a_builds._render()
        elif w is self.a_craft:
            self.a_craft._render()   # pega build e tradução mais recentes
        elif w is self.a_mapa:
            self.a_mapa.atualizar(forcar=True)

    # ---------- janela sem a barra do Windows: mover, redimensionar pelas bordas, maximizar ----------
    BORDA_RS = 8
    CURSORES = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
                "lt": Qt.SizeFDiagCursor, "rb": Qt.SizeFDiagCursor, "rt": Qt.SizeBDiagCursor, "lb": Qt.SizeBDiagCursor}

    def resizeEvent(self, e):
        tema.ajustar_laterais(self.width())
        super().resizeEvent(e)

    def alternar_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange and hasattr(self, "bmax"):
            m = self.isMaximized()
            self.bmax.simbolo = "restaurar" if m else "max"
            self.bmax.setToolTip("Restaurar" if m else "Maximizar")
            self.bmax.update()
        super().changeEvent(e)

    def _lados(self, pos):
        if self.isMaximized():
            return ""
        b, w, h = self.BORDA_RS, self.width(), self.height()
        s = ("l" if pos.x() <= b else "r" if pos.x() >= w - b else "") + \
            ("t" if pos.y() <= b else "b" if pos.y() >= h - b else "")
        return s

    def eventFilter(self, obj, e):
        if obj is self._central:
            t = e.type()
            if t == QEvent.MouseMove and not e.buttons():
                lados = self._lados(e.position().toPoint())
                if lados:
                    obj.setCursor(self.CURSORES[lados])
                else:
                    obj.unsetCursor()
            elif t == QEvent.Leave:
                obj.unsetCursor()
            elif t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
                pos = e.position().toPoint()
                lados = self._lados(pos)
                if lados:
                    mapa = {"l": Qt.LeftEdge, "r": Qt.RightEdge, "t": Qt.TopEdge, "b": Qt.BottomEdge}
                    bordas = mapa[lados[0]]
                    for c in lados[1:]:
                        bordas = bordas | mapa[c]
                    self.windowHandle().startSystemResize(bordas)
                    return True
                if pos.y() < 56:
                    self.windowHandle().startSystemMove()   # arrastar (com encaixe nas bordas da tela do Windows)
                    return True
            elif t == QEvent.MouseButtonDblClick and e.position().y() < 56:
                self.alternar_max()
                return True
        return super().eventFilter(obj, e)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setPen(QPen(QColor(tema.BRONZE), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()

    def closeEvent(self, e):
        e.ignore()
        self.hide()


class App:
    def __init__(self, qapp):
        self.qapp = qapp
        self.ctx = Contexto()
        self.janela = Janela(self.ctx)
        self.overlay = Overlay(self.ctx)
        self.overlay.salvar_equip.connect(self._salvar_equip)
        self.overlay.avaliado.connect(self.janela.a_prec.registrar)
        self.janela.a_prec.avaliar_clip.connect(self.avaliar_clipboard)
        self.janela.a_aj.salvo.connect(self.reconfigurar)
        self.janela.a_builds.mudou.connect(self._build_mudou)
        self.ponte = Ponte()
        self.ponte.preco.connect(self.atalho_preco)
        self.ponte.janela.connect(self.mostrar_janela)
        self.ponte.progresso.connect(lambda p: self.janela.lb_atu.setText(f"Baixando a versão nova... {p}%"))
        self._espera = None
        self._clip_antigo = None
        self._hwnd = None

        self.tray = QSystemTrayIcon(tema.icone())
        self.tray.setToolTip(APP_NOME)
        menu = QMenu()
        a1 = QAction("Abrir", menu)
        a1.triggered.connect(self.mostrar_janela)
        a2 = QAction("Avaliar item copiado", menu)
        a2.triggered.connect(self.avaliar_clipboard)
        a3 = QAction("Sair", menu)
        a3.triggered.connect(self.sair)
        for a in (a1, a2, a3):
            menu.addAction(a)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.mostrar_janela() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

        self.timer_log = QTimer()
        self.timer_log.timeout.connect(self._ler_log)
        self.reconfigurar()
        self.timer_log.start(1000)
        self.janela.show()
        self._ultimo_aviso = ""
        self.aviso_mapa = AvisoMapa()
        self._area_avisada = None

        # carrega dados do site em segundo plano
        def pre():
            self.ctx.trade.stats("en")
            self.ctx.trade.stats("pt")
            return self.ctx.trade.taxas(self.ctx.avaliador.liga())
        self._pre = Tarefa(pre)
        self._pre.ok.connect(self.janela.a_prec._mostrar_taxas)
        self._pre.falha.connect(lambda m: self.janela.a_prec.lb_taxas.setText(f"Sem conexão com o site de trade: {m}"))
        self._pre.start()

        # árvore oficial (baixa/atualiza do GitHub da GGG em segundo plano)
        def carregar_arvore():
            ver = {}
            try:
                ver = ARV.baixar_se_preciso() or {}
            except Exception as e:
                log("arvore download", repr(e))
            ARV.baixar_variantes()
            arv = ARV.Arvore()
            arv.sha = ver.get("sha", "")
            trad = Tradutor(self.ctx.trade)
            return arv, trad
        self._carregar_arvore_fn = carregar_arvore
        self._t_arv = Tarefa(carregar_arvore)
        self._t_arv.ok.connect(self._arvore_pronta)
        # atualização do próprio app: confere 20 s depois de abrir e a cada 6 h
        self._nova = None
        ATU.limpar_sobras()
        self.janela.bt_atu.clicked.connect(self._atualizar_app)
        self.janela.bt_procurar.clicked.connect(self._procurar_atualizacao)
        self._t_atu_timer = QTimer()
        self._t_atu_timer.timeout.connect(self._conferir_app)
        self._t_atu_timer.start(10 * 60 * 1000)   # a cada 10 min (pergunta leve, sem limite do GitHub)
        QTimer.singleShot(20000, self._conferir_app)
        self._t_arv.falha.connect(self.janela.a_arv.erro_arvore)
        self._t_arv.start()

    def _arvore_pronta(self, r):
        self.ctx.arvore, self.ctx.trad = r
        self.ctx.catalogo = CAT.carregar()
        self.janela.a_arv.arvore_pronta()
        self.janela.a_builds.recarregar()
        self.janela.a_pers.atualizar_lista(True)
        self.janela.a_pers.atualizar_cartao()
        # catálogo de builds do Maxroll (para "builds que seguem o seu caminho"), 1x por dia
        if CAT.precisa_atualizar():
            self._t_cat = Tarefa(lambda: CAT.atualizar(aviso=lambda m: None))
            self._t_cat.ok.connect(self._catalogo_pronto)
            self._t_cat.start()

        self._traduzir_novas()
        # categorias oficiais do site de trade (en/pt): reconhece classes de item com nome novo (1.0)
        def categorias():
            from . import itemparser as IP
            for idioma in ("en", "pt"):
                try:
                    IP.registrar_categorias([(o.get("id"), o.get("text")) for g in self.ctx.trade.dados("filters", idioma)
                                             for f in g.get("filters", []) if f.get("id") == "category"
                                             for o in f["option"]["options"]])
                except Exception as e:
                    log("categorias", idioma, repr(e))
        self._t_categ = Tarefa(categorias)
        self._t_categ.start()
        # nomes das gemas: atualiza 1x por dia (renomeações de patch/1.0)
        self._t_gemas = Tarefa(GDB.atualizar)
        self._t_gemas.ok.connect(lambda mudou: mudou and (self.ctx.esquecer_build_cache(), self.janela.a_builds.recarregar()))
        self._t_gemas.start()
        # 1.0: confere de hora em hora se a GGG publicou árvore nova; se sim, recarrega tudo
        if not getattr(self, "_t_ver_arv", None):
            self._t_ver_arv = QTimer()
            self._t_ver_arv.timeout.connect(self._conferir_arvore)
            self._t_ver_arv.start(60 * 60 * 1000)

    def _conferir_arvore(self):
        if getattr(self, "_t_conf", None) and self._t_conf.isRunning():
            return
        self._t_conf = Tarefa(lambda: ARV.baixar_se_preciso() or {})
        self._t_conf.ok.connect(self._arvore_conferida)
        self._t_conf.start()

    def _arvore_conferida(self, ver):
        if ver.get("sha") and self.ctx.arvore and ver["sha"] != getattr(self.ctx.arvore, "sha", ""):
            log("arvore nova publicada, recarregando", ver.get("sha"))
            self.tray.showMessage(APP_NOME, "Árvore de passivas nova publicada. Atualizando…", QSystemTrayIcon.Information, 4000)
            self._t_arv = Tarefa(self._carregar_arvore_fn)
            self._t_arv.ok.connect(self._arvore_pronta)
            self._t_arv.start()

    def _traduzir_novas(self):
        """Passivas novas (patch/1.0) sem tradução: traduz em segundo plano com o Claude e guarda no cache."""
        arv, trad = self.ctx.arvore, self.ctx.trad
        if not arv or not trad or getattr(self, "_traduzindo", False):
            return
        falta = trad.faltando([l for n in arv.nos.values() for l in n.base[2]] + arv.textos_variantes())
        if not falta:
            return
        exe = achar_claude(self.ctx.cfg.get("claude_exe", ""))
        if not exe:
            log("tradução: Claude não encontrado,", len(falta), "frases ficam em inglês")
            return
        self._traduzindo = True
        log("tradução: traduzindo", len(falta), "frases novas")
        self._t_trad = Tarefa(lambda: traduzir_com_claude(exe, falta, trad.glossario or {}))
        self._t_trad.ok.connect(self._traduzidas)
        self._t_trad.falha.connect(lambda *_: setattr(self, "_traduzindo", False))
        self._t_trad.start()

    def _traduzidas(self, novos):
        self._traduzindo = False
        if novos:
            self.ctx.trad.guardar(novos)
            log("tradução: guardadas", len(novos))
            self.janela.a_arv.atualizar(forcar=True)

    def _catalogo_pronto(self, c):
        self.ctx.catalogo = c
        self.janela.a_arv.catalogo_mudou()
        self.janela.a_builds.catalogo_mudou()

    def _build_mudou(self):
        self.janela.a_arv.atualizar(forcar=True)

    # ---------- configuração ----------
    def reconfigurar(self):
        c = self.ctx.cfg
        try:
            keyboard.unhook_all_hotkeys()
        except Exception:
            pass
        erros = []
        for chave, sinal in (("atalho_preco", self.ponte.preco), ("atalho_janela", self.ponte.janela)):
            try:
                keyboard.add_hotkey(c[chave], sinal.emit, suppress=False, trigger_on_release=False)
            except Exception as e:
                erros.append(f"{c[chave]}: {e}")
        caminho = c.get("client_txt") or achar_client_txt()
        if not self.ctx.leitor or self.ctx.leitor.caminho != caminho:
            self.ctx.leitor = LeitorLog(caminho) if caminho else None
            if self.ctx.leitor and not self.ctx.leitor.iniciar():
                self.ctx.leitor = None
        self._status(erros)
        self.janela.a_pers.atualizar_cartao()

    def _status(self, erros=None):
        c = self.ctx.cfg
        partes = [f"v{VERSAO}", f"preço: {c['atalho_preco'].upper()}", f"janela: {c['atalho_janela'].upper()}",
                  f"liga: {c.get('liga') or 'automática'}"]
        if erros:
            partes.append("atalho com problema: " + "; ".join(erros))
        self.janela.lb_status.setText("  ·  ".join(partes))

    # ---------- log do jogo ----------
    def _ler_log(self):
        l = self.ctx.leitor
        if l:
            mudou_arvore = False
            mudou_area = False
            for tipo, val in l.ler_novas():
                if tipo == "passiva":
                    mudou_arvore = True
                if tipo == "area":
                    mudou_area = True
                if tipo == "login":
                    self.tray.showMessage(APP_NOME, "Você entrou no jogo. Se trocou de personagem, escolha qual em "
                                          "Personagem > Estou jogando com.", QSystemTrayIcon.Information, 5000)
                    self.janela.a_pers.atualizar_lista(True)
                if tipo == "recompensa":
                    rec = l.estado.recompensas.get(l.estado.personagem, [])
                    CAMP.aprender(rec[-1:])
                    self.tray.showMessage(APP_NOME, "Bônus permanente: " + CAMP.limpar_texto(val),
                                          QSystemTrayIcon.Information, 3000)
                if tipo == "nivel":
                    self.tray.showMessage(APP_NOME, f"Nível {val}! Confira se tem ponto de passiva novo.",
                                          QSystemTrayIcon.Information, 3000)
            if mudou_area:
                self._avisar_area()
            if mudou_arvore:
                self.janela.a_arv.atualizar()
                if self.janela.abas.currentWidget() is self.janela.a_builds:
                    self.janela.a_builds._render()
            aviso = l.estado.aviso_nivel()
            if "perigoso" in aviso and aviso != self._ultimo_aviso:
                self.tray.showMessage(APP_NOME, aviso, QSystemTrayIcon.Warning, 4000)
            self._ultimo_aviso = aviso
        self.janela.a_pers.atualizar_cartao()
        self.janela.a_pers.atualizar_lista()
        if self.janela.abas.currentWidget() is self.janela.a_mapa:
            self.janela.a_mapa.atualizar()

    def _avisar_area(self):
        e, itens = self.janela.a_mapa.pendentes_aqui()
        if not e:
            return
        chave = (e.personagem, e.area_id, e.area)
        if chave == self._area_avisada:
            return
        self._area_avisada = chave
        if itens and self.ctx.cfg.get("aviso_mapa", True):
            self.aviso_mapa.mostrar(e.area, itens)

    # ---------- preço ----------
    def atalho_preco(self):
        hwnd, titulo = janela_em_foco()
        if self.ctx.cfg["so_com_jogo_em_foco"] and titulo != TITULO_JOGO:
            return
        if self._espera:
            return
        self._hwnd = hwnd if titulo == TITULO_JOGO else None
        cb = QGuiApplication.clipboard()
        self._clip_antigo = cb.text()
        cb.setText("")
        try:
            keyboard.send("ctrl+alt+c")   # cópia avançada do próprio jogo (mostra os tiers)
        except Exception as e:
            log("enviar copia", e)
        self._t0 = time.time()
        self._espera = QTimer()
        self._espera.timeout.connect(self._checar_clip)
        self._espera.start(30)

    def _checar_clip(self):
        txt = QGuiApplication.clipboard().text()
        if parece_item(txt) or time.time() - self._t0 > 1.0:
            self._espera.stop()
            self._espera = None
            if self.ctx.cfg["restaurar_clipboard"] and self._clip_antigo is not None:
                QGuiApplication.clipboard().setText(self._clip_antigo)
            if parece_item(txt):
                self._abrir_item(txt)

    def avaliar_clipboard(self):
        txt = QGuiApplication.clipboard().text()
        if parece_item(txt):
            self._abrir_item(txt)
        else:
            QMessageBox.information(self.janela, APP_NOME, "A área de transferência não tem um item do Path of Exile 2.\n"
                                    "No jogo, passe o mouse no item e aperte Ctrl+C.")

    def _abrir_item(self, txt):
        item = ler(txt)
        if not item:
            return
        if not item.categoria and item.raridade not in ("moeda", "gema", "carta"):
            # classe com nome desconhecido: acha a base na lista oficial do site e usa o grupo (armadura, arma…)
            try:
                for g in self.ctx.trade.dados("items", item.idioma):
                    if g.get("id") in ("armour", "weapon", "accessory", "flask", "jewel") and \
                            any(e.get("type") == item.base and not e.get("name") for e in g["entries"]):
                        item.categoria = g["id"]
                        log("classe desconhecida:", item.classe, "-> grupo", g["id"])
                        break
            except Exception as e:
                log("grupo da base", repr(e))
        log("item", item.titulo, item.categoria, item.raridade, len(item.mods), "mods")
        self.overlay.mostrar(item, self._hwnd)

    def _salvar_equip(self, slot, texto):
        self.ctx.salvar_equip(slot, texto)
        self.janela.a_pers.atualizar_equip()

    # ---------- janela ----------
    def mostrar_janela(self):
        if time.time() - getattr(self, "_atu_ultima", 0) > 60:   # ao abrir a janela também confere
            self._atu_ultima = time.time()
            self._conferir_app()
        self.janela.showNormal()
        self.janela.raise_()
        self.janela.activateWindow()
        try:
            user32.SetForegroundWindow(int(self.janela.winId()))
        except Exception:
            pass

    def _conferir_app(self):
        if not ATU.ativo() or (getattr(self, "_t_atu", None) and self._t_atu.isRunning()):
            return
        self._t_atu = Tarefa(ATU.conferir)
        self._t_atu.ok.connect(self._app_conferido)
        self._t_atu.start()

    def _procurar_atualizacao(self):
        """Botão "Procurar atualização": confere na hora, sem esperar os 10 minutos."""
        b = self.janela.bt_procurar
        if not ATU.ativo():
            self._aviso_procurar("Só funciona no app instalado")
            return
        b.setEnabled(False)
        b.setText("Procurando...")
        self._t_proc = Tarefa(lambda: ATU.conferir(forcar=True))
        self._t_proc.ok.connect(self._procurou)
        self._t_proc.falha.connect(lambda m: self._aviso_procurar("Sem conexão com o GitHub"))
        self._t_proc.start()

    def _procurou(self, rel):
        if rel:
            self._app_conferido(rel)
            self._aviso_procurar(f"Versão {rel['versao']} encontrada")
        else:
            self._aviso_procurar(f"Você já tem a mais nova ({VERSAO})")

    def _aviso_procurar(self, texto):
        b = self.janela.bt_procurar
        b.setText(texto)
        b.setEnabled(True)
        QTimer.singleShot(6000, lambda: b.setText("Procurar atualização"))

    def _app_conferido(self, rel):
        if not rel:
            return
        novo = not self._nova or self._nova["versao"] != rel["versao"]
        self._nova = rel
        self.janela.lb_atu.setText(f"Versão {rel['versao']} do {APP_NOME} disponível (você tem a {VERSAO}). "
                                   "Atualiza em um clique e mantém tudo o que você salvou.")
        self.janela.bt_atu.setEnabled(True)
        self.janela.faixa_atu.show()
        if novo:
            self.tray.showMessage(APP_NOME, f"Versão {rel['versao']} disponível. Abra o {APP_NOME} para atualizar.",
                                  QSystemTrayIcon.Information, 6000)

    def _atualizar_app(self):
        rel = self._nova
        if not rel:
            return
        notas = rel.get("notas") or "Sem descrição."
        r = QMessageBox.question(self.janela, "Atualizar o " + APP_NOME,
                                 f"Atualizar para a versão {rel['versao']}?\n\nNovidades:\n{notas[:1500]}\n\n"
                                 f"O {APP_NOME} vai fechar e abrir de novo sozinho em alguns segundos.")
        if r != QMessageBox.Yes:
            return
        self.janela.bt_atu.setEnabled(False)
        self.janela.lb_atu.setText("Baixando a versão nova... 0%")
        self._t_baixa = Tarefa(lambda: ATU.baixar(rel, progresso=lambda p: self.ponte.progresso.emit(p)))
        self._t_baixa.ok.connect(self._baixou_app)
        self._t_baixa.falha.connect(lambda m: (self.janela.lb_atu.setText(f"Não consegui atualizar: {m}"),
                                               self.janela.bt_atu.setEnabled(True)))
        self._t_baixa.start()

    def _baixou_app(self, caminho):
        self.janela.lb_atu.setText("Pronto. Reabrindo na versão nova...")
        log("atualizando para", self._nova["versao"])
        ATU.instalar_e_reabrir(caminho)
        QTimer.singleShot(300, self.sair)

    def sair(self):
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        self.overlay.parar_ia()
        self.janela.a_cons.parar()
        self.tray.hide()
        self.qapp.quit()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qapp = QApplication(sys.argv)
    qapp.setApplicationName(APP_NOME)
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setStyleSheet(tema.qss())
    qapp.setFont(tema.fonte(10.5, versalete=False))
    pal = qapp.palette()
    pal.setColor(pal.ColorRole.Link, QColor(tema.AZUL))
    pal.setColor(pal.ColorRole.LinkVisited, QColor(tema.AZUL))
    qapp.setPalette(pal)
    qapp.setWindowIcon(tema.icone())

    # publicar.py: abre, espera os carregamentos iniciais e sai com 0 se nada quebrou
    if "--autoteste" in sys.argv:
        erros = []
        sys.excepthook = lambda t, v, tb: erros.append(repr(v))
        try:
            app = App(qapp)
        except Exception as e:
            log("autoteste falha ao iniciar", repr(e))
            return 1
        def fim():
            for e in erros:
                log("autoteste erro:", e)
            log("autoteste", "ok" if not erros else "FALHOU")
            os._exit(1 if erros else 0)   # sem esperar as tarefas de fundo (download/tradução) terminarem
        QTimer.singleShot(40000, fim)
        return qapp.exec()

    # uma instância só: se já estiver aberto, só mostra a janela
    s = QLocalSocket()
    s.connectToServer(NOME_INSTANCIA)
    if s.waitForConnected(300):
        s.write(b"mostrar")
        s.flush()
        s.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(NOME_INSTANCIA)
    servidor = QLocalServer()
    servidor.listen(NOME_INSTANCIA)

    try:
        app = App(qapp)
    except Exception as e:
        log("falha ao iniciar", repr(e))
        QMessageBox.critical(None, APP_NOME, f"Falha ao iniciar: {e}")
        return 1
    servidor.newConnection.connect(lambda: (servidor.nextPendingConnection(), app.mostrar_janela()))
    log("iniciado", VERSAO)
    return qapp.exec()
