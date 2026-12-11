"""Desenho interativo da árvore de passivas (zoom, arrasto, busca, caminho)."""
import json
import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView, QMenu

from . import tema
from .arvore import PASTA

# tamanho de exibição (unidades da árvore) por tipo de nó: (ícone, moldura)
TAMANHOS = {"normal": (54, 78), "notavel": (80, 116), "keystone": (110, 160), "joia": (70, 110),
            "asc_normal": (64, 96), "asc_notavel": (92, 128), "asc_inicio": (50, 70), "classe": (0, 0)}



# escolha de atributo nos nós "+5 a qualquer atributo" (cores das gemas do jogo)
ATRIB_COR = {"str": ("#d0614f", "F"), "dex": ("#79c26a", "D"), "int": ("#6f9ee0", "I")}
ATRIB_NOME = {"str": "Força", "dex": "Destreza", "int": "Inteligência"}

class Sprites:
    def __init__(self, nome):
        self.img = QImage(os.path.join(PASTA, "assets", nome + ".webp"))
        with open(os.path.join(PASTA, "assets", nome + ".json"), encoding="utf-8") as f:
            self.frames = json.load(f)["frames"]
        self.cache = {}

    def pegar(self, chave):
        if chave in self.cache:
            return self.cache[chave]
        fr = self.frames.get(chave)
        pm = None
        if fr:
            r = fr["frame"]
            pm = QPixmap.fromImage(self.img.copy(r["x"], r["y"], r["w"], r["h"]))
        self.cache[chave] = pm
        return pm


