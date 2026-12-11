"""Visual no estilo da interface do Path of Exile 2: pedra escura, bronze, placas douradas e versalete.

Tudo é desenhado em código (gradientes e formas), sem usar arte do jogo.
"""
import os
import random
import tempfile

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QPushButton, QTabBar, QWidget

from . import texturas

TEX = {}

FONTE = "Palatino Linotype"

FUNDO = "#0b0907"
PAINEL = "#13100c"
PAINEL2 = "#1b1610"
BORDA = "#3a2f21"
BRONZE = "#6b5536"
OURO = "#c9a663"
OURO_CLARO = "#ead9a8"
TEXTO = "#d8cbb0"
BEGE = "#b3a17f"
APAGADO = "#7f735f"
BRANCO = "#ece6d8"
AZUL_MOD = "#8888ff"
VERDE = "#8fc46f"
VERMELHO = "#d0614f"
AZUL = "#7fa9d8"
SEL_A, SEL_B = "#7a4515", "#3b210b"

COR_RARIDADE = {"normal": "#c8c8c8", "magico": "#8888ff", "raro": "#ffff77", "unico": "#af6025",
                "moeda": "#aa9e82", "gema": "#1ba29b", "carta": "#c8c8c8"}
COR_MOLDURA = {"normal": "#6f6f6f", "magico": "#3d3d9e", "raro": "#9c8132", "unico": "#8a4a1c",
               "moeda": "#6f6656", "gema": "#1b6f6a", "carta": "#6f6f6f"}


def cor_tier(t):
    if t is None:
        return APAGADO
    return {1: "#ffd15c", 2: "#9be36b", 3: "#6fcf97"}.get(t, "#a89c88" if t <= 5 else "#6f665a")


def fonte(tam=10.0, versalete=True, negrito=False):
    f = QFont(FONTE)
    f.setPointSizeF(tam)
    if versalete:
        f.setCapitalization(QFont.SmallCaps)
    if negrito:
        f.setWeight(QFont.DemiBold)
    return f


# ---------------------------------------------------------------- texturas geradas
PASTA_TEX = os.path.join(tempfile.gettempdir(), "forja_exilio_tex")


