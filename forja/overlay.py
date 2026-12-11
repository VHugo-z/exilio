"""Janelinha por cima do jogo, no estilo do tooltip de item, com preço e análise."""
import ctypes
import webbrowser

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import tema
from .advisor import Conselheiro, montar_contexto
from .base import log
from .pricer import fmt_ex, fmt_preco, veredito

SLOTS = ["Arma principal", "Arma secundária / Escudo", "Elmo", "Peito", "Luvas", "Botas", "Cinto", "Amuleto",
         "Anel esquerdo", "Anel direito", "Frasco de vida", "Frasco de mana", "Charm 1", "Charm 2", "Charm 3",
         "Joia 1", "Joia 2", "Joia 3", "Joia 4"]
SLOT_POR_CATEGORIA = {
    "armour.helmet": "Elmo", "armour.chest": "Peito", "armour.gloves": "Luvas", "armour.boots": "Botas",
    "accessory.belt": "Cinto", "accessory.amulet": "Amuleto", "accessory.ring": "Anel esquerdo",
    "armour.shield": "Arma secundária / Escudo", "armour.focus": "Arma secundária / Escudo",
    "armour.buckler": "Arma secundária / Escudo", "armour.quiver": "Arma secundária / Escudo",
    "flask.life": "Frasco de vida", "flask.mana": "Frasco de mana", "flask.charm": "Charm 1", "jewel": "Joia 1",
    "armour": "Peito", "weapon": "Arma principal", "flask": "Frasco de vida",   # classe desconhecida: só o grupo
}


class Tarefa(QThread):
    ok = Signal(object)
    falha = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.ok.emit(self.fn())
        except Exception as e:
            log("tarefa", repr(e))
            self.falha.emit(str(e))


class CabecalhoItem(QWidget):
    """Faixa do nome do item, na cor da raridade, como no jogo."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nome, self.base, self.raridade = "", "", "normal"
        self.setFixedHeight(58)

    def definir(self, nome, base, raridade):
        self.nome, self.base, self.raridade = nome, base, raridade
        self.setFixedHeight(58 if base else 40)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        moldura = QColor(tema.COR_MOLDURA.get(self.raridade, "#6f6f6f"))
        fundo = QColor(moldura).darker(420)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(fundo).lighter(160))
        g.setColorAt(0.5, fundo)
        g.setColorAt(1, QColor(fundo).lighter(130))
        path = QPainterPath()
        path.moveTo(0, 6)
        path.lineTo(10, 0)
        path.lineTo(w - 10, 0)
        path.lineTo(w, 6)
        path.lineTo(w, h - 6)
        path.lineTo(w - 10, h)
        path.lineTo(10, h)
        path.lineTo(0, h - 6)
        path.closeSubpath()
        p.setBrush(g)
        p.setPen(QPen(moldura, 1.2))
        p.drawPath(path)
        # ornamentos nas pontas
        cor = QColor(tema.COR_RARIDADE.get(self.raridade, tema.OURO_CLARO))
        p.setFont(tema.fonte(14))
        p.setPen(cor)
        if self.base:
            p.drawText(QRectF(28, 4, w - 56, h / 2), Qt.AlignHCenter | Qt.AlignBottom, self.nome)
            p.drawText(QRectF(28, h / 2, w - 56, h / 2 - 4), Qt.AlignHCenter | Qt.AlignTop, self.base)
        else:
            p.drawText(QRectF(28, 0, w - 56, h), Qt.AlignCenter, self.nome)
        p.end()


class CaixaItem(QWidget):
    """Fundo preto translúcido com moldura na cor da raridade."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.raridade = "normal"

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(QColor(2, 2, 2, 240))
        p.setPen(QPen(QColor(tema.COR_MOLDURA.get(self.raridade, tema.BRONZE)), 1.2))
        p.drawRect(r)
        p.end()


