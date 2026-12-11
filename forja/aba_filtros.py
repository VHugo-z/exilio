"""Aba Filtros: escolher um filtro de item, ver como os itens aparecem no chão e aplicar no jogo."""
import os
import random

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QToolTip, QVBoxLayout, QWidget)

from . import filtros as F
from . import tema
from .overlay import Tarefa

CORES = {"red": (255, 64, 64), "green": (90, 220, 90), "blue": (80, 130, 255), "brown": (170, 110, 50),
         "white": (245, 245, 245), "yellow": (255, 225, 60), "cyan": (60, 230, 230), "grey": (150, 150, 150),
         "orange": (255, 150, 40), "pink": (255, 110, 200), "purple": (170, 90, 255)}
CENARIOS = [("Campanha (área nível 40)", 40), ("Mapas (área nível 80)", 80)]


CORES_PT = {"red": "vermelho", "green": "verde", "blue": "azul", "brown": "marrom", "white": "branco",
            "yellow": "amarelo", "cyan": "ciano", "grey": "cinza", "gray": "cinza", "orange": "laranja",
            "pink": "rosa", "purple": "roxo"}


class Chao(QWidget):
    """Desenha os itens no chão como o jogo mostra: nome com as cores do filtro, feixe de luz e ícone do minimapa."""
    passou = Signal(str)

    def __init__(self):
        super().__init__()
        self.itens = []          # (item, visual)
        self.ver_escondidos = True
        self._caixas = []
        self._fundo = None
        self.setMouseTracking(True)
        self.setMinimumHeight(200)

    def definir(self, itens):
        self.itens = itens
        self.update()

    def _gerar_fundo(self):
        w, h = max(1, self.width()), max(1, self.height())
        from PySide6.QtGui import QImage
        im = QImage(w, h, QImage.Format_RGB32)
        p = QPainter(im)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor(34, 30, 24))
        g.setColorAt(1, QColor(18, 16, 13))
        p.fillRect(0, 0, w, h, g)
        rnd = random.Random(7)
        for _ in range(w * h // 260):          # pedras e sujeira
            x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(2, 14)
            c = rnd.randint(14, 48)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c + 6, c + 3, c, rnd.randint(40, 120)))
            p.drawEllipse(QPointF(x, y), r, r * rnd.uniform(0.5, 1))
        p.end()
        self._fundo = im

    def resizeEvent(self, e):
        self._fundo = None
        super().resizeEvent(e)

    def paintEvent(self, e):
        if self._fundo is None or self._fundo.size() != self.size():
            self._gerar_fundo()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawImage(0, 0, self._fundo)
        self._caixas = []
        mostrar = [(i, v) for i, v in self.itens if v["mostrar"] or self.ver_escondidos]
        if not mostrar:
            p.setPen(QColor(tema.APAGADO))
            p.setFont(tema.fonte(12, versalete=False))
            p.drawText(self.rect(), Qt.AlignCenter, "Escolha um filtro na lista")
            return
        # escolhe colunas e tamanho de letra medindo os nomes, para nada encostar em telas pequenas
        maior = 0
        for it, v in mostrar:
            f = QFont(tema.FONTE)
            f.setPixelSize(int(7 + v["fonte"] * 0.3))
            f.setCapitalization(QFont.SmallCaps)
            maior = max(maior, QFontMetrics(f).horizontalAdvance(it["rotulo"]) + 14)
        melhor = None
        for c in range(2, 6):
            lin = -(-len(mostrar) // c)
            alt = (self.height() - 30) / lin
            esc = min(1.0, alt / 34, (self.width() / c - 34) / max(1, maior))
            nota = esc + (0.06 if c == 3 else 0)    # 3 colunas parece mais com o chão do jogo
            if melhor is None or nota > melhor[0] + 0.02:
                melhor = (nota, c, esc)
        self._escala = max(0.6, melhor[2])
        cols = melhor[1]
        larg_col = self.width() / cols
        linhas = (len(mostrar) + cols - 1) // cols
        alt_lin = (self.height() - 30) / max(1, linhas)
        rnd = random.Random(3)
        pos = []
        for n, (it, v) in enumerate(mostrar):
            c, l = n % cols, n // cols
            folga = max(0.0, (larg_col - 34 - maior * self._escala) / 2)   # espalha só o que sobra na coluna
            cx = larg_col * c + larg_col / 2 + 8 + rnd.uniform(-folga, folga)
            cy = 22 + alt_lin * l + alt_lin / 2
            pos.append((it, v, cx, cy))
        for it, v, cx, cy in pos:          # feixes primeiro, para ficarem atrás de todos os nomes
            if v["feixe"] and v["mostrar"]:
                self._feixe(p, v, cx, cy - 10)
        for it, v, cx, cy in pos:
            self._rotulo(p, it, v, cx, cy)
        p.setFont(tema.fonte(9, versalete=False))
        p.setPen(QColor(tema.APAGADO))
        p.drawText(self.rect().adjusted(6, 4, -8, -3), Qt.AlignRight | Qt.AlignTop,
                   "Passe o mouse num item para ver os detalhes")
        p.end()

    def _feixe(self, p, v, cx, topo):
        cor = QColor(*CORES.get(v["feixe"][0].lower(), (255, 255, 255)))
        alto = 70 if v["feixe"][1] else 140
        g = QLinearGradient(cx, topo - alto, cx, topo)
        c0 = QColor(cor)
        c0.setAlpha(0)
        c1 = QColor(cor)
        c1.setAlpha(170)
        g.setColorAt(0, c0)
        g.setColorAt(1, c1)
        p.fillRect(QRectF(cx - 3, topo - alto, 6, alto), g)
        g.setColorAt(1, QColor(cor.red(), cor.green(), cor.blue(), 55))
        p.fillRect(QRectF(cx - 9, topo - alto * 0.6, 18, alto * 0.6), g)

    def _rotulo(self, p, it, v, cx, cy):
        tam = (7 + v["fonte"] * 0.3) * getattr(self, "_escala", 1.0)
        f = QFont(tema.FONTE)
        f.setPixelSize(int(tam))
        f.setCapitalization(QFont.SmallCaps)
        fm = QFontMetrics(f)
        txt = it["rotulo"]
        w, h = fm.horizontalAdvance(txt) + 14, fm.height() + 6
        r = QRectF(cx - w / 2, cy - h / 2, w, h)
        p.save()
        if not v["mostrar"]:
            p.setOpacity(0.28)
        p.fillRect(r, QColor(*v["fundo"]))
        if v["borda"] and v["borda"][3] > 0:
            p.setPen(QPen(QColor(*v["borda"]), 1.6))
            p.drawRect(r.adjusted(0.8, 0.8, -0.8, -0.8))
        p.setFont(f)
        p.setPen(QColor(*v["texto"]))
        p.drawText(r, Qt.AlignCenter, txt)
        if v["icone"] and v["mostrar"]:
            self._icone(p, v["icone"], QPointF(r.left() - 12, cy))
        if not v["mostrar"]:
            p.setOpacity(0.8)
            p.setPen(QPen(QColor(220, 80, 60), 1.4))
            p.drawLine(QPointF(r.left() + 3, cy), QPointF(r.right() - 3, cy))
        p.restore()
        self._caixas.append((r.adjusted(-16, -4, 4, 4), it, v))

    def _icone(self, p, icone, c):
        tam, cor, forma = icone
        try:
            raio = {"0": 8, "1": 6.5, "2": 5}.get(tam, 6)
        except Exception:
            raio = 6
        p.setPen(QPen(QColor(0, 0, 0), 1))
        p.setBrush(QColor(*CORES.get(cor.lower(), (255, 255, 255))))
        forma = forma.lower()
        x, y, r = c.x(), c.y(), raio
        if forma == "circle":
            p.drawEllipse(c, r, r)
        elif forma == "square":
            p.drawRect(QRectF(x - r * 0.85, y - r * 0.85, r * 1.7, r * 1.7))
        elif forma in ("diamond", "kite"):
            p.drawPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r, y), QPointF(x, y + r), QPointF(x - r, y)]))
        elif forma in ("triangle", "upsidedownhouse"):
            p.drawPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r, y + r * 0.8), QPointF(x - r, y + r * 0.8)]))
        elif forma == "cross":
            q = r * 0.35
            p.drawPolygon(QPolygonF([QPointF(x - q, y - r), QPointF(x + q, y - r), QPointF(x + q, y - q),
                                     QPointF(x + r, y - q), QPointF(x + r, y + q), QPointF(x + q, y + q),
                                     QPointF(x + q, y + r), QPointF(x - q, y + r), QPointF(x - q, y + q),
                                     QPointF(x - r, y + q), QPointF(x - r, y - q), QPointF(x - q, y - q)]))
        else:   # star, hexagon, pentagon, moon, raindrop
            import math
            pts = []
            for i in range(10 if forma == "star" else 6):
                a = -math.pi / 2 + i * (math.pi / 5 if forma == "star" else math.pi / 3)
                rr = r if (forma != "star" or i % 2 == 0) else r * 0.45
                pts.append(QPointF(x + rr * math.cos(a), y + rr * math.sin(a)))
            p.drawPolygon(QPolygonF(pts))

    def mouseMoveEvent(self, e):
        for r, it, v in self._caixas:
            if r.contains(e.position()):
                partes = [it["rotulo"]]
                partes.append("Aparece no chão" if v["mostrar"] else "Escondido por este filtro")
                if v["feixe"]:
                    cor = CORES_PT.get(v["feixe"][0].lower(), v["feixe"][0].lower())
                    partes.append(f"Feixe de luz {cor}" + (" (só quando cai)" if v["feixe"][1] else ""))
                if v["icone"]:
                    partes.append("Marca no minimapa")
                if v["som"]:
                    partes.append("Toca som ao cair")
                if F.desconhecido(v):
                    partes.append("O filtro não reconhece este item (desatualizado?)")
                texto = "\n".join(partes)
                if texto != getattr(self, "_dica", None):   # mostra na hora, sem esperar o mouse parar
                    self._dica = texto
                    QToolTip.showText(e.globalPosition().toPoint(), texto, self)
                return
        if getattr(self, "_dica", None):
            self._dica = None
            QToolTip.hideText()

    def leaveEvent(self, e):
        self._dica = None
        QToolTip.hideText()


