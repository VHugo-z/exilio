"""Texturas desenhadas em código para o visual 'gasto' dos menus do jogo.

Gera PNGs (pedra, molduras de bronze, botões, abas, campos) que o estilo usa como border-image de 9 partes.
"""
import os
import random
import tempfile

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

VERSAO_TEX = "3"
PASTA = os.path.join(tempfile.gettempdir(), "forja_exilio_tex", VERSAO_TEX)


def _img(w, h):
    im = QImage(w, h, QImage.Format_ARGB32)
    im.fill(Qt.transparent)
    return im


def _ruido(im, amp, rnd, escuro=0.0):
    """Granulado: varia o brilho de cada pixel; 'escuro' é a chance de uma mancha escura (ferrugem/sujeira)."""
    w, h = im.width(), im.height()
    for y in range(h):
        for x in range(w):
            c = im.pixelColor(x, y)
            a = c.alpha()
            if a == 0:
                continue
            d = rnd.randint(-amp, amp)
            if escuro and rnd.random() < escuro:
                d -= rnd.randint(amp, amp * 3)
            c.setRgb(max(0, min(255, c.red() + d)), max(0, min(255, c.green() + d)),
                     max(0, min(255, c.blue() + int(d * 0.8))), a)
            im.setPixelColor(x, y, c)


def _riscos(p, w, h, rnd, n, alfa=(10, 30), claro=False):
    for _ in range(n):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        comp = rnd.uniform(6, 40)
        ang = rnd.uniform(-0.6, 0.6) + (0 if rnd.random() < 0.7 else 1.57)
        import math
        c = QColor(200, 170, 120, rnd.randint(*alfa)) if claro else QColor(0, 0, 0, rnd.randint(*alfa) + 20)
        p.setPen(QPen(c, rnd.uniform(0.5, 1.1)))
        p.drawLine(QPointF(x, y), QPointF(x + math.cos(ang) * comp, y + math.sin(ang) * comp))


def _caminho_chanfrado(r, c):
    """Retângulo com os cantos cortados (como as molduras do jogo)."""
    p = QPainterPath()
    x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
    p.moveTo(x0 + c, y0)
    p.lineTo(x1 - c, y0)
    p.lineTo(x1, y0 + c)
    p.lineTo(x1, y1 - c)
    p.lineTo(x1 - c, y1)
    p.lineTo(x0 + c, y1)
    p.lineTo(x0, y1 - c)
    p.lineTo(x0, y0 + c)
    p.closeSubpath()
    return p


def _bronze(h, claro=1.0):
    g = QLinearGradient(0, 0, 0, h)
    f = lambda r, gg, b: QColor(min(255, int(r * claro)), min(255, int(gg * claro)), min(255, int(b * claro)))
    g.setColorAt(0.0, f(150, 122, 78))
    g.setColorAt(0.35, f(96, 76, 46))
    g.setColorAt(0.65, f(70, 54, 32))
    g.setColorAt(1.0, f(118, 94, 58))
    return g


def _losango(p, cx, cy, d, cor):
    path = QPainterPath(QPointF(cx, cy - d))
    path.lineTo(cx + d, cy)
    path.lineTo(cx, cy + d)
    path.lineTo(cx - d, cy)
    path.closeSubpath()
    p.setBrush(cor)
    p.setPen(QPen(QColor(20, 14, 8), 0.8))
    p.drawPath(path)


# ---------------------------------------------------------------- peças
def pedra(rnd):
    im = QImage(320, 320, QImage.Format_ARGB32)
    im.fill(QColor(13, 11, 9))
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    for _ in range(70):
        cx, cy, r = rnd.uniform(0, 320), rnd.uniform(0, 320), rnd.uniform(15, 90)
        g = QRadialGradient(QPointF(cx, cy), r)
        tom = rnd.choice([(34, 27, 18, 30), (0, 0, 0, 45), (26, 22, 17, 26)])
        g.setColorAt(0, QColor(*tom))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(g)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx, cy), r, r)
    _riscos(p, 320, 320, rnd, 160, (8, 22))
    _riscos(p, 320, 320, rnd, 40, (4, 12), claro=True)
    p.end()
    _ruido(im, 7, rnd, 0.01)
    return im


