"""Janelinha por cima do jogo, no estilo do tooltip de item, com preço e análise."""
import ctypes
import html
import re
import time
import webbrowser

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import imagens as IMG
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
    esperando = Signal(float)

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
        self._buscando = False
        self._fim_espera = 0
        self._t_espera = QTimer(self, interval=500, timeout=self._contar_espera)
        self.esperando.connect(self._comecar_espera)
        self.ctx.trade.lim.ouvintes.append(lambda seg: self._buscando and self.esperando.emit(seg))
        self._arrasto = None
        self.geracao = 0
        self.cmp_a = None         # item guardado para comparar com o próximo Ctrl+D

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
        self.lb_img = QLabel()
        self.lb_img.setAlignment(Qt.AlignCenter)
        self.lb_img.hide()
        v.addWidget(self.lb_img)
        self._url_img = None
        IMG.carregador().pronto.connect(self._imagem_pronta)

        self.lb_props = QLabel()
        self.lb_props.setAlignment(Qt.AlignCenter)
        self.lb_props.setTextFormat(Qt.RichText)
        self.lb_props.setFont(tema.fonte(10.5, versalete=False))
        v.addWidget(self.lb_props)
        self.sep1 = tema.Separador()
        v.addWidget(self.sep1)
        self.lb_cmp = QLabel()
        self.lb_cmp.setTextFormat(Qt.RichText)
        self.lb_cmp.setWordWrap(True)
        self.lb_cmp.setFont(tema.fonte(9.5, versalete=False))
        self.lb_cmp.setContentsMargins(8, 0, 8, 0)
        self.lb_cmp.hide()
        v.addWidget(self.lb_cmp)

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
        bts_ia = QHBoxLayout()
        bts_ia.addWidget(self.bt_ia, 1)
        self.bt_cmp = QPushButton("Comparar com outro")
        self.bt_cmp.setToolTip("Guarda este item; depois passe o mouse no outro item e aperte Ctrl+D")
        self.bt_cmp.clicked.connect(self._comparar_clicado)
        bts_ia.addWidget(self.bt_cmp)
        corpo.addLayout(bts_ia)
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
        self._url_img = None
        self.lb_img.hide()
        self._por_imagem(IMG.url_item(base=item.base, unico=item.nome if item.raridade == "unico" else None))
        self.lb_props.setText(" &nbsp;·&nbsp; ".join(props))
        self.lb_props.setVisible(bool(props))
        idx = self.cb_status.findData(self.ctx.cfg.get("status_mercado", "securable"))
        self.cb_status.setCurrentIndex(max(0, idx))
        eq = item.eh_equipamento()
        self.cb_slot.setCurrentText(SLOT_POR_CATEGORIA.get(item.categoria or "", self._slot_arma(item)))
        self.cb_slot.setVisible(eq)
        self.bt_equip.setVisible(eq)
        self._atualizar_foco()
        self._atualizar_comparacao()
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
        self._buscando = True
        self.lb_veredito.setText("")
        self.lb_porque.setText("")
        item, filtros, status = self.item, self.filtros, self.cb_status.currentData()
        g = self.geracao
        self.tarefa = Tarefa(lambda: self.ctx.avaliador.avaliar(item, filtros, status, forcar=forcar), self)
        self.tarefa.ok.connect(lambda r: g == self.geracao and self._resultado(r))
        self.tarefa.falha.connect(lambda m: g == self.geracao and self._erro(m))
        self.tarefa.start()

    def _imagem_pronta(self, url):
        if url == self._url_img:
            self._por_imagem(url)

    def _por_imagem(self, url):
        """Mostra a imagem do item embaixo do nome (se ainda não baixou, aparece quando chegar)."""
        if not url:
            return
        self._url_img = url
        pm = IMG.carregador().pixmap(url, 64)
        if pm:
            self.lb_img.setPixmap(pm)
            self.lb_img.show()
            self.adjustSize()

    def _comecar_espera(self, seg):
        self._fim_espera = time.time() + seg
        self._contar_espera()
        self._t_espera.start()

    def _contar_espera(self):
        falta = self._fim_espera - time.time()
        if falta <= 0 or not self._buscando:
            self._t_espera.stop()
            if self._buscando:
                self.lb_preco.setText("Buscando…")
                self.lb_info.setText("")
            return
        self.lb_preco.setText(f"Na fila: {falta:.0f} s")
        self.lb_info.setText("O site de trade deixa poucas buscas por minuto; a sua sai assim que liberar.")

    def _resultado(self, r):
        self._buscando = False
        self.res = r
        if r.icone and not self.lb_img.isVisible():
            self._por_imagem(r.icone)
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
        self._buscando = False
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

    # ---------- comparar dois itens ----------
    def _comparando(self):
        return bool(self.cmp_a and self.item and self.cmp_a.texto != self.item.texto)

    def _comparar_clicado(self):
        if self._comparando():          # já comparando: parar
            self.cmp_a = None
        else:
            self.cmp_a = self.item
        self._atualizar_comparacao()
        self.adjustSize()
        self._posicionar()

    def _atualizar_comparacao(self):
        it, a = self.item, self.cmp_a
        if not it:
            return
        if a and a.texto == it.texto:
            self.bt_cmp.setText("Guardado")
            self.lb_cmp.setText(f"<p style='color:{tema.OURO_CLARO}'>Item guardado para comparar. Agora passe o mouse "
                                "no outro item, no jogo, e aperte Ctrl+D.</p>")
            self.lb_cmp.show()
            self.bt_ia.setText("É bom para a minha build?")
            return
        if not a:
            self.bt_cmp.setText("Comparar com outro")
            self.lb_cmp.hide()
            self.bt_ia.setText("É bom para a minha build?")
            return
        self.bt_cmp.setText("Parar de comparar")
        self.bt_ia.setText("Qual é melhor para a minha build?")
        self.lb_cmp.setText(self._html_comparacao(a, it))
        self.lb_cmp.show()

    @staticmethod
    def _props(item):
        """Defesas e dano base do item ('Armadura: 66', 'Evasão: 16', 'Dano Físico: 5-9'...)."""
        secoes = item.texto.replace("\r\n", "\n").split("--------")
        out = []
        for sec in secoes[1:3]:
            if re.match(r"(?i)\s*(requisitos|requirements|requer)", sec):
                continue
            for l in sec.strip().split("\n"):
                l = l.strip()
                m = re.match(r"^([^:{}]{3,40}):\s*(.+)$", l)
                if m and not re.match(r"(?i)(requisitos|requirements|n[ií]vel do item|item level|classe|raridade|rarity)", m.group(1)):
                    out.append((m.group(1).strip(), m.group(2).strip()))
        return out[:6]

    def _html_comparacao(self, a, b):
        from .foco import NOME, RX_ITEM
        try:
            f = self.ctx.foco_equip(self.ctx.personagem_em_jogo()).get(self.cb_slot.currentText()) or {}
        except Exception:
            f = {}
        grupos = f.get("grupos") or []
        VERDE, NAO = tema.VERDE, "#a0503c"

        def tem(item, g):
            return any(RX_ITEM[g].search(f"{m.texto} {m.texto_en or ''}") for m in item.mods)

        def mods(item):
            linhas = []
            for m in item.mods:
                bom = any(RX_ITEM[g].search(f"{m.texto} {m.texto_en or ''}") for g in grupos)
                cor = VERDE if bom else (tema.APAGADO if m.tipo in ("implicit", "rune", "enchant") else tema.AZUL_MOD)
                linhas.append(f"<span style='color:{cor}'>{'★ ' if bom else ''}{html.escape(m.texto)}</span>")
            return "<br>".join(linhas) or f"<span style='color:{tema.APAGADO}'>sem modificadores</span>"

        def props(item):
            return "<br>".join(f"<span style='color:{tema.APAGADO}'>{html.escape(k)}:</span> {html.escape(v)}"
                               for k, v in self._props(item))

        pa = sum(tem(a, g) for g in grupos)
        pb = sum(tem(b, g) for g in grupos)
        nome_a = html.escape(a.nome or a.base)
        nome_b = html.escape(b.nome or b.base)
        t = [f"<table width='100%' cellspacing='0' cellpadding='3'>"
             f"<tr><td width='50%' style='color:{tema.OURO_CLARO}'><b>A · {nome_a}</b></td>"
             f"<td width='50%' style='color:{tema.OURO_CLARO}'><b>B · {nome_b}</b> (este)</td></tr>"]
        if self._props(a) or self._props(b):
            t.append(f"<tr><td valign='top'>{props(a)}</td><td valign='top'>{props(b)}</td></tr>")
        t.append(f"<tr><td valign='top'>{mods(a)}</td><td valign='top'>{mods(b)}</td></tr>")
        t.append("</table>")
        if grupos:
            t.append(f"<table width='100%' cellspacing='0' cellpadding='2' style='margin-top:6px'>"
                     f"<tr><td style='color:{tema.APAGADO}'>O que a build pede</td>"
                     f"<td align='center' style='color:{tema.OURO_CLARO}'><b>A</b></td>"
                     f"<td align='center' style='color:{tema.OURO_CLARO}'><b>B</b></td></tr>")
            for g in grupos:
                ta, tb = tem(a, g), tem(b, g)
                t.append(f"<tr><td>{html.escape(NOME[g])}</td>"
                         f"<td align='center' style='color:{VERDE if ta else NAO}'>{'✔' if ta else '✘'}</td>"
                         f"<td align='center' style='color:{VERDE if tb else NAO}'>{'✔' if tb else '✘'}</td></tr>")
            t.append("</table>")
        if grupos:
            if pa == pb:
                fim = f"Empate no que a build pede ({pa} de {len(grupos)}). Compare os valores e as defesas, ou pergunte ao conselheiro."
            else:
                melhor = "A" if pa > pb else "B"
                fim = (f"<b style='color:{VERDE}'>{melhor} tem mais do que a build pede</b> "
                       f"(A: {pa}, B: {pb} de {len(grupos)}). Os valores contam: pergunte ao conselheiro para decidir.")
        else:
            fim = "Siga uma build para eu marcar o que ela pede neste espaço."
        return (f"<p style='color:{tema.OURO_CLARO}; margin:0'>Comparando dois itens · "
                f"<span style='color:{VERDE}'>★ = a build pede</span></p>" + "".join(t) + f"<p>{fim}</p>")

    def _salvar(self):
        if self.item:
            self.salvar_equip.emit(self.cb_slot.currentText(), self.item.texto)
            nome = self.ctx.personagem_em_jogo()
            self.bt_equip.setText(f"Salvo em {nome}" if nome else "Salvo")
            QTimer.singleShot(1500, lambda: self.bt_equip.setText("Salvar como equipado"))

    # ---------- IA ----------
    def analise_sem_ia(self, aviso=""):
        """Veredito feito pelo próprio app (para quem não tem o Claude instalado)."""
        from . import veredito as V
        from .arvore import NOME_CLASSE_PT
        nome = self.ctx.personagem_em_jogo()
        slot = self.cb_slot.currentText() if self.item.eh_equipamento() else ""
        try:
            foco = self.ctx.foco_equip(nome) or {}
        except Exception:
            foco = {}
        classe = self.ctx.asc_e_classe(nome)[1] if self.ctx.arvore else None
        pt = NOME_CLASSE_PT.get(classe, classe) if classe else ""
        if self._comparando():
            md = V.comparar(self.cmp_a, self.item, foco.get(slot), classe, pt)
        else:
            nivel = int((self.ctx.info_personagem(nome) or {}).get("nivel") or 0) if nome else 0
            md = V.analisar(self.item, slot, foco.get(slot), foco, self.ctx.equipamento(nome).get(slot), classe, pt,
                            nivel, self.res)
        if not foco:
            md = "_Siga uma build (aba Builds) para eu saber o que ela pede._\n\n" + md
        if aviso:
            md = f"_{aviso}_\n\n" + md
        self.txt_ia.show()
        tema.markdown_destacado(self.txt_ia, md + ("\n\n" + tema.LEGENDA_DESTAQUE if "⟦" in md else ""))
        self.adjustSize()
        self._posicionar()

    def analisar(self):
        if not self.item:
            return
        self.parar_ia()
        self.bt_fixar.setChecked(True)
        from .advisor import achar_claude
        if not achar_claude(self.ctx.cfg.get("claude_exe", "")):
            self.analise_sem_ia()
            return
        preco = ""
        if self.res and self.res.tipico_ex is not None:
            preco = f"\nPreço de mercado estimado: {fmt_ex(self.res.tipico_ex, self.res.taxas)}."
        slot = self.cb_slot.currentText() if self.item.eh_equipamento() else ""
        if self._comparando():
            pergunta = (f"Compare estes dois itens{f' para o slot {slot}' if slot else ''}. Qual é MELHOR para a minha "
                        "build agora (A ou B), e por quê? Compare mod a mod com o que a build pede, as defesas e os "
                        "requisitos. Diga também se algum deles é melhor que o que eu tenho equipado nesse slot. "
                        "Comece com o veredito em uma linha: 'Melhor: A' ou 'Melhor: B'."
                        f"\n\nItem A:\n```\n{self.cmp_a.texto}\n```\n\nItem B:\n```\n{self.item.texto}\n```")
        else:
            pergunta = None
        pergunta = pergunta or (f"Analise este item que eu achei{f' (para o slot {slot})' if slot else ''}. "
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
            self.analise_sem_ia(f"O conselheiro (Claude) não respondeu ({erro[:80]}). Esta é a análise sem IA.")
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