class AbaFiltros(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.atual = None          # caminho local do filtro mostrado
        self.atual_nome = ""
        self._blocos = []
        self._t = None
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        raiz.setSpacing(10)

        esq = tema.Moldura()
        tema.lateral(esq, 270, 360)   # largura acompanha a janela (encolhe em telas pequenas)
        v = QVBoxLayout(esq)
        v.setContentsMargins(6, 6, 6, 6)
        v.addWidget(tema.Secao("Filtros"))
        self.cb_estilo = QComboBox()
        for e, n in F.ESTILOS:
            self.cb_estilo.addItem(f"Estilo do NeverSink: {n}", e)
        self.cb_estilo.currentIndexChanged.connect(lambda: self._clicou(self.lista.currentItem()))
        v.addWidget(self.cb_estilo)
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(lambda a, b: self._clicou(a))
        v.addWidget(self.lista, 1)
        self.lb_desc = tema.Rotulo("", tema.BEGE, 10.5, versalete=False)
        self.lb_desc.setWordWrap(True)
        v.addWidget(self.lb_desc)
        h = QHBoxLayout()
        b1 = QPushButton("Adicionar arquivo")
        b1.clicked.connect(self._add_arquivo)
        b2 = QPushButton("Adicionar link")
        b2.clicked.connect(self._add_link)
        h.addWidget(b1)
        h.addWidget(b2)
        v.addLayout(h)
        b3 = QPushButton("Abrir pasta de filtros do jogo")
        b3.clicked.connect(lambda: os.startfile(F.pasta_jogo()) if os.path.isdir(F.pasta_jogo()) else None)
        v.addWidget(b3)
        raiz.addWidget(esq)

        dir_ = tema.Moldura()
        v2 = QVBoxLayout(dir_)
        v2.setContentsMargins(6, 6, 6, 6)
        self.lb_titulo = tema.Rotulo("", tema.OURO_CLARO, 15, versalete=True)
        v2.addWidget(self.lb_titulo)
        hc = QHBoxLayout()
        self.cb_cen = QComboBox()
        for n, a in CENARIOS:
            self.cb_cen.addItem(n, a)
        self.cb_cen.setCurrentIndex(1)
        self.cb_cen.currentIndexChanged.connect(self._prever)
        hc.addWidget(self.cb_cen)
        self.ck_esc = QCheckBox("Mostrar os escondidos (riscados)")
        self.ck_esc.setChecked(True)
        self.ck_esc.toggled.connect(self._ver_esc)
        hc.addWidget(self.ck_esc)
        hc.addStretch(1)
        v2.addLayout(hc)
        self.chao = Chao()
        v2.addWidget(self.chao, 1)
        self.lb_resumo = tema.Rotulo("", tema.BEGE, 10.5, versalete=False)
        self.lb_resumo.setWordWrap(True)
        self.lb_resumo.setTextFormat(Qt.RichText)
        v2.addWidget(self.lb_resumo)
        hb = QHBoxLayout()
        self.lb_estado = tema.Rotulo("", tema.APAGADO, 10, versalete=False)
        self.lb_estado.setWordWrap(True)
        self.lb_estado.setTextFormat(Qt.RichText)
        hb.addWidget(self.lb_estado, 1)
        self.b_voltar = QPushButton("Voltar ao filtro anterior")
        self.b_voltar.clicked.connect(self._voltar)
        hb.addWidget(self.b_voltar)
        self.b_aplicar = QPushButton("Aplicar no jogo")
        self.b_aplicar.setObjectName("principal")
        self.b_aplicar.clicked.connect(self._aplicar)
        hb.addWidget(self.b_aplicar)
        v2.addLayout(hb)
        raiz.addWidget(dir_, 1)
        self._montar_lista()
        self._estado_jogo()
        self._t_conf = Tarefa(F.conferir_neversink)
        self._t_conf.ok.connect(lambda e: self._montar_lista())
        self._t_conf.start()

    # ---------- lista
    def _montar_lista(self):
        atual = self.lista.currentItem().data(Qt.UserRole) if self.lista.currentItem() else None
        self.lista.blockSignals(True)
        self.lista.clear()
        ver = F._estado().get("versao", "")

        def titulo(t):
            it = QListWidgetItem(t)
            it.setFlags(Qt.NoItemFlags)
            it.setForeground(QColor(tema.OURO))
            f = tema.fonte(11)
            it.setFont(f)
            self.lista.addItem(it)

        titulo("NeverSink" + (f"  ·  versão {ver}" if ver else ""))
        for nivel, nome, desc in F.NIVEIS:
            it = QListWidgetItem("   " + nome)
            it.setData(Qt.UserRole, ("ns", nivel, nome, desc))
            self.lista.addItem(it)
        locais = F.filtros_locais()
        if locais:
            titulo("Na pasta do jogo")
            for c in locais:
                n = os.path.splitext(os.path.basename(c))[0]
                it = QListWidgetItem("   " + n)
                it.setData(Qt.UserRole, ("local", c, n, "Filtro que já está na pasta do jogo."))
                self.lista.addItem(it)
        ex = F.extras()
        if ex:
            titulo("Adicionados por você")
            for x in ex:
                n = os.path.splitext(os.path.basename(x["arquivo"]))[0]
                it = QListWidgetItem("   " + n)
                it.setData(Qt.UserRole, ("extra", x["arquivo"], n, f"Adicionado em {x['quando']}"
                                         + (f" de {x['origem']}" if x.get("origem") else "") + "."))
                self.lista.addItem(it)
        self.lista.blockSignals(False)
        for i in range(self.lista.count()):
            if atual and self.lista.item(i).data(Qt.UserRole) == atual:
                self.lista.setCurrentRow(i)
                return

    def _clicou(self, it):
        if not it or not it.data(Qt.UserRole):
            return
        tipo, ref, nome, desc = it.data(Qt.UserRole)
        self.cb_estilo.setEnabled(tipo == "ns")
        self.lb_desc.setText(desc)
        if tipo == "ns":
            estilo = self.cb_estilo.currentData() or ""
            nome_est = dict(F.ESTILOS).get(estilo, "")
            self.lb_titulo.setText(f"NeverSink · {nome}" + (f" · {nome_est}" if estilo else ""))
            self.lb_resumo.setText("Baixando o filtro...")
            pedido = self._novo_pedido()
            # se outro filtro foi clicado enquanto este esperava na fila, desiste sem baixar
            t = self._rodar(lambda: F.baixar_neversink(ref, estilo) if pedido == self._pedido else None)
            t.ok.connect(lambda c: c and pedido == self._pedido and self._carregar(c, f"{nome}"))
            t.falha.connect(lambda m: pedido == self._pedido and self.lb_resumo.setText(f"Não consegui baixar: {m}"))
            t.start()
        else:
            self._novo_pedido()
            self.lb_titulo.setText(nome)
            self._carregar(ref, nome)

    def _novo_pedido(self):
        """Cada clique invalida o anterior: a resposta de um filtro antigo não sobrescreve o atual."""
        self._pedido = getattr(self, "_pedido", 0) + 1
        return self._pedido

    def _rodar(self, fn):
        """Cria a tarefa e a guarda até ela terminar (descartar uma tarefa ainda rodando derruba o app)."""
        if not hasattr(self, "_tarefas"):
            self._tarefas = set()
        t = Tarefa(fn)
        self._tarefas.add(t)
        t.finished.connect(lambda: self._tarefas.discard(t))
        return t   # quem chama liga os sinais e depois dá start()

    def _carregar(self, caminho, nome):
        try:
            self._blocos = F.ler(caminho)
        except OSError as e:
            self.lb_resumo.setText(f"Não consegui ler o arquivo: {e}")
            return
        self.atual, self.atual_nome = caminho, nome
        self._prever()
        self._estado_jogo()

    # ---------- prévia
    def _prever(self):
        if not self.atual:
            return
        area = self.cb_cen.currentData()
        res = [(it, F.avaliar(self._blocos, it)) for it in F.itens_teste(area)]
        self.chao.definir(res)
        vis = sum(1 for _, v in res if v["mostrar"])
        esc = [it["rotulo"] for it, v in res if not v["mostrar"]]
        desc = [it["rotulo"] for it, v in res if F.desconhecido(v)]
        ver = F.versao_do_arquivo(self.atual)
        t = f"<b>{vis} de {len(res)}</b> itens de teste aparecem no chão"
        if esc:
            mais = f" e mais {len(esc) - 4}" if len(esc) > 4 else ""
            t += f"; escondidos: <span style='color:{tema.APAGADO}'>{', '.join(esc[:4])}{mais}</span>"
        self.lb_resumo.setToolTip("Escondidos por este filtro:\n" + "\n".join(esc) if esc else "")
        t += "."
        if desc:
            t += (f"<br><span style='color:{tema.VERMELHO}'>Este filtro não reconhece {len(desc)} item(ns) "
                  f"({', '.join(desc[:4])}): provavelmente está desatualizado para a versão atual do jogo.</span>")
        if ver:
            t += f" <span style='color:{tema.APAGADO}'>Versão do filtro: {ver}.</span>"
        self.lb_resumo.setText(t)

    def _ver_esc(self, v):
        self.chao.ver_escondidos = v
        self.chao.update()

    # ---------- jogo
    def _estado_jogo(self):
        atual = F.filtro_no_jogo()
        if not atual:
            t = "No jogo: nenhum filtro escolhido."
        elif not any(os.path.splitext(os.path.basename(c))[0] == atual for c in F.filtros_locais()):
            t = f"No jogo agora: um filtro online do site ({atual})."
        else:
            t = f"No jogo agora: <b style='color:{tema.OURO_CLARO}'>{atual}</b>"
        self.lb_estado.setText(t)
        self.b_voltar.setVisible(os.path.exists(F.ARQ_BACKUP_INI))
        self.b_aplicar.setEnabled(bool(self.atual))

    def _aplicar(self):
        if not self.atual:
            return
        try:
            destino, escolhido = F.instalar(self.atual)
        except OSError as e:
            QMessageBox.warning(self, "Filtros", f"Não consegui copiar para a pasta do jogo:\n{e}")
            return
        nome = os.path.splitext(os.path.basename(destino))[0]
        if escolhido:
            msg = (f"Pronto. O filtro \"{nome}\" está na pasta do jogo e já fica escolhido quando você abrir o Path of Exile 2.")
        else:
            msg = (f"O filtro \"{nome}\" foi copiado para a pasta do jogo.\n\nComo o jogo está aberto, escolha ele lá: "
                   "Esc > Opções > Jogo > Filtro de itens. Se ele já estava escolhido, clique no botão de recarregar ao lado.")
        QMessageBox.information(self, "Filtros", msg)
        self._montar_lista()
        self._estado_jogo()

    def _voltar(self):
        if F.jogo_aberto():
            QMessageBox.information(self, "Filtros", "Feche o jogo primeiro; ele regrava as opções ao fechar.")
            return
        nome = F.voltar_filtro_anterior()
        QMessageBox.information(self, "Filtros", f"Voltei para o filtro que você usava antes ({nome})." if nome
                                else "Não encontrei o filtro anterior.")
        self._estado_jogo()

    # ---------- adicionar
    def _add_arquivo(self):
        c, _ = QFileDialog.getOpenFileName(self, "Escolha um filtro", os.path.expanduser("~"), "Filtros (*.filter)")
        if not c:
            return
        F.adicionar_extra(c)
        self._montar_lista()
        self._selecionar(c)

    def _add_link(self):
        url, ok = QInputDialog.getText(self, "Adicionar filtro por link",
                                       "Cole o link do arquivo .filter (GitHub ou link direto):")
        if not ok or not url.strip():
            return
        self.lb_resumo.setText("Baixando...")
        t = self._rodar(lambda: F.baixar_link(url))
        t.ok.connect(lambda c: (self._montar_lista(), self._selecionar(c)))
        t.falha.connect(lambda m: QMessageBox.warning(self, "Filtros", f"Não consegui adicionar:\n{m}"))
        t.start()

    def _selecionar(self, caminho):
        for i in range(self.lista.count()):
            d = self.lista.item(i).data(Qt.UserRole)
            if d and d[1] == caminho:
                self.lista.setCurrentRow(i)
                return