def painel(rnd, t=96, b=14, claro=1.0, fundo=(15, 12, 9, 238)):
    im = _img(t, t)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(0.5, 0.5, t - 1, t - 1)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(*fundo))
    p.drawPath(_caminho_chanfrado(r, 5))
    _riscos(p, t, t, rnd, 25, (6, 18))
    # bordas: preto, bronze gasto, escuro, brilho fraco
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(0, 0, 0, 230), 1.2))
    p.drawPath(_caminho_chanfrado(r, 5))
    p.setPen(QPen(_bronze(t, claro), 2.2))
    p.drawPath(_caminho_chanfrado(r.adjusted(2, 2, -2, -2), 4))
    p.setPen(QPen(QColor(0, 0, 0, 200), 1))
    p.drawPath(_caminho_chanfrado(r.adjusted(4, 4, -4, -4), 3))
    p.setPen(QPen(QColor(210, 170, 110, 28), 1))
    p.drawPath(_caminho_chanfrado(r.adjusted(5.5, 5.5, -5.5, -5.5), 2))
    # enfeites de canto
    for cx, cy in ((7, 7), (t - 7, 7), (7, t - 7), (t - 7, t - 7)):
        _losango(p, cx, cy, 3.6, QColor(int(168 * claro), int(138 * claro), int(84 * claro)))
    p.end()
    _ruido(im, 9, rnd, 0.025)
    return im


def botao(rnd, w=72, h=34, estilo="normal"):
    cfg = {
        "normal": ((44, 35, 24), (14, 11, 8), 1.0, (225, 205, 160, 0)),
        "hover": ((62, 47, 28), (20, 15, 9), 1.35, (255, 190, 110, 38)),
        "press": ((12, 10, 7), (30, 24, 16), 0.9, (0, 0, 0, 0)),
        "principal": ((84, 58, 24), (26, 18, 9), 1.25, (255, 200, 120, 18)),
        "principal_hover": ((108, 74, 30), (34, 23, 11), 1.5, (255, 200, 120, 45)),
        "desligado": ((24, 21, 17), (12, 11, 9), 0.6, (0, 0, 0, 0)),
    }[estilo]
    topo, base, claro, brilho = cfg
    im = _img(w, h)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(0.5, 0.5, w - 1, h - 1)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor(*topo))
    g.setColorAt(0.55, QColor(*[int((a + b) / 2) for a, b in zip(topo, base)]))
    g.setColorAt(1, QColor(*base))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawPath(_caminho_chanfrado(r, 4))
    if brilho[3]:
        rg = QRadialGradient(QPointF(w / 2, h * 0.15), w * 0.6)
        rg.setColorAt(0, QColor(*brilho))
        rg.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(rg)
        p.drawPath(_caminho_chanfrado(r, 4))
    _riscos(p, w, h, rnd, 10, (5, 15))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(0, 0, 0, 240), 1.2))
    p.drawPath(_caminho_chanfrado(r, 4))
    p.setPen(QPen(_bronze(h, claro), 1.6))
    p.drawPath(_caminho_chanfrado(r.adjusted(1.8, 1.8, -1.8, -1.8), 3))
    p.setPen(QPen(QColor(255, 230, 180, 30 if estilo != "press" else 0), 1))
    p.drawLine(QPointF(6, 4.5), QPointF(w - 6, 4.5))
    p.end()
    _ruido(im, 8, rnd, 0.02)
    return im


def campo(rnd, w=48, h=30, foco=False):
    im = _img(w, h)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(0.5, 0.5, w - 1, h - 1)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(6, 5, 4, 240))
    p.drawRect(r)
    sombra = QLinearGradient(0, 0, 0, 7)
    sombra.setColorAt(0, QColor(0, 0, 0, 160))
    sombra.setColorAt(1, QColor(0, 0, 0, 0))
    p.setBrush(sombra)
    p.drawRect(QRectF(1, 1, w - 2, 7))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(122, 98, 62) if foco else QColor(48, 39, 27), 1))
    p.drawRect(r)
    p.setPen(QPen(QColor(70, 57, 38, 120), 1))
    p.drawLine(QPointF(1, h - 1.5), QPointF(w - 1, h - 1.5))
    p.end()
    _ruido(im, 4, rnd)
    return im