class LinhaMod(QWidget):
    def __init__(self, filtro):
        super().__init__()
        self.f = filtro
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.chk = QCheckBox()
        self.chk.setChecked(filtro.ativo)
        h.addWidget(self.chk)
        txt = QLabel(filtro.rotulo)
        txt.setWordWrap(True)
        txt.setFont(tema.fonte(10.5, versalete=False))
        if filtro.pseudo:
            cor = tema.OURO_CLARO
        elif filtro.tipo in ("rune", "enchant"):
            cor = "#b4b4ff"
        else:
            cor = tema.AZUL_MOD
        txt.setStyleSheet(f"color:{cor};")
        h.addWidget(txt, 1)
        if filtro.tier is not None:
            t = QLabel(f"T{filtro.tier}")
            t.setFont(tema.fonte(10, negrito=True))
            lado = "Prefixo" if filtro.afixo == "prefixo" else "Sufixo" if filtro.afixo else "Modificador"
            t.setToolTip(f"{lado} de tier {filtro.tier} (T1 é o melhor)")
            t.setStyleSheet(f"color:{tema.cor_tier(filtro.tier)}; padding:0 2px;")
            h.addWidget(t)
        elif filtro.tipo in ("implicit", "rune", "enchant"):
            t = QLabel({"implicit": "implícito", "rune": "runa", "enchant": "encantamento"}[filtro.tipo])
            t.setFont(tema.fonte(9))
            t.setStyleSheet(f"color:{tema.APAGADO};")
            h.addWidget(t)
        self.minimo = QLineEdit("" if filtro.minimo is None else f"{filtro.minimo:g}")
        self.minimo.setFixedWidth(50)
        self.minimo.setAlignment(Qt.AlignCenter)
        self.minimo.setPlaceholderText("mín")
        self.minimo.setToolTip("Valor mínimo usado na busca")
        h.addWidget(self.minimo)

    def aplicar(self):
        self.f.ativo = self.chk.isChecked()
        t = self.minimo.text().strip().replace(",", ".")
        try:
            self.f.minimo = float(t) if t else None
        except ValueError:
            pass