def _gerar_texturas():
    os.makedirs(PASTA_TEX, exist_ok=True)
    caminhos = {}
    # pedra escura com ruído
    rnd = random.Random(7)
    img = QImage(256, 256, QImage.Format_RGB32)
    for y in range(256):
        for x in range(256):
            v = 11 + rnd.randint(0, 7)
            img.setPixelColor(x, y, QColor(v + 2, v, v - 3 if v > 3 else 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    for _ in range(40):   # manchas suaves
        cx, cy, r = rnd.randint(0, 256), rnd.randint(0, 256), rnd.randint(20, 70)
        g = QRadialGradient(QPointF(cx, cy), r)
        g.setColorAt(0, QColor(30, 24, 16, 26))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(g)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx, cy), r, r)
    p.end()
    caminhos["pedra"] = os.path.join(PASTA_TEX, "pedra.png")
    img.save(caminhos["pedra"])

    def desenhar(nome, fn, tam=18):
        pm = QPixmap(tam, tam)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        fn(q, tam)
        q.end()
        caminhos[nome] = os.path.join(PASTA_TEX, nome + ".png")
        pm.save(caminhos[nome])

    def circulo(q, t, marcado):
        g = QRadialGradient(QPointF(t / 2, t / 2 - 2), t / 2)
        g.setColorAt(0, QColor("#2a241b"))
        g.setColorAt(1, QColor("#0c0a08"))
        q.setBrush(g)
        q.setPen(QPen(QColor("#8a7552"), 1.4))
        q.drawEllipse(QRectF(1.5, 1.5, t - 3, t - 3))
        if marcado:
            pen = QPen(QColor("#f2e6c4"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            q.setPen(pen)
            q.setBrush(Qt.NoBrush)
            path = QPainterPath(QPointF(t * 0.28, t * 0.52))
            path.lineTo(t * 0.44, t * 0.68)
            path.lineTo(t * 0.74, t * 0.32)
            q.drawPath(path)

    desenhar("check_nao", lambda q, t: circulo(q, t, False))
    desenhar("check_sim", lambda q, t: circulo(q, t, True))

    def seta(q, t):
        q.setBrush(QColor(OURO))
        q.setPen(Qt.NoPen)
        path = QPainterPath(QPointF(t * 0.22, t * 0.36))
        path.lineTo(t * 0.78, t * 0.36)
        path.lineTo(t * 0.5, t * 0.70)
        path.closeSubpath()
        q.drawPath(path)

    desenhar("seta", seta, 14)
    return {k: v.replace("\\", "/") for k, v in caminhos.items()}


def qss():
    t = _gerar_texturas()
    x = texturas.gerar()
    t.update(x)
    TEX.update(t)
    return f"""
* {{ font-family: '{FONTE}'; color: {TEXTO}; }}
QMainWindow, QDialog {{ background: {FUNDO}; }}
QFrame#moldura {{ border-image: url("{t['painel']}") 14 14 14 14 repeat repeat; border-width: 14px; padding: -6px; }}
QFrame#moldura_clara {{ border-image: url("{t['painel_claro']}") 14 14 14 14 repeat repeat; border-width: 14px; padding: -6px; }}
QTabWidget::pane {{ border-image: url("{t['painel']}") 14 14 14 14 repeat repeat; border-width: 14px; top: -2px; }}
QTabBar::tab {{ border-image: url("{t['aba']}") 10 12 2 12 stretch stretch; border-width: 10px 12px 2px 12px;
               color: #8a7a62; padding: -2px 10px 4px 10px; margin-right: -4px; min-width: 80px; min-height: 22px; }}
QTabBar::tab:selected {{ border-image: url("{t['aba_sel']}") 10 12 2 12 stretch stretch; color: #f3e2b6; }}
QTabBar::tab:hover:!selected {{ color: {OURO_CLARO}; }}
QLabel#dica {{ color: {APAGADO}; }}
QLabel#valor {{ color: {BRANCO}; }}
QLabel#cartao {{ border-image: url("{t['painel_claro']}") 14 14 14 14 repeat repeat; border-width: 14px; padding: -2px 2px; }}
QPushButton {{ border-image: url("{t['btn']}") 8 8 8 8 stretch stretch; border-width: 8px; padding: -1px 8px;
              color: #d9c9a3; min-height: 16px; }}
QPushButton:hover {{ border-image: url("{t['btn_hover']}") 8 8 8 8 stretch stretch; color: #fff0c8; }}
QPushButton:pressed, QPushButton:checked {{ border-image: url("{t['btn_press']}") 8 8 8 8 stretch stretch; }}
QPushButton:disabled {{ border-image: url("{t['btn_off']}") 8 8 8 8 stretch stretch; color: #5f5646; }}
QPushButton#principal {{ border-image: url("{t['btn_principal']}") 8 8 8 8 stretch stretch; color: #f6e4b4; }}
QPushButton#principal:hover {{ border-image: url("{t['btn_principal_hover']}") 8 8 8 8 stretch stretch; color: #fff4d6; }}
QPushButton#principal:pressed {{ border-image: url("{t['btn_press']}") 8 8 8 8 stretch stretch; }}
QPushButton#principal:disabled {{ border-image: url("{t['btn_off']}") 8 8 8 8 stretch stretch; color: #5f5646; }}
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox, QTextBrowser, QListWidget, QTableWidget, QTreeWidget {{
    border-image: url("{t['campo']}") 5 5 5 5 repeat repeat; border-width: 5px; padding: 0px 3px; color: {TEXTO};
    selection-background-color: {SEL_A}; selection-color: {OURO_CLARO}; background: transparent; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-image: url("{t['campo_foco']}") 5 5 5 5 stretch stretch; }}
QLineEdit, QComboBox, QSpinBox {{ min-height: 20px; }}
QComboBox {{ padding-right: 20px; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{ image: url("{t['seta']}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: #0c0a07; border: 1px solid {BRONZE}; selection-background-color: {SEL_A}; outline: 0; }}
QListWidget {{ outline: 0; }}
QListWidget::item {{ padding: 6px 8px; border-bottom: 1px solid rgba(70, 56, 36, 70); color: {BEGE}; }}
QListWidget::item:hover {{ color: {OURO_CLARO}; background: rgba(90, 60, 25, 45); }}
QListWidget::item:selected {{ border-image: url("{t['linha_sel']}") 2 2 2 2 stretch stretch; color: #fbebc0; }}
QHeaderView::section {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #2a2016, stop:1 #120e0a); color: {OURO};
    border: none; border-bottom: 1px solid {BRONZE}; padding: 5px; }}
QTableWidget {{ gridline-color: rgba(70, 56, 36, 70); }}
QTreeWidget {{ outline: 0; }}
QTreeWidget::item {{ padding: 3px 2px; border-bottom: 1px solid rgba(70, 56, 36, 60); }}
QTreeWidget::item:hover {{ background: rgba(90, 60, 25, 45); }}
QTreeWidget::item:selected {{ background: {SEL_A}; color: #fbebc0; }}
QTableWidget::item:selected {{ background: {SEL_A}; }}
QCheckBox {{ spacing: 8px; color: {BEGE}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; }}
QCheckBox::indicator:unchecked {{ image: url("{t['check_nao']}"); }}
QCheckBox::indicator:checked {{ image: url("{t['check_sim']}"); }}
QScrollBar:vertical {{ background: rgba(0, 0, 0, 120); width: 12px; border: none; }}
QScrollBar::handle:vertical {{ border-image: url("{t['barra']}") 4 2 4 2 stretch stretch; border-width: 4px 2px; min-height: 26px; }}
QScrollBar:horizontal {{ background: rgba(0, 0, 0, 120); height: 10px; }}
QScrollBar::handle:horizontal {{ background: #4a3c27; min-width: 26px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QToolTip {{ background: #050403; color: {TEXTO}; border: 1px solid {BRONZE}; padding: 6px; }}
QSplitter::handle {{ background: {BORDA}; }}
QProgressBar {{ border-image: url("{t['campo']}") 5 5 5 5 stretch stretch; border-width: 5px; text-align: center;
    color: #f3e2b6; min-height: 12px; background: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #a8782e, stop:0.5 #6b4818, stop:1 #3a250b); }}
QMenu {{ background: #0e0b08; border: 1px solid {BRONZE}; }}
QMenu::item {{ padding: 6px 22px; color: {BEGE}; }}
QMenu::item:selected {{ background: {SEL_A}; color: {OURO_CLARO}; }}
QSizeGrip {{ background: transparent; }}
"""


CSS_DOC = f"""
body {{ font-family: '{FONTE}'; }}
h1, h2, h3, h4 {{ color: {OURO_CLARO}; font-variant: small-caps; font-weight: normal; }}
h2 {{ margin-top: 14px; }}
a {{ color: {AZUL}; }}
b, strong {{ color: {BRANCO}; }}
code {{ color: {OURO_CLARO}; }}
th {{ color: {OURO}; text-align: left; font-weight: normal; }}
td, th {{ padding: 3px 8px; border-bottom: 1px solid {BORDA}; }}
"""


def aplicar_versalete(raiz):
    """Põe versalete (como o jogo) em botões, abas e títulos."""
    for w in [raiz] + raiz.findChildren(QWidget):
        if isinstance(w, (QPushButton, QTabBar)) or w.objectName() in ("secao", "rotulo"):
            f = w.font()
            f.setFamily(FONTE)
            f.setCapitalization(QFont.SmallCaps)
            w.setFont(f)


# ---------------------------------------------------------------- peças desenhadas
class PlacaTitulo(QWidget):
    """Placa dourada com o título, como o 'Options' / 'Character' do jogo."""

    def __init__(self, texto, parent=None, largura=300):
        super().__init__(parent)
        self.texto = texto
        self.setFixedSize(largura, 46)

    def setText(self, t):
        self.texto = t
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        # asas/ornamentos laterais
        orn = QColor("#5e4a28")
        p.setPen(QPen(orn, 1.2))
        for lado in (-1, 1):
            cx = w / 2 + lado * (w / 2 - 14)
            p.drawLine(QPointF(w / 2 + lado * 40, h / 2), QPointF(cx, h / 2))
            p.drawLine(QPointF(cx, h / 2), QPointF(cx - lado * 10, h / 2 - 6))
            p.drawLine(QPointF(cx, h / 2), QPointF(cx - lado * 10, h / 2 + 6))
        # placa
        m = 30
        path = QPainterPath()
        path.moveTo(m, h / 2)
        path.lineTo(m + 14, 7)
        path.lineTo(w - m - 14, 7)
        path.lineTo(w - m, h / 2)
        path.lineTo(w - m - 14, h - 7)
        path.lineTo(m + 14, h - 7)
        path.closeSubpath()
        g = QLinearGradient(0, 7, 0, h - 7)
        g.setColorAt(0, QColor("#d9bd7a"))
        g.setColorAt(0.45, QColor("#9b7a3c"))
        g.setColorAt(0.55, QColor("#7d5f2a"))
        g.setColorAt(1, QColor("#c8a865"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#2b1f0c"), 1.5))
        p.drawPath(path)
        inner = QPainterPath()
        inner.moveTo(m + 6, h / 2)
        inner.lineTo(m + 17, 11)
        inner.lineTo(w - m - 17, 11)
        inner.lineTo(w - m - 6, h / 2)
        inner.lineTo(w - m - 17, h - 11)
        inner.lineTo(m + 17, h - 11)
        inner.closeSubpath()
        p.setPen(QPen(QColor(255, 240, 200, 90), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(inner)
        # texto com sombra
        f = fonte(14.5)
        p.setFont(f)
        r = QRectF(0, 0, w, h)
        p.setPen(QColor(30, 18, 4, 220))
        p.drawText(r.translated(1, 1.5), Qt.AlignCenter, self.texto)
        p.setPen(QColor("#fff3d2"))
        p.drawText(r, Qt.AlignCenter, self.texto)
        p.end()


class BotaoFechar(QAbstractButton):
    """Botão redondo vermelho com X, igual ao do jogo."""

    def __init__(self, parent=None, tam=26):
        super().__init__(parent)
        self.setFixedSize(tam, tam)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        return self.size()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self.width()
        g = QRadialGradient(QPointF(t * 0.45, t * 0.38), t * 0.6)
        quente = self.underMouse()
        g.setColorAt(0, QColor("#e0533a" if quente else "#c43a24"))
        g.setColorAt(1, QColor("#5e1309"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#d9bd7a"), 1.6))
        p.drawEllipse(QRectF(1.5, 1.5, t - 3, t - 3))
        p.setPen(QPen(QColor("#fbe9d6"), 2.2, Qt.SolidLine, Qt.RoundCap))
        a, b = t * 0.34, t * 0.66
        p.drawLine(QPointF(a, a), QPointF(b, b))
        p.drawLine(QPointF(b, a), QPointF(a, b))
        p.end()

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


_LATERAIS = []


def lateral(w, minimo, maximo):
    """Painel lateral com largura entre mínimo (janela de 900 px) e máximo (janela de 1280 px ou mais)."""
    _LATERAIS.append((w, minimo, maximo))
    w.setFixedWidth(maximo)


def ajustar_laterais(largura_janela):
    f = max(0.0, min(1.0, (largura_janela - 900) / (1280 - 900)))
    for w, mi, ma in _LATERAIS:
        try:
            w.setFixedWidth(int(mi + (ma - mi) * f))
        except RuntimeError:   # painel já destruído
            pass


class BotaoProcurar(QAbstractButton):
    """Botão pequeno com seta circular e texto ao lado (procurar atualização), no estilo dos botões da janela."""

    def __init__(self, texto, parent=None):
        super().__init__(parent)
        self.texto = texto
        self.setCursor(Qt.PointingHandCursor)
        self._ajustar()

    def setText(self, t):
        self.texto = t
        self._ajustar()
        self.update()

    def _ajustar(self):
        from PySide6.QtGui import QFontMetrics
        self.setFixedSize(30 + QFontMetrics(fonte(9.5)).horizontalAdvance(self.texto) + 6, 26)

    def sizeHint(self):
        return self.size()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = 22
        y0 = (self.height() - t) / 2
        quente = self.underMouse() and self.isEnabled()
        g = QRadialGradient(QPointF(t * 0.45, y0 + t * 0.38), t * 0.6)
        g.setColorAt(0, QColor("#4a3c26" if quente else "#33291a"))
        g.setColorAt(1, QColor("#120e09"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#a8884e"), 1.3))
        p.drawEllipse(QRectF(1.5, y0 + 1.5, t - 3, t - 3))
        # seta circular
        cor = QColor(OURO_CLARO if self.isEnabled() else APAGADO)
        p.setPen(QPen(cor, 1.7, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        r = QRectF(t * 0.28, y0 + t * 0.28, t * 0.44, t * 0.44)
        p.drawArc(r, 60 * 16, 270 * 16)
        cx, cy = r.center().x() + r.width() / 2 * 0.5, r.top() + r.height() * 0.07
        p.setBrush(cor)
        p.setPen(Qt.NoPen)
        pt = QPainterPath()
        pt.moveTo(cx + 3.2, cy)
        pt.lineTo(cx - 1.8, cy - 3.0)
        pt.lineTo(cx - 1.2, cy + 3.2)
        pt.closeSubpath()
        p.drawPath(pt)
        # texto
        p.setFont(fonte(9.5))
        p.setPen(QColor(OURO_CLARO if quente else ("#b89c66" if self.isEnabled() else APAGADO)))
        p.drawText(QRectF(t + 6, 0, self.width() - t - 6, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.texto)
        p.end()

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


class BotaoJanela(QAbstractButton):
    """Botão pequeno de minimizar, no mesmo estilo."""

    def __init__(self, simbolo="min", parent=None, tam=26):
        super().__init__(parent)
        self.simbolo = simbolo
        self.setFixedSize(tam, tam)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        return self.size()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self.width()
        g = QRadialGradient(QPointF(t * 0.45, t * 0.38), t * 0.6)
        g.setColorAt(0, QColor("#4a3c26" if self.underMouse() else "#33291a"))
        g.setColorAt(1, QColor("#120e09"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#a8884e"), 1.4))
        p.drawEllipse(QRectF(1.5, 1.5, t - 3, t - 3))
        p.setPen(QPen(QColor(OURO_CLARO), 2, Qt.SolidLine, Qt.RoundCap))
        if self.simbolo == "max":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(OURO_CLARO), 1.6))
            p.drawRect(QRectF(t * 0.32, t * 0.33, t * 0.36, t * 0.33))
        elif self.simbolo == "restaurar":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(OURO_CLARO), 1.4))
            p.drawRect(QRectF(t * 0.38, t * 0.29, t * 0.30, t * 0.27))
            p.setBrush(QColor(30, 24, 16))
            p.drawRect(QRectF(t * 0.30, t * 0.40, t * 0.30, t * 0.27))
        else:
            p.drawLine(QPointF(t * 0.32, t * 0.56), QPointF(t * 0.68, t * 0.56))
        p.end()

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


class Separador(QWidget):
    """Linha decorativa com losango no meio (como os divisores do tooltip de item)."""

    def __init__(self, cor=None, parent=None):
        super().__init__(parent)
        self.cor = QColor(cor or BRONZE)
        self.setFixedHeight(9)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, w, 0)
        c0 = QColor(self.cor)
        c0.setAlpha(0)
        g.setColorAt(0, c0)
        g.setColorAt(0.5, self.cor)
        g.setColorAt(1, c0)
        p.setPen(QPen(QBrush(g), 1))
        p.drawLine(QPointF(4, h / 2), QPointF(w - 4, h / 2))
        p.setBrush(self.cor)
        p.setPen(Qt.NoPen)
        d = 3.2
        cx = w / 2
        path = QPainterPath(QPointF(cx, h / 2 - d))
        path.lineTo(cx + d, h / 2)
        path.lineTo(cx, h / 2 + d)
        path.lineTo(cx - d, h / 2)
        path.closeSubpath()
        p.drawPath(path)
        p.end()


class Secao(QLabel):
    """Título de seção numa faixa marrom que some para a direita, como o nome do personagem no jogo."""

    def __init__(self, texto, parent=None, tam=12.5):
        super().__init__(texto, parent)
        self.setObjectName("secao")
        self.setFont(fonte(tam))
        self.setStyleSheet(f"color:{OURO_CLARO}; background: transparent;")
        self.setContentsMargins(16, 3, 8, 5)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0, QColor(78, 50, 22, 210))
        g.setColorAt(0.45, QColor(48, 31, 14, 150))
        g.setColorAt(1, QColor(20, 14, 8, 0))
        p.fillRect(QRectF(0, 1, w, h - 3), g)
        gl = QLinearGradient(0, 0, w, 0)
        gl.setColorAt(0, QColor(176, 140, 82, 230))
        gl.setColorAt(0.7, QColor(107, 85, 54, 90))
        gl.setColorAt(1, QColor(107, 85, 54, 0))
        p.setPen(QPen(QBrush(gl), 1.2))
        p.drawLine(QPointF(0, h - 1.5), QPointF(w, h - 1.5))
        gt = QLinearGradient(0, 0, w * 0.6, 0)
        gt.setColorAt(0, QColor(150, 115, 65, 120))
        gt.setColorAt(1, QColor(150, 115, 65, 0))
        p.setPen(QPen(QBrush(gt), 1))
        p.drawLine(QPointF(0, 1), QPointF(w * 0.6, 1))
        path = QPainterPath(QPointF(7, h / 2 - 4))
        path.lineTo(11, h / 2 - 1)
        path.lineTo(7, h / 2 + 2)
        path.lineTo(3, h / 2 - 1)
        path.closeSubpath()
        p.setBrush(QColor(OURO))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
        p.end()
        super().paintEvent(e)


class Moldura(QFrame):
    """Painel escuro com moldura de bronze gasto (desenhada pelo estilo)."""

    def __init__(self, parent=None, clara=False):
        super().__init__(parent)
        self.setObjectName("moldura_clara" if clara else "moldura")


class Fundo(QWidget):
    """Fundo de pedra com vinheta escura nas bordas, como os menus do jogo."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pedra = None

    def paintEvent(self, e):
        p = QPainter(self)
        if self._pedra is None and TEX.get("pedra"):
            self._pedra = QPixmap(TEX["pedra"])
        r = self.rect()
        if self._pedra:
            p.drawTiledPixmap(r, self._pedra)
        else:
            p.fillRect(r, QColor(FUNDO))
        g = QRadialGradient(QPointF(r.center()), max(r.width(), r.height()) * 0.75)
        g.setColorAt(0.0, QColor(40, 28, 14, 40))
        g.setColorAt(0.55, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(0, 0, 0, 200))
        p.fillRect(r, g)
        topo = QLinearGradient(0, 0, 0, 70)
        topo.setColorAt(0, QColor(90, 60, 25, 45))
        topo.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(0, 0, r.width(), 70), topo)
        p.end()


class Rotulo(QLabel):
    def __init__(self, texto="", cor=BEGE, tam=10.5, versalete=True, parent=None):
        super().__init__(texto, parent)
        self.setFont(fonte(tam, versalete))
        self.setStyleSheet(f"color:{cor};")


# ---------------------------------------------------------------- ícone do app
def desenhar_icone(tam=256):
    pm = QPixmap(tam, tam)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = tam / 256
    g = QRadialGradient(QPointF(128 * s, 110 * s), 140 * s)
    g.setColorAt(0, QColor("#3b2a17"))
    g.setColorAt(1, QColor("#0d0a07"))
    p.setBrush(QBrush(g))
    p.setPen(QPen(QColor(OURO), 8 * s))
    p.drawEllipse(QRectF(8 * s, 8 * s, 240 * s, 240 * s))
    ch = QPainterPath()
    ch.moveTo(128 * s, 34 * s)
    ch.cubicTo(150 * s, 70 * s, 178 * s, 88 * s, 160 * s, 128 * s)
    ch.cubicTo(150 * s, 146 * s, 106 * s, 146 * s, 96 * s, 128 * s)
    ch.cubicTo(84 * s, 104 * s, 104 * s, 92 * s, 108 * s, 72 * s)
    ch.cubicTo(118 * s, 86 * s, 120 * s, 96 * s, 126 * s, 100 * s)
    ch.cubicTo(132 * s, 80 * s, 120 * s, 56 * s, 128 * s, 34 * s)
    gc = QLinearGradient(QPointF(0, 34 * s), QPointF(0, 146 * s))
    gc.setColorAt(0, QColor("#ffe08a"))
    gc.setColorAt(1, QColor("#e2672b"))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(gc))
    p.drawPath(ch)
    b = QPainterPath()
    for i, (x, y) in enumerate([(46, 150), (206, 150), (196, 170), (160, 176), (150, 196), (176, 214),
                                (80, 214), (106, 196), (96, 176), (66, 170)]):
        (b.moveTo if i == 0 else b.lineTo)(x * s, y * s)
    b.closeSubpath()
    gb = QLinearGradient(QPointF(0, 150 * s), QPointF(0, 214 * s))
    gb.setColorAt(0, QColor(OURO_CLARO))
    gb.setColorAt(1, QColor("#8a6326"))
    p.setBrush(QBrush(gb))
    p.drawPath(b)
    p.end()
    return pm


def logo(altura=None):
    """Logo do Path of Exile 2 (forja/recursos/logo.png); cai no ícone desenhado se faltar."""
    from .base import recurso
    pm = QPixmap(recurso("recursos", "logo.png"))
    if pm.isNull():
        return desenhar_icone(altura or 64)
    return pm.scaledToHeight(altura, Qt.SmoothTransformation) if altura else pm


def icone():
    pm = logo()
    ic = QIcon()
    lado = max(pm.width(), pm.height())
    quadrado = QPixmap(lado, lado)
    quadrado.fill(Qt.transparent)
    p = QPainter(quadrado)
    p.drawPixmap((lado - pm.width()) // 2, (lado - pm.height()) // 2, pm)
    p.end()
    for t in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(quadrado.scaled(t, t, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return ic


# ---------------------------------------------------------------- respostas do conselheiro
LEGENDA_DESTAQUE = "Em dourado: o que vem da sua build e da sua classe."


def markdown_destacado(browser, md):
    """Mostra o markdown e pinta de dourado os trechos que o conselheiro marcou com ⟦ ⟧ (o que vem da build)."""
    from PySide6.QtCore import QRegularExpression
    from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
    browser.setMarkdown(md)
    doc = browser.document()
    rx = QRegularExpression("⟦([^⟦⟧]*)⟧")
    cur = QTextCursor(doc)
    while True:
        c = doc.find(rx, cur)
        if c.isNull():
            break
        fmt = QTextCharFormat(c.charFormat())
        fmt.setBackground(QColor("#3b2f12"))
        fmt.setForeground(QColor(OURO_CLARO))
        fmt.setFontWeight(QFont.Bold)
        c.insertText(c.selectedText()[1:-1], fmt)
        cur = c
    return "⟦" in md