def aba(rnd, w=96, h=36, sel=False):
    im = _img(w, h)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    i = 9
    path = QPainterPath(QPointF(0.5, h))
    path.lineTo(i, 1)
    path.lineTo(w - i, 1)
    path.lineTo(w - 0.5, h)
    path.closeSubpath()
    g = QLinearGradient(0, 0, 0, h)
    if sel:
        g.setColorAt(0, QColor(104, 64, 26))
        g.setColorAt(0.45, QColor(52, 35, 18))
        g.setColorAt(1, QColor(18, 14, 10))
    else:
        g.setColorAt(0, QColor(36, 29, 21))
        g.setColorAt(1, QColor(11, 9, 7))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawPath(path)
    _riscos(p, w, h, rnd, 8, (5, 14))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(0, 0, 0, 230), 1.2))
    p.drawPath(path)
    p.setPen(QPen(_bronze(h, 1.4 if sel else 0.85), 1.6))
    inner = QPainterPath(QPointF(2.5, h))
    inner.lineTo(i + 1.2, 2.6)
    inner.lineTo(w - i - 1.2, 2.6)
    inner.lineTo(w - 2.5, h)
    p.drawPath(inner)
    if sel:
        _losango(p, w / 2, 2.6, 3, QColor(200, 166, 99))
    p.end()
    _ruido(im, 7, rnd, 0.015)
    return im


def linha_sel(rnd, w=120, h=26):
    im = _img(w, h)
    p = QPainter(im)
    g = QLinearGradient(0, 0, w, 0)
    g.setColorAt(0, QColor(132, 76, 26, 235))
    g.setColorAt(0.5, QColor(86, 48, 16, 200))
    g.setColorAt(1, QColor(40, 22, 8, 120))
    p.fillRect(QRectF(0, 0, w, h), g)
    gv = QLinearGradient(0, 0, 0, h)
    gv.setColorAt(0, QColor(255, 200, 130, 40))
    gv.setColorAt(0.5, QColor(0, 0, 0, 0))
    gv.setColorAt(1, QColor(0, 0, 0, 60))
    p.fillRect(QRectF(0, 0, w, h), gv)
    p.setPen(QPen(QColor(190, 140, 70, 170), 1))
    p.drawLine(0, 0, w, 0)
    p.setPen(QPen(QColor(60, 34, 12, 220), 1))
    p.drawLine(0, h - 1, w, h - 1)
    p.end()
    _ruido(im, 6, rnd)
    return im


def barra(rnd, w=12, h=48):
    im = _img(w, h)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w, 0)
    g.setColorAt(0, QColor(54, 42, 26))
    g.setColorAt(0.5, QColor(112, 88, 54))
    g.setColorAt(1, QColor(46, 36, 22))
    p.setBrush(g)
    p.setPen(QPen(QColor(0, 0, 0, 220), 1))
    p.drawRoundedRect(QRectF(1.5, 0.5, w - 3, h - 1), 2, 2)
    p.end()
    _ruido(im, 10, rnd, 0.03)
    return im


def gerar():
    """Gera (uma vez por versão) e devolve {nome: caminho com barras normais}."""
    os.makedirs(PASTA, exist_ok=True)
    rnd = random.Random(1311)
    pecas = {
        "pedra": lambda: pedra(rnd),
        "painel": lambda: painel(rnd),
        "painel_claro": lambda: painel(rnd, claro=1.3, fundo=(22, 17, 12, 242)),
        "btn": lambda: botao(rnd),
        "btn_hover": lambda: botao(rnd, estilo="hover"),
        "btn_press": lambda: botao(rnd, estilo="press"),
        "btn_principal": lambda: botao(rnd, estilo="principal"),
        "btn_principal_hover": lambda: botao(rnd, estilo="principal_hover"),
        "btn_off": lambda: botao(rnd, estilo="desligado"),
        "campo": lambda: campo(rnd),
        "campo_foco": lambda: campo(rnd, foco=True),
        "aba": lambda: aba(rnd),
        "aba_sel": lambda: aba(rnd, sel=True),
        "linha_sel": lambda: linha_sel(rnd),
        "barra": lambda: barra(rnd),
    }
    saida = {}
    for nome, fn in pecas.items():
        c = os.path.join(PASTA, nome + ".png")
        if not os.path.isfile(c):
            fn().save(c)
        saida[nome] = c.replace("\\", "/")
    return saida