class ItemNo(QGraphicsItem):
    def __init__(self, visao, no, pos):
        super().__init__()
        self.v, self.no = visao, no
        self.setPos(pos)
        self.estado = "nada"       # nada | pego | proximo | plano | caminho
        self.busca = False
        self.selecionado = False
        t = no.tipo
        if no.asc:
            t = "asc_notavel" if t == "notavel" else ("asc_inicio" if t == "asc_inicio" else "asc_normal")
        self.chave_tam = t
        self.ic, self.fr = TAMANHOS.get(t, TAMANHOS["normal"])
        if no.tipo == "classe":
            self.ic, self.fr = 0, 260
        self.setAcceptHoverEvents(True)
        self.setToolTip(self._tooltip())
        self.setZValue(2)
        self.setCacheMode(QGraphicsItem.DeviceCoordinateCache)

    def boundingRect(self):
        m = self.fr / 2 + 16
        return QRectF(-m, -m, 2 * m, 2 * m)

    def shape(self):
        p = QPainterPath()
        r = max(self.fr, 60) / 2
        p.addEllipse(QPointF(0, 0), r, r)
        return p

    def _tooltip(self):
        n = self.no
        tipo = {"notavel": "Notável", "keystone": "Keystone", "joia": "Encaixe de joia", "classe": "Início de classe",
                "asc_inicio": "Ascensão"}.get(n.tipo, "Passiva")
        tr = self.v.traduzir or (lambda s: s)
        linhas = "".join(f"<div style='color:{tema.AZUL_MOD}'>{tr(s)}</div>".replace("\n", "<br>") for s in n.stats)
        atr = self.v.atributos.get(n.sid)
        if atr:
            linhas += f"<div style='color:{ATRIB_COR[atr][0]}'><b>Na build: escolha {ATRIB_NOME[atr]}</b></div>"
        extra = f"<div style='color:{tema.APAGADO}; font-style:italic'>{n.flavour}</div>" if n.flavour else ""
        return (f"<div style='font-family:{tema.FONTE}; font-size:12pt; color:{tema.OURO_CLARO}; font-variant:small-caps'>{n.nome}</div>"
                f"<div style='color:{tema.APAGADO}; font-size:9pt; font-variant:small-caps'>{tipo}</div>{linhas}{extra}")

    def definir(self, estado=None, busca=None, selecionado=None):
        mudou = False
        if estado is not None and estado != self.estado:
            self.estado, mudou = estado, True
        if busca is not None and busca != self.busca:
            self.busca, mudou = busca, True
        if selecionado is not None and selecionado != self.selecionado:
            self.selecionado, mudou = selecionado, True
        if mudou:
            self.update()

    def paint(self, p, opt, w=None):
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        n = self.no
        if n.tipo == "classe":
            self._pintar_classe(p)
            return
        aceso = self.estado == "pego"
        # anéis de destaque por baixo
        anel = {"proximo": QColor(120, 220, 110, 200), "plano": QColor(95, 150, 215, 170),
                "caminho": QColor(240, 230, 200, 210), "rascunho": QColor(70, 215, 195, 220),
                "tirar": QColor(220, 80, 60, 220)}.get(self.estado)
        if self.busca:
            anel = QColor(255, 214, 80, 235)
        if anel:
            g = QRadialGradient(QPointF(0, 0), self.fr / 2 + 14)
            c0 = QColor(anel)
            c0.setAlpha(0)
            g.setColorAt(0.55, anel)
            g.setColorAt(1, c0)
            p.setBrush(g)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(0, 0), self.fr / 2 + 14, self.fr / 2 + 14)
        # ícone
        if self.ic:
            ligado = aceso or self.estado in ("proximo", "caminho", "rascunho") or self.busca
            folha = self.v.spr_on if ligado else self.v.spr_off
            suf = "Active" if ligado else "Inactive"
            pref = {"keystone": "keystone", "notavel": "notable"}.get(n.tipo, "normal")
            pm = (folha.pegar(f"{pref}{suf}:{n.icone}") or folha.pegar(f"normal{suf}:{n.icone}")
                  or folha.pegar(f"notable{suf}:{n.icone}") or folha.pegar(f"keystone{suf}:{n.icone}"))
            r = QRectF(-self.ic / 2, -self.ic / 2, self.ic, self.ic)
            if pm:
                clip = QPainterPath()
                clip.addEllipse(r)
                p.save()
                p.setClipPath(clip)
                p.drawPixmap(r, pm, QRectF(pm.rect()))
                p.restore()
            else:
                p.setBrush(QColor("#3a3024" if not aceso else "#a0803c"))
                p.setPen(Qt.NoPen)
                p.drawEllipse(r)
        # moldura
        fm = self._moldura(aceso)
        if fm:
            rf = QRectF(-self.fr / 2, -self.fr / 2, self.fr, self.fr)
            p.drawPixmap(rf, fm, QRectF(fm.rect()))
        else:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(tema.OURO if aceso else "#4a3d2a"), 5))
            p.drawEllipse(QPointF(0, 0), self.ic / 2 + 3, self.ic / 2 + 3)
        atr = self.v.atributos.get(n.sid)
        if atr:
            cor, letra = ATRIB_COR[atr]
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(cor), 6))
            p.drawEllipse(QPointF(0, 0), self.ic / 2 + 1, self.ic / 2 + 1)
            rb = max(self.fr * 0.3, 15)
            c = QPointF(self.fr * 0.36, self.fr * 0.36)
            p.setBrush(QColor(cor))
            p.setPen(QPen(QColor("#120e0a"), 3))
            p.drawEllipse(c, rb, rb)
            f = tema.fonte(1, versalete=False, negrito=True)
            f.setPixelSize(int(rb * 1.3))
            p.setFont(f)
            p.setPen(QColor("#120e0a"))
            p.drawText(QRectF(c.x() - rb, c.y() - rb, 2 * rb, 2 * rb), Qt.AlignCenter, letra)
        if self.selecionado:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(tema.OURO_CLARO), 6, Qt.DashLine))
            p.drawEllipse(QPointF(0, 0), self.fr / 2 + 8, self.fr / 2 + 8)

    def _moldura(self, aceso):
        f = self.v.spr_frame
        n = self.no
        pode = self.estado in ("proximo", "caminho", "rascunho")
        suf = "Allocated" if aceso else ("CanAllocate" if pode else "Unallocated")
        if n.tipo == "keystone":
            return f.pegar(f"frame:KeystoneFrame{suf}")
        if n.tipo == "joia":
            return f.pegar("frame:JewelSocketAltActive" if aceso else "frame:JewelSocketAltNormal")
        if n.tipo == "asc_inicio":
            return f.pegar("frame:AscendancyStartNode")
        if n.asc:
            return f.pegar(f"frame:AscendancyFrame{'Notable' if n.tipo == 'notavel' else 'Normal'}{suf}")
        if n.tipo == "notavel":
            return f.pegar(f"frame:NotableFrame{suf}")
        return f.pegar("frame:PSSkillFrameActive" if aceso else ("frame:PSSkillFrameHighlighted" if pode else "frame:PSSkillFrame"))

    def _pintar_classe(self, p):
        r = self.fr / 2
        minha = self.v.inicio_atual == self.no.sid
        g = QRadialGradient(QPointF(0, 0), r)
        g.setColorAt(0, QColor("#2c2216" if minha else "#16120d"))
        g.setColorAt(1, QColor("#080605"))
        p.setBrush(g)
        p.setPen(QPen(QColor(tema.OURO if minha else "#4a3d2a"), 10))
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setPen(QColor(tema.OURO_CLARO if minha else tema.APAGADO))
        f = tema.fonte(1)
        f.setPixelSize(46)
        p.setFont(f)
        nomes = self.v.nomes_inicio.get(self.no.sid, self.no.nome.title())
        p.drawText(QRectF(-r, -r, 2 * r, 2 * r), Qt.AlignCenter | Qt.TextWordWrap, nomes)

    def hoverEnterEvent(self, e):
        self.v.passou_por(self.no.sid)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.v.clicou(self.no.sid)
        elif e.button() == Qt.RightButton:
            self.v.menu_no(self.no.sid, e.screenPos())
        e.accept()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.v.duplo.emit(self.no.sid)
        e.accept()