class Overlay(QWidget):
    salvar_equip = Signal(str, str)
    avaliado = Signal(object, object)

    def __init__(self, app_ctx):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.ctx = app_ctx
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.item = None
        self.filtros = []
        self.linhas = []
        self.res = None
        self.tarefa = None
        self.ia = None
        self.jogo_hwnd = None
        self.fixado = False
        self._arrasto = None
        self.geracao = 0

        self.caixa = CaixaItem(self)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.addWidget(self.caixa)
        v = QVBoxLayout(self.caixa)
        v.setContentsMargins(6, 6, 6, 10)
        v.setSpacing(5)

        self.cab = CabecalhoItem()
        v.addWidget(self.cab)
        self.bt_fechar = BotaoFecharSobre(self.cab)

        self.lb_props = QLabel()
        self.lb_props.setAlignment(Qt.AlignCenter)
        self.lb_props.setTextFormat(Qt.RichText)
        self.lb_props.setFont(tema.fonte(10.5, versalete=False))
        v.addWidget(self.lb_props)
        self.sep1 = tema.Separador()
        v.addWidget(self.sep1)

        corpo = QVBoxLayout()
        corpo.setContentsMargins(8, 0, 8, 0)
        corpo.setSpacing(4)
        self.area_mods = QVBoxLayout()
        self.area_mods.setSpacing(3)
        corpo.addLayout(self.area_mods)
        self.sep2 = tema.Separador()
        corpo.addWidget(self.sep2)

        self.lb_rot_preco = tema.Rotulo("Valor estimado", tema.APAGADO, 10)
        self.lb_rot_preco.setAlignment(Qt.AlignCenter)
        corpo.addWidget(self.lb_rot_preco)
        self.lb_preco = QLabel("…")
        self.lb_preco.setAlignment(Qt.AlignCenter)
        self.lb_preco.setFont(tema.fonte(20))
        self.lb_preco.setStyleSheet(f"color:{tema.OURO_CLARO};")
        corpo.addWidget(self.lb_preco)
        self.lb_veredito = QLabel()
        self.lb_veredito.setAlignment(Qt.AlignCenter)
        self.lb_veredito.setFont(tema.fonte(12.5))
        corpo.addWidget(self.lb_veredito)
        self.lb_porque = QLabel()
        self.lb_porque.setAlignment(Qt.AlignCenter)
        self.lb_porque.setWordWrap(True)
        self.lb_porque.setFont(tema.fonte(9.5, versalete=False))
        self.lb_porque.setStyleSheet(f"color:{tema.BEGE};")
        corpo.addWidget(self.lb_porque)
        self.lb_info = QLabel()
        self.lb_info.setAlignment(Qt.AlignCenter)
        self.lb_info.setWordWrap(True)
        self.lb_info.setFont(tema.fonte(9.5, versalete=False))
        self.lb_info.setStyleSheet(f"color:{tema.APAGADO};")
        corpo.addWidget(self.lb_info)
        self.lb_lista = QLabel()
        self.lb_lista.setAlignment(Qt.AlignCenter)
        self.lb_lista.setWordWrap(True)
        self.lb_lista.setFont(tema.fonte(9.5, versalete=False))
        self.lb_lista.setStyleSheet(f"color:{tema.BEGE};")
        corpo.addWidget(self.lb_lista)
        corpo.addWidget(tema.Separador())

        bts = QHBoxLayout()
        self.bt_buscar = QPushButton("Buscar")
        self.bt_buscar.setObjectName("principal")
        self.bt_buscar.clicked.connect(lambda: self.buscar(True))
        self.cb_status = QComboBox()
        self.cb_status.addItem("Compra instantânea", "securable")
        self.cb_status.addItem("Vendedor online", "online")
        self.cb_status.addItem("Qualquer", "any")
        self.bt_site = QPushButton("Site")
        self.bt_site.setToolTip("Abrir esta busca no site de trade")
        self.bt_site.clicked.connect(self._abrir_site)
        bts.addWidget(self.bt_buscar)
        bts.addWidget(self.cb_status, 1)
        bts.addWidget(self.bt_site)
        corpo.addLayout(bts)
        self.bt_ia = QPushButton("É bom para a minha build?")
        self.bt_ia.clicked.connect(self.analisar)
        corpo.addWidget(self.bt_ia)
        bts3 = QHBoxLayout()
        self.cb_slot = QComboBox()
        self.cb_slot.addItems(SLOTS)
        self.bt_equip = QPushButton("Salvar como equipado")
        self.bt_equip.setToolTip("Guarda este item no seu perfil, para o conselheiro saber o que você usa")
        self.bt_equip.clicked.connect(self._salvar)
        bts3.addWidget(self.cb_slot, 1)
        bts3.addWidget(self.bt_equip)
        corpo.addLayout(bts3)
        self.lb_foco = tema.Rotulo("", tema.BEGE, 10, versalete=False)
        self.lb_foco.setWordWrap(True)
        self.lb_foco.setTextFormat(Qt.RichText)
        corpo.addWidget(self.lb_foco)
        self.cb_slot.currentTextChanged.connect(lambda _: self._atualizar_foco())
        bts4 = QHBoxLayout()
        self.bt_fixar = QPushButton("Fixar na tela")
        self.bt_fixar.setCheckable(True)
        self.bt_fixar.setToolTip("Não some quando você clica no jogo")
        self.bt_fixar.toggled.connect(self._alternar_fixar)
        dica = tema.Rotulo("Esc fecha · Enter busca", tema.APAGADO, 9)
        bts4.addWidget(dica, 1)
        bts4.addWidget(self.bt_fixar)
        corpo.addLayout(bts4)

        self.txt_ia = QTextBrowser()
        self.txt_ia.setOpenExternalLinks(True)
        self.txt_ia.document().setDefaultStyleSheet(tema.CSS_DOC)
        self.txt_ia.setMinimumHeight(230)
        self.txt_ia.hide()
        corpo.addWidget(self.txt_ia)
        self._ia_texto = ""
        v.addLayout(corpo)

        self.setFixedWidth(int(self.ctx.cfg.get("overlay_largura", 480)))
        tema.aplicar_versalete(self)
        self.bt_fechar.clicked.connect(self.fechar)

    # ---------- mostrar ----------
    def mostrar(self, item, jogo_hwnd=None):
        self.parar_ia()
        self.item = item
        self.jogo_hwnd = jogo_hwnd
        self.res = None
        self.txt_ia.hide()
        self._ia_texto = ""
        self.caixa.raridade = item.raridade
        self.cab.definir(item.nome or item.base, item.base if item.nome else "", item.raridade)
        cor_sep = tema.COR_MOLDURA.get(item.raridade, tema.BRONZE)
        self.sep1.cor = self.sep2.cor = QColor(cor_sep)
        props = []
        if item.ilvl:
            props.append(f"<span style='color:{tema.APAGADO}'>Nível do item:</span> <span style='color:{tema.BRANCO}'>{item.ilvl}</span>")
        if item.nivel_gema:
            props.append(f"<span style='color:{tema.APAGADO}'>Nível:</span> <span style='color:{tema.BRANCO}'>{item.nivel_gema}</span>")
        if item.qualidade:
            props.append(f"<span style='color:{tema.APAGADO}'>Qualidade:</span> <span style='color:{tema.AZUL_MOD}'>+{item.qualidade}%</span>")
        if item.pilha:
            props.append(f"<span style='color:{tema.APAGADO}'>Pilha:</span> <span style='color:{tema.BRANCO}'>{int(item.pilha)}</span>")
        if item.corrompido:
            props.append(f"<span style='color:#d20000'>Corrompido</span>")
        if not item.identificado:
            props.append(f"<span style='color:#d20000'>Não identificado</span>")
        self.lb_props.setText(" &nbsp;·&nbsp; ".join(props))
        self.lb_props.setVisible(bool(props))
        idx = self.cb_status.findData(self.ctx.cfg.get("status_mercado", "securable"))
        self.cb_status.setCurrentIndex(max(0, idx))
        eq = item.eh_equipamento()
        self.cb_slot.setCurrentText(SLOT_POR_CATEGORIA.get(item.categoria or "", self._slot_arma(item)))
        self.cb_slot.setVisible(eq)
        self.bt_equip.setVisible(eq)
        self._atualizar_foco()
        self._limpar_mods()
        self.lb_preco.setText("…")
        self.lb_veredito.setText("")
        self.lb_porque.setText("")
        self.lb_info.setText("Lendo modificadores…")
        self.lb_lista.setText("")
        self.adjustSize()
        self._posicionar()
        self.show()
        self.raise_()
        self.activateWindow()
        self._forcar_foco()
        self.geracao += 1
        g = self.geracao
        self.tarefa = Tarefa(lambda: self.ctx.avaliador.filtros_padrao(item), self)
        self.tarefa.ok.connect(lambda r: g == self.geracao and self._filtros_prontos(r))
        self.tarefa.falha.connect(lambda m: g == self.geracao and self._erro(m))
        self.tarefa.start()

    def _slot_arma(self, item):
        return "Arma principal" if (item.categoria or "").startswith("weapon") else "Anel esquerdo"

    def _posicionar(self):
        pos = QCursor.pos()
        tela = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        g = tela.availableGeometry()
        w, h = self.width(), max(self.sizeHint().height(), 300)
        x = pos.x() + 24 if pos.x() + 24 + w < g.right() else pos.x() - w - 24
        y = min(max(g.top() + 10, pos.y() - 80), g.bottom() - h - 10)
        self.move(QPoint(max(g.left(), x), y))

    def _forcar_foco(self):
        try:
            ctypes.windll.user32.SetForegroundWindow(int(self.winId()))
        except Exception:
            pass

    def _limpar_mods(self):
        for l in self.linhas:
            l.setParent(None)
            l.deleteLater()
        self.linhas = []

    def _filtros_prontos(self, filtros):
        self.filtros = filtros
        for f in filtros:
            ln = LinhaMod(f)
            self.area_mods.addWidget(ln)
            self.linhas.append(ln)
        sem = [m for m in self.item.mods if not m.stat_id]
        if sem and self.item.raridade in ("raro", "magico"):
            self.lb_info.setText(f"{len(sem)} linha(s) não reconhecidas pelo site (ignoradas).")
        self.adjustSize()
        self.buscar()

    def buscar(self, forcar=False):
        if not self.item:
            return
        for l in self.linhas:
            l.aplicar()
        self.bt_buscar.setEnabled(False)
        self.lb_preco.setText("Buscando…")
        self.lb_veredito.setText("")
        self.lb_porque.setText("")
        item, filtros, status = self.item, self.filtros, self.cb_status.currentData()
        g = self.geracao
        self.tarefa = Tarefa(lambda: self.ctx.avaliador.avaliar(item, filtros, status, forcar=forcar), self)
        self.tarefa.ok.connect(lambda r: g == self.geracao and self._resultado(r))
        self.tarefa.falha.connect(lambda m: g == self.geracao and self._erro(m))
        self.tarefa.start()

    def _resultado(self, r):
        self.res = r
        self.bt_buscar.setEnabled(True)
        tit, cor, porque = veredito(r)
        self.lb_veredito.setText(tit)
        self.lb_veredito.setStyleSheet(f"color:{cor};")
        self.lb_porque.setText(porque)
        for l in self.linhas:
            l.chk.setChecked(l.f.ativo)
            l.minimo.setText("" if l.f.minimo is None else f"{l.f.minimo:g}")
        if r.tipico_ex is None:
            self.lb_preco.setText("Sem preço")
            self.lb_info.setText((r.nota + " " if r.nota else "") +
                                 ("Nenhum anúncio parecido. Desmarque alguns mods e busque de novo." if r.modo == "busca" else ""))
            self.lb_lista.setText("")
        else:
            self.lb_preco.setText(fmt_ex(r.tipico_ex, r.taxas))
            info = []
            if r.modo == "busca":
                info.append(f"{r.total} anúncio(s) parecido(s)" + (f" · mais barato {fmt_ex(r.minimo_ex, r.taxas)}" if r.minimo_ex else ""))
            if r.nota:
                info.append(r.nota)
            div = r.taxas.get("divine")
            if div:
                info.append(f"1 div ≈ {div:.0f} ex")
            self.lb_info.setText(" · ".join(info))
            if r.precos:
                self.lb_lista.setText("Mais baratos: " + ", ".join(fmt_preco(p[0], p[1]) for p in r.precos[:10]))
        self.adjustSize()
        self.avaliado.emit(self.item, r)

    def _erro(self, msg):
        self.bt_buscar.setEnabled(True)
        self.lb_preco.setText("Erro")
        self.lb_info.setText(msg)
        self.adjustSize()

    def _abrir_site(self):
        if self.res and self.res.url:
            webbrowser.open(self.res.url)

    def _atualizar_foco(self):
        """O que a build quer neste espaço e o que este item já tem."""
        it = getattr(self, "item", None)
        f = None
        if it and it.eh_equipamento():
            try:
                f = self.ctx.foco_equip(self.ctx.personagem_em_jogo()).get(self.cb_slot.currentText())
            except Exception:
                f = None
        if not f:
            self.lb_foco.hide()
            return
        from .foco import html_comparacao
        t = f"<span style='color:{tema.OURO_CLARO}'>Para a sua build:</span> {f['frase']}"
        if f["grupos"]:
            t += "<br>" + html_comparacao(it.texto, f["grupos"], tema.VERDE, quem="Este item")
        self.lb_foco.setText(t)
        self.lb_foco.show()

    def _salvar(self):
        if self.item:
            self.salvar_equip.emit(self.cb_slot.currentText(), self.item.texto)
            nome = self.ctx.personagem_em_jogo()
            self.bt_equip.setText(f"Salvo em {nome}" if nome else "Salvo")
            QTimer.singleShot(1500, lambda: self.bt_equip.setText("Salvar como equipado"))

    # ---------- IA ----------
    def analisar(self):
        if not self.item:
            return
        self.parar_ia()
        self.bt_fixar.setChecked(True)
        preco = ""
        if self.res and self.res.tipico_ex is not None:
            preco = f"\nPreço de mercado estimado: {fmt_ex(self.res.tipico_ex, self.res.taxas)}."
        slot = self.cb_slot.currentText() if self.item.eh_equipamento() else ""
        pergunta = (f"Analise este item que eu achei{f' (para o slot {slot})' if slot else ''}. "
                    f"É upgrade pra minha build? Quais mods importam e quais são inúteis pra mim? "
                    f"Vale mais usar ou vender?{preco}\n\n```\n{self.item.texto}\n```")
        ctx = montar_contexto(self.ctx.perfil, self.ctx.estado_log(), self.ctx.resumo_build(), self.ctx.equipamento())
        self._ia_texto = ""
        self.txt_ia.setMarkdown("_Pensando…_")
        self.txt_ia.show()
        self.adjustSize()
        self._posicionar()
        self.bt_ia.setEnabled(False)
        self.ia = Conselheiro(self.ctx.cfg, pergunta, ctx, parent=self)
        self.ia.pedaco.connect(self._ia_pedaco)
        self.ia.status.connect(lambda s: tema.markdown_destacado(self.txt_ia, self._ia_texto + f"\n\n_{s}_"))
        self.ia.terminou.connect(self._ia_fim)
        self.ia.start()

    def _ia_pedaco(self, s):
        self._ia_texto += s
        tema.markdown_destacado(self.txt_ia, self._ia_texto)
        sb = self.txt_ia.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _ia_fim(self, texto, erro):
        self.bt_ia.setEnabled(True)
        if erro and not texto:
            self.txt_ia.setMarkdown(f"**Erro:** {erro}")
        elif texto:
            tema.markdown_destacado(self.txt_ia, texto + ("\n\n" + tema.LEGENDA_DESTAQUE if "⟦" in texto else ""))

    def parar_ia(self):
        if self.ia and self.ia.isRunning():
            self.ia.parar()
            self.ia.wait(2000)
        self.bt_ia.setEnabled(True)

    # ---------- comportamento ----------
    def _alternar_fixar(self, on):
        self.fixado = on
        self.bt_fixar.setText("Fixado" if on else "Fixar na tela")

    def fechar(self):
        self.hide()
        self.bt_fixar.setChecked(False)
        if self.jogo_hwnd:
            try:
                ctypes.windll.user32.SetForegroundWindow(self.jogo_hwnd)
            except Exception:
                pass

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.fechar()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.buscar()
        else:
            super().keyPressEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and not self.isActiveWindow() and not self.fixado:
            if self.isVisible() and not any(w.isVisible() for w in (self.cb_status.view(), self.cb_slot.view())):
                QTimer.singleShot(150, self._talvez_esconder)
        super().changeEvent(e)

    def _talvez_esconder(self):
        if not self.isActiveWindow() and not self.fixado and self.isVisible():
            self.hide()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._arrasto = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._arrasto is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._arrasto)

    def mouseReleaseEvent(self, e):
        self._arrasto = None


class BotaoFecharSobre(tema.BotaoFechar):
    """Botão de fechar posicionado no canto do cabeçalho."""

    def __init__(self, cab):
        super().__init__(cab, 24)
        cab.installEventFilter(self)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Resize:
            self.move(obj.width() - self.width() - 4, 4)
        return False