class VisaoArvore(QGraphicsView):
    clicado = Signal(str)
    marcar = Signal(str, bool)     # sid, pego?
    pedir_caminho = Signal(str)
    duplo = Signal(str)            # clique duplo: pegar/soltar

    def __init__(self, arvore, parent=None, traduzir=None):
        super().__init__(parent)
        self.a = arvore
        self.traduzir = traduzir
        self.spr_on = Sprites("skills")
        self.spr_off = Sprites("skills-disabled")
        self.spr_frame = Sprites("frame")
        self.cena = QGraphicsScene(self)
        self.setScene(self.cena)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setBackgroundBrush(QColor("#070605"))
        self.setStyleSheet("border: 1px solid #3a2f21;")
        self.itens = {}
        self.asc_atual = None
        self.inicio_atual = None
        self.nomes_inicio = {}
        self.pegos, self.plano, self.proximos, self.caminho_atual, self.achados = set(), set(), [], [], set()
        self.rascunho, self.tirar = set(), set()
        self.atributos = {}    # sid -> 'str'|'dex'|'int' (escolha da build nos nós "+5 a qualquer atributo")
        self.sel = None
        self.linhas = {}
        self._montar()

    # ---------- montagem ----------
    def _posicao(self, no):
        if no.asc:
            cx, cy = self.a.centros_asc[no.asc]
            return QPointF((no.x - cx) * self.escala_asc.get(no.asc, 1), (no.y - cy) * self.escala_asc.get(no.asc, 1))
        return QPointF(no.x, no.y)

    def _montar(self):
        # escala para caber a ascensão no círculo central
        self.escala_asc = {}
        for aid, (cx, cy) in self.a.centros_asc.items():
            raio = max(math.hypot(n.x - cx, n.y - cy) for n in self.a.nos.values() if n.asc == aid) or 1
            self.escala_asc[aid] = min(1.0, 900 / raio)
        for cls in self.a.classes:
            sid = self.a.inicio_classe.get(cls["name"])
            if sid:
                self.nomes_inicio.setdefault(sid, [])
                if cls.get("ascendancies"):
                    self.nomes_inicio[sid].append(cls["name"])
        self.nomes_inicio = {k: "\n".join(v) for k, v in self.nomes_inicio.items()}
        # anel decorativo do centro
        anel = self.cena.addEllipse(QRectF(-1180, -1180, 2360, 2360), QPen(QColor("#2a2116"), 14), QBrush(QColor(10, 8, 6)))
        anel.setZValue(-2)
        for cat, cor, larg, z in (("nada", "#3b3124", 12, 0), ("plano", "#4f7fb5", 16, 0.5),
                                  ("pego", "#d4a94e", 18, 1), ("rascunho", "#46d7c3", 17, 1.2),
                                  ("caminho", "#efe6c8", 16, 1.5)):
            it = QGraphicsPathItem()
            pen = QPen(QColor(cor), larg, Qt.SolidLine, Qt.RoundCap)
            it.setPen(pen)
            it.setZValue(z)
            self.cena.addItem(it)
            self.linhas[cat] = it
        for sid, no in self.a.nos.items():
            if no.tipo == "maestria":
                continue
            it = ItemNo(self, no, self._posicao(no))
            self.itens[sid] = it
            self.cena.addItem(it)
        self.definir_asc(None)
        self.redesenhar_linhas()

    def definir_asc(self, asc_id, classe=None):
        self.asc_atual = asc_id
        self.inicio_atual = self.a.inicio_classe.get(classe) if classe else None
        for sid, it in self.itens.items():
            if it.no.asc:
                it.setVisible(it.no.asc == asc_id)
            if it.no.tipo == "classe":
                it.update()
        self.redesenhar_linhas()

    def _seg(self, path, a, b):
        na, nb = self.a.nos[a], self.a.nos[b]
        pa, pb = self._posicao(na), self._posicao(nb)
        if na.grupo == nb.grupo and na.orbita == nb.orbita and na.orbita and not na.asc:
            gx, gy = self.a.grupos.get(str(na.grupo), (None, None))
            if gx is not None:
                raio = math.hypot(pa.x() - gx, pa.y() - gy)
                a1 = math.degrees(math.atan2(-(pa.y() - gy), pa.x() - gx))
                a2 = math.degrees(math.atan2(-(pb.y() - gy), pb.x() - gx))
                varre = (a2 - a1 + 540) % 360 - 180
                path.moveTo(pa)
                path.arcTo(QRectF(gx - raio, gy - raio, 2 * raio, 2 * raio), a1, varre)
                return
        path.moveTo(pa)
        path.lineTo(pb)

    def redesenhar_linhas(self):
        caminhos = {k: QPainterPath() for k in self.linhas}
        cam = set(self.caminho_atual)
        prox = {s for s, _ in self.proximos}
        for a, b in self.a.arestas:
            na, nb = self.a.nos[a], self.a.nos[b]
            if (na.asc and na.asc != self.asc_atual) or (nb.asc and nb.asc != self.asc_atual):
                continue
            todos = self.pegos | self.rascunho
            if a in self.pegos and b in self.pegos and a not in self.tirar and b not in self.tirar:
                cat = "pego"
            elif a in todos and b in todos and (a in self.rascunho or b in self.rascunho):
                cat = "rascunho"
            elif (a in cam or a in self.pegos) and (b in cam or b in self.pegos) and (a in cam or b in cam):
                cat = "caminho"
            elif (a in self.plano or a in self.pegos) and (b in self.plano or b in self.pegos):
                cat = "plano"
            else:
                cat = "nada"
            self._seg(caminhos[cat], a, b)
        for k, it in self.linhas.items():
            it.setPath(caminhos[k])

    # ---------- estado ----------
    def definir_estado(self, pegos, plano=None, proximos=None, rascunho=None, tirar=None):
        """rascunho: nós planejados que ainda não foram pegos; tirar: pegos que o rascunho não usa."""
        self.rascunho = set(rascunho or [])
        self.tirar = set(tirar or [])
        self.pegos = set(pegos)
        self.plano = set(plano or [])
        self.proximos = list(proximos or [])
        self._aplicar_estados()

    def _aplicar_estados(self):
        prox = {s for s, _ in self.proximos[:12]}
        cam = set(self.caminho_atual)
        for sid, it in self.itens.items():
            if sid in self.tirar:
                e = "tirar"
            elif sid in self.pegos:
                e = "pego"
            elif sid in self.rascunho:
                e = "rascunho"
            elif sid in cam:
                e = "caminho"
            elif sid in prox:
                e = "proximo"
            elif sid in self.plano:
                e = "plano"
            else:
                e = "nada"
            it.definir(estado=e, busca=sid in self.achados, selecionado=sid == self.sel)
        self.redesenhar_linhas()

    def definir_atributos(self, mapa):
        mapa = dict(mapa or {})
        if mapa == self.atributos:
            return
        mudados = set(mapa) ^ set(self.atributos) | {s for s in mapa if self.atributos.get(s) != mapa[s]}
        self.atributos = mapa
        for s in mudados:
            if s in self.itens:
                self.itens[s].update()

    def destacar_busca(self, sids):
        self.achados = set(sids)
        for sid, it in self.itens.items():
            it.definir(busca=sid in self.achados)

    def mostrar_caminho(self, lista):
        self.caminho_atual = list(lista or [])
        self._aplicar_estados()

    def selecionar(self, sid):
        self.sel = sid
        for s, it in self.itens.items():
            it.definir(selecionado=s == sid)

    def centralizar(self, sid, zoom=None):
        it = self.itens.get(sid)
        if not it:
            return
        if zoom:
            self.resetTransform()
            self.scale(zoom, zoom)
        self.centerOn(it)

    def ajustar(self):
        r = QRectF(-9000, -9000, 18000, 18000)
        self.fitInView(r, Qt.KeepAspectRatio)

    def focar_personagem(self):
        if self.pegos:
            xs = [self.itens[s].pos() for s in self.pegos if s in self.itens and not self.a.nos[s].asc]
            if xs:
                r = QRectF(min(p.x() for p in xs), min(p.y() for p in xs), 1, 1)
                r = r.united(QRectF(max(p.x() for p in xs), max(p.y() for p in xs), 1, 1)).adjusted(-700, -700, 700, 700)
                self.fitInView(r, Qt.KeepAspectRatio)
                return
        if self.inicio_atual:
            self.resetTransform()
            self.scale(0.12, 0.12)
            self.centerOn(self.itens[self.inicio_atual])
        else:
            self.ajustar()

    # ---------- interação ----------
    def passou_por(self, sid):
        pass

    def clicou(self, sid):
        self.selecionar(sid)
        self.clicado.emit(sid)

    def menu_no(self, sid, pos):
        m = QMenu(self)
        pego = sid in self.pegos
        a1 = m.addAction("Desmarcar (não peguei)" if pego else "Marcar como pego")
        a2 = m.addAction("Mostrar caminho até aqui")
        esc = m.exec(pos)
        if esc == a1:
            self.marcar.emit(sid, not pego)
        elif esc == a2:
            self.pedir_caminho.emit(sid)

    def wheelEvent(self, e):
        f = 1.18 if e.angleDelta().y() > 0 else 1 / 1.18
        atual = self.transform().m11()
        if 0.015 < atual * f < 1.6:
            self.scale(f, f)

    def drawBackground(self, p, r):
        super().drawBackground(p, r)
