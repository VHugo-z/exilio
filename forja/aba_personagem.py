"""Aba Personagem: lista de personagens no estilo da tela de seleção do jogo, situação atual e equipamento."""
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import builds as B
from . import imagens as IMG
from . import tema
from .catalogo import nos_da_build
from .itemparser import ler
from .overlay import SLOTS, Tarefa

COR_CLASSE = {"Sorceress": "#3d6fb8", "Witch": "#8a3fb0", "Warrior": "#b0452f", "Monk": "#3aa59a", "Mercenary": "#b08a2f",
              "Huntress": "#5aa83a", "Ranger": "#6aa83a", "Druid": "#8a6a3a", "Duelist": "#b06a2f", "Shadow": "#4a6a8a",
              "Templar": "#c0a050", "Marauder": "#a03a2a"}


class CartaoPersonagem(QWidget):
    clicado = Signal(str)

    def __init__(self, info, classe_base="", parent=None):
        super().__init__(parent)
        self.info = info
        self.classe_base = classe_base or ""
        self.sel = False
        self.setFixedHeight(112)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        dica = "Personagem em jogo agora" if info.get("em_jogo") else ""
        if info.get("origem") == "pob":
            dica = "Árvore importada do Path of Building"
        self.setToolTip(dica)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicado.emit(self.info["nome"])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        quente = self.underMouse()
        # fundo do cartão
        p.fillRect(QRectF(0, 0, w, h), QColor(10, 8, 6, 170))
        # faixa do nome
        g = QLinearGradient(0, 0, w, 0)
        if self.sel:
            g.setColorAt(0, QColor(150, 88, 30, 240))
            g.setColorAt(0.55, QColor(92, 52, 18, 200))
            g.setColorAt(1, QColor(40, 24, 10, 150))
        else:
            g.setColorAt(0, QColor(64, 46, 28, 230 if quente else 200))
            g.setColorAt(0.6, QColor(34, 25, 16, 170))
            g.setColorAt(1, QColor(18, 14, 10, 120))
        p.fillRect(QRectF(0, 0, w, 30), g)
        p.setPen(QPen(QColor(190, 150, 90, 200 if self.sel else 110), 1))
        p.drawLine(QPointF(0, 0.5), QPointF(w, 0.5))
        p.setPen(QPen(QColor(0, 0, 0, 220), 1))
        p.drawLine(QPointF(0, 30.5), QPointF(w, 30.5))
        p.setFont(tema.fonte(15))
        p.setPen(QColor(0, 0, 0, 200))
        p.drawText(QRectF(11, 1, w - 60, 30), Qt.AlignVCenter | Qt.AlignLeft, self.info["nome"])
        p.setPen(QColor("#f6e3b4" if self.sel else "#d8c49a"))
        p.drawText(QRectF(10, 0, w - 60, 30), Qt.AlignVCenter | Qt.AlignLeft, self.info["nome"])
        # selo "em jogo"
        if self.info.get("em_jogo"):
            c = QPointF(w - 22, 15)
            rg = QRadialGradient(c, 11)
            rg.setColorAt(0, QColor(110, 88, 56))
            rg.setColorAt(1, QColor(30, 24, 16))
            p.setBrush(rg)
            p.setPen(QPen(QColor(200, 166, 99), 1.2))
            p.drawEllipse(c, 10, 10)
            casa = QPainterPath(QPointF(c.x(), c.y() - 5))
            casa.lineTo(c.x() + 5, c.y())
            casa.lineTo(c.x() + 3.5, c.y())
            casa.lineTo(c.x() + 3.5, c.y() + 4.5)
            casa.lineTo(c.x() - 3.5, c.y() + 4.5)
            casa.lineTo(c.x() - 3.5, c.y())
            casa.lineTo(c.x() - 5, c.y())
            casa.closeSubpath()
            p.setBrush(QColor("#f1dfb0"))
            p.setPen(Qt.NoPen)
            p.drawPath(casa)
        # retrato: brasão com a inicial da classe
        r = QRectF(10, 38, 64, 64)
        cor = QColor(COR_CLASSE.get(self.classe_base, "#6b5536"))
        rg = QRadialGradient(r.center(), 40)
        rg.setColorAt(0, cor.darker(140))
        rg.setColorAt(1, QColor(8, 6, 5))
        p.setBrush(rg)
        p.setPen(QPen(QColor(0, 0, 0), 1.5))
        p.drawRect(r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(150, 120, 74), 2))
        p.drawRect(r.adjusted(2, 2, -2, -2))
        p.setPen(QPen(QColor(60, 46, 28), 1))
        p.drawRect(r.adjusted(4.5, 4.5, -4.5, -4.5))
        f = tema.fonte(30)
        p.setFont(f)
        p.setPen(QColor(0, 0, 0, 180))
        ini = (self.classe_base or self.info.get("classe") or "?")[:1].upper()
        p.drawText(r.translated(1.5, 1.5), Qt.AlignCenter, ini)
        p.setPen(QColor("#ecd7a2"))
        p.drawText(r, Qt.AlignCenter, ini)
        # linhas de informação
        x = 86
        nv = self.info.get("nivel")
        linhas = [
            (f"Nível {nv} {self.info.get('classe', '')}" if nv else (self.info.get("classe") or "Classe desconhecida"), "#c9a663", True),
            ((f"Ato {self.info['ato']}: " if self.info.get("ato") else "") + (self.info.get("area") or "Área desconhecida"), "#b3a17f", False),
            (f"{self.info.get('pontos', 0)} pontos na árvore" + {"pob": " · importada", "manual": " · manual"}.get(self.info.get("origem"), ""), "#8a7d66", False),
        ]
        for i, (txt, c, vers) in enumerate(linhas):
            y = 36 + i * 24
            p.setFont(tema.fonte(10.5, versalete=vers))
            p.setPen(QColor(c))
            p.drawText(QRectF(x + 6, y, w - x - 10, 22), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(txt, Qt.ElideRight, int(w - x - 16)))
            gl = QLinearGradient(x, 0, w, 0)
            gl.setColorAt(0, QColor(120, 96, 60, 140))
            gl.setColorAt(1, QColor(120, 96, 60, 0))
            p.setPen(QPen(gl, 1))
            arco = QPainterPath(QPointF(x, y + 2))
            arco.quadTo(QPointF(x + 2, y + 22), QPointF(x + 14, y + 22.5))
            arco.lineTo(w - 4, y + 22.5)
            p.drawPath(arco)
        p.setPen(QPen(QColor(70, 56, 36, 160), 1))
        p.drawLine(QPointF(0, h - 0.5), QPointF(w, h - 0.5))
        p.end()


class DialogoPersonagem(QDialog):
    """Adicionar personagem ou trocar a árvore dele por uma do Path of Building."""

    def __init__(self, ctx, nome="", parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Personagem")
        self.setMinimumWidth(520)
        self.setStyleSheet(f"QDialog {{ background: {tema.FUNDO}; background-image: url(\"{tema.TEX.get('pedra', '')}\"); }}")
        v = QVBoxLayout(self)
        v.addWidget(tema.Secao("Personagem" if nome else "Adicionar personagem"))
        f = QFormLayout()
        self.ed_nome = QLineEdit(nome)
        self.ed_nome.setPlaceholderText("Nome exatamente como no jogo, ex.: Ze_eff")
        self.ed_nome.setEnabled(not nome)
        e = ctx.estado_log()
        self.cb_classe = QComboBox()
        self.cb_classe.setEditable(True)
        nomes = []
        if ctx.arvore:
            nomes = sorted({an for _, an in ctx.arvore.ascensoes.values() if an} | {c["name"] for c in ctx.arvore.classes})
        self.cb_classe.addItems([""] + nomes)
        if nome and e:
            info = ctx.info_personagem(nome)
            self.cb_classe.setCurrentText(info.get("classe", ""))
        self.sp_nivel = QSpinBox()
        self.sp_nivel.setRange(0, 100)
        self.sp_nivel.setValue(e.niveis.get(nome, 0) if (e and nome) else 0)
        self.ed_pob = QPlainTextEdit()
        self.ed_pob.setPlaceholderText("Opcional: código ou link do Path of Building para importar a árvore.\n"
                                       "No Path of Building (PoE 2): Import/Export Build > Import from website > "
                                       "conta + personagem, depois Export > copie o código.")
        self.ed_pob.setMaximumHeight(110)
        f.addRow("Nome", self.ed_nome)
        f.addRow("Classe/ascensão", self.cb_classe)
        f.addRow("Nível", self.sp_nivel)
        f.addRow("Árvore (PoB)", self.ed_pob)
        v.addLayout(f)
        self.lb = tema.Rotulo("", tema.APAGADO, 10, versalete=False)
        self.lb.setWordWrap(True)
        v.addWidget(self.lb)
        h = QHBoxLayout()
        h.addStretch()
        self.bt_ok = QPushButton("Salvar")
        self.bt_ok.setObjectName("principal")
        self.bt_ok.clicked.connect(self._salvar)
        bc = QPushButton("Cancelar")
        bc.clicked.connect(self.reject)
        h.addWidget(bc)
        h.addWidget(self.bt_ok)
        v.addLayout(h)
        tema.aplicar_versalete(self)

    def _salvar(self):
        nome = self.ed_nome.text().strip()
        if not nome:
            self.lb.setText("Informe o nome do personagem.")
            return
        pob = self.ed_pob.toPlainText().strip()
        if not pob:
            self._gravar(nome, None)
            return
        self.bt_ok.setEnabled(False)
        self.lb.setText("Lendo a árvore do Path of Building…")
        self._t = Tarefa(lambda: B.importar(pob), self)
        self._t.ok.connect(lambda b: self._gravar(nome, b))
        self._t.falha.connect(lambda m: (self.lb.setText(f"Não consegui ler: {m}"), self.bt_ok.setEnabled(True)))
        self._t.start()

    def _gravar(self, nome, build):
        classe, nivel, ids = self.cb_classe.currentText().strip(), self.sp_nivel.value(), None
        if build:
            a = self.ctx.arvore
            sids = nos_da_build({"perfis": build["perfis"][:1]}) if build.get("perfis") else set()
            ids = {a.nos[s].id or s for s in sids if a and s in a.nos}
            classe = classe or build.get("ascensao") or build.get("classe", "")
            try:
                nivel = nivel or int(build["perfis"][0].get("nivel") or 0)
            except (TypeError, ValueError):
                pass
        if self.ctx.leitor:
            self.ctx.leitor.definir_personagem(nome, classe, nivel, ids, "pob" if build else "manual")
        self.accept()


class AbaPersonagem(QWidget):
    personagem_mudou = Signal(str)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._assinatura = None
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(10, 10, 10, 10)
        raiz.setSpacing(10)

        # ---- lista de personagens
        esq = tema.Moldura()
        tema.lateral(esq, 288, 370)   # largura acompanha a janela (encolhe em telas pequenas)
        ve = QVBoxLayout(esq)
        ve.setContentsMargins(4, 4, 4, 4)
        ve.addWidget(tema.Secao("Em jogo"))
        hj = QHBoxLayout()
        hj.addWidget(tema.Rotulo("Estou jogando com:", tema.BEGE, 10.5, versalete=False))
        self.cb_jogo = QComboBox()
        self.cb_jogo.setToolTip("O jogo não escreve no log com qual personagem você entrou. "
                                "Escolha aqui para as passivas irem para o personagem certo.")
        self.cb_jogo.activated.connect(self._jogando_com)
        hj.addWidget(self.cb_jogo, 1)
        ve.addLayout(hj)
        self.lb_incerto = tema.Rotulo("", "#e0b060", 10, versalete=False)
        self.lb_incerto.setWordWrap(True)
        self.lb_incerto.hide()
        ve.addWidget(self.lb_incerto)
        ve.addWidget(tema.Secao("Personagens"))
        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.caixa = QWidget()
        self.caixa.setStyleSheet("background: transparent;")
        self.vc = QVBoxLayout(self.caixa)
        self.vc.setContentsMargins(0, 0, 0, 0)
        self.vc.setSpacing(4)
        self.vc.addStretch()
        self.rolagem.setWidget(self.caixa)
        ve.addWidget(self.rolagem, 1)
        dica = tema.Rotulo("Os personagens aparecem sozinhos quando você joga com eles. Para os outros, adicione e "
                           "importe a árvore pelo Path of Building.", tema.APAGADO, 9.5, versalete=False)
        dica.setWordWrap(True)
        ve.addWidget(dica)
        h = QHBoxLayout()
        b1 = QPushButton("Adicionar")
        b1.clicked.connect(lambda: self._dialogo(""))
        b2 = QPushButton("Importar árvore")
        b2.setToolTip("Troca a árvore do personagem selecionado pela de um código do Path of Building")
        b2.clicked.connect(lambda: self._dialogo(self.ctx.personagem()))
        b3 = QPushButton("Remover")
        b3.clicked.connect(self._remover)
        h.addWidget(b1)
        h.addWidget(b2)
        h.addWidget(b3)
        ve.addLayout(h)
        raiz.addWidget(esq)

        # ---- direita
        dir_ = QVBoxLayout()
        self.cartao = QLabel()
        self.cartao.setObjectName("cartao")
        self.cartao.setWordWrap(True)
        self.cartao.setTextFormat(Qt.RichText)
        self.cartao.setMinimumHeight(96)
        dir_.addWidget(self.cartao)
        corpo = QHBoxLayout()
        dir_.addLayout(corpo, 1)

        m1 = tema.Moldura()
        esqb = QVBoxLayout(m1)
        esqb.setContentsMargins(4, 4, 4, 4)
        esqb.addWidget(tema.Secao("Minha build (anotações)"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.campos = {}
        exemplos = {"skill": "ex.: Storm Wave (Attack, Area, Melee, Lightning)", "arma": "ex.: Quarterstaff",
                    "dano": "ex.: ataque, raio, crítico", "defesa": "ex.: energy shield + evasão",
                    "liga": "ex.: softcore trade", "objetivo": "ex.: terminar a campanha e farmar T15"}
        rotulos = {"skill": "Skill principal", "arma": "Arma", "dano": "Tipo de dano", "defesa": "Defesa",
                   "liga": "Modo/liga", "objetivo": "Objetivo"}
        for k, r in rotulos.items():
            e = QLineEdit(self.ctx.perfil["build"].get(k, ""))
            e.setPlaceholderText(exemplos[k])
            e.editingFinished.connect(self.salvar)
            self.campos[k] = e
            form.addRow(r, e)
        self.notas = QPlainTextEdit(self.ctx.perfil["build"].get("notas", ""))
        self.notas.setPlaceholderText("Notas livres: suportes que você usa, o que está faltando…")
        self.notas.setMaximumHeight(100)
        form.addRow("Notas", self.notas)
        # em telas baixas o formulário rola dentro do próprio quadro, sem empurrar o resto
        caixa_form = QWidget()
        caixa_form.setLayout(form)
        rol = QScrollArea()
        rol.setWidgetResizable(True)
        rol.setFrameShape(QScrollArea.NoFrame)
        rol.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        rol.setWidget(caixa_form)
        rol.setMinimumHeight(110)
        esqb.addWidget(rol, 1)
        bt = QPushButton("Salvar anotações")
        bt.setObjectName("principal")
        bt.clicked.connect(self.salvar)
        esqb.addWidget(bt, 0, Qt.AlignRight)
        esqb.addStretch()
        corpo.addWidget(m1, 3)

        m2 = tema.Moldura()
        dirb = QVBoxLayout(m2)
        dirb.setContentsMargins(4, 4, 4, 4)
        self.sec_equip = tema.Secao("Equipamento salvo")
        dirb.addWidget(self.sec_equip)
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(30, 30))
        self._esperando_img = set()
        IMG.carregador().pronto.connect(self._imagem_pronta)
        IMG.carregador().aprendeu.connect(self._aprendeu_imagem)
        self.lista.itemDoubleClicked.connect(self.ver_item)
        self.lista.currentItemChanged.connect(lambda a, b: self._mostrar_foco(a))
        dirb.addWidget(self.lista, 2)
        self.foco = QTextBrowser()
        self.foco.setMaximumHeight(150)
        dirb.addWidget(self.foco, 1)
        dica2 = tema.Rotulo("Para salvar: Ctrl+D no jogo e “Salvar como equipado”.", tema.APAGADO, 9.5, versalete=False)
        dica2.setToolTip("Cada personagem tem o seu equipamento: o item vai para quem está em “Estou jogando com”.")
        dica2.setWordWrap(True)
        dirb.addWidget(dica2)
        h2 = QHBoxLayout()
        b4 = QPushButton("Ver texto")
        b4.clicked.connect(lambda: self.ver_item(self.lista.currentItem()))
        b5 = QPushButton("Remover")
        b5.clicked.connect(self.remover)
        h2.addWidget(b4)
        h2.addWidget(b5)
        dirb.addLayout(h2)
        corpo.addWidget(m2, 2)
        raiz.addLayout(dir_, 1)
        self.atualizar_equip()

    # ---------- personagens ----------
    def atualizar_lista(self, forcar=False):
        nomes = self.ctx.nomes()
        sel = self.ctx.personagem()
        infos = [i for i in (self.ctx.info_personagem(n) for n in nomes) if i.get("nome")]
        self._atualizar_jogo(nomes)
        assin = (sel, tuple(tuple(sorted(i.items())) for i in infos))
        if assin == self._assinatura and not forcar:
            return
        self._assinatura = assin
        while self.vc.count() > 1:
            it = self.vc.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        # personagem em jogo primeiro, depois por nível
        infos.sort(key=lambda i: (not i.get("em_jogo"), -(i.get("nivel") or 0), i["nome"].lower()))
        for i in infos:
            _, cls = self.ctx.asc_e_classe(i["nome"])
            c = CartaoPersonagem(i, cls or "")
            c.sel = i["nome"] == sel
            c.clicado.connect(self._escolher)
            self.vc.insertWidget(self.vc.count() - 1, c)
        if not infos:
            lb = tema.Rotulo("Nenhum personagem ainda. Entre no jogo ou adicione um.", tema.APAGADO, 10.5, versalete=False)
            lb.setWordWrap(True)
            self.vc.insertWidget(0, lb)

    NOVO = "Personagem novo (ainda sem nome)"

    def _atualizar_jogo(self, nomes):
        e = self.ctx.estado_log()
        if not e:
            return
        itens = list(nomes) + [self.NOVO]
        atual = e.personagem or self.NOVO
        self.cb_jogo.blockSignals(True)
        if [self.cb_jogo.itemText(i) for i in range(self.cb_jogo.count())] != itens:
            self.cb_jogo.clear()
            self.cb_jogo.addItems(itens)
        self.cb_jogo.setCurrentText(atual)
        self.cb_jogo.blockSignals(False)
        if e.incerto:
            self.lb_incerto.setText(f"Você entrou no jogo agora e o jogo não diz com qual personagem. "
                                    f"O app está considerando {e.personagem or 'um personagem novo'}: se não for, troque acima.")
        elif not e.personagem:
            self.lb_incerto.setText("Personagem novo: as passivas que você pegar ficam guardadas e vão para ele "
                                    "assim que o nome aparecer no log (ao subir de nível).")
        self.lb_incerto.setVisible(e.incerto or not e.personagem)

    def _jogando_com(self, i):
        l = self.ctx.leitor
        if not l:
            return
        txt = self.cb_jogo.itemText(i)
        nome = "" if txt == self.NOVO else txt
        l.escolher_em_jogo(nome)
        if nome:
            self.ctx.personagem_sel = nome
        self.atualizar_lista(True)
        self.atualizar_cartao()
        self.personagem_mudou.emit(nome)

    def _escolher(self, nome):
        self.ctx.personagem_sel = nome
        self.atualizar_lista(True)
        self.atualizar_cartao()
        self.personagem_mudou.emit(nome)

    def _dialogo(self, nome):
        if not self.ctx.leitor:
            QMessageBox.information(self, "Personagens", "Indique o Client.txt do jogo em Ajustes primeiro.")
            return
        d = DialogoPersonagem(self.ctx, nome, self)
        if d.exec():
            novo = nome or d.ed_nome.text().strip()
            self._escolher(novo)

    def _remover(self):
        nome = self.ctx.personagem()
        if not nome or not self.ctx.leitor:
            return
        if QMessageBox.question(self, "Remover", f"Tirar “{nome}” da lista? (Se você jogar com ele de novo, ele volta.)") \
                != QMessageBox.Yes:
            return
        self.ctx.leitor.remover_personagem(nome)
        self.ctx.personagem_sel = ""
        self.atualizar_lista(True)
        self.atualizar_cartao()
        self.personagem_mudou.emit(self.ctx.personagem())

    # ---------- cartão ----------
    def atualizar_cartao(self):
        if hasattr(self, "sec_equip"):
            self.atualizar_equip()     # o equipamento mostrado é o do personagem atual
        e = self.ctx.estado_log()
        if not e:
            self.cartao.setText(f"<b style='color:{tema.OURO_CLARO}'>Jogo não encontrado.</b> "
                                "Indique o Client.txt em Ajustes para acompanhar seus personagens.")
            return
        nome = self.ctx.personagem()
        if not nome:
            self.cartao.setText("Aguardando o jogo… (entre com um personagem para ele aparecer aqui)")
            return
        i = self.ctx.info_personagem(nome)
        partes = [f"<span style='font-size:17pt; font-variant:small-caps; color:{tema.OURO_CLARO}'>{nome}</span>"
                  f"&nbsp;&nbsp;<span style='color:{tema.APAGADO}; font-variant:small-caps'>{i.get('classe', '')}</span>"]
        if i.get("em_jogo"):
            aviso = e.aviso_nivel()
            cor = tema.VERMELHO if "perigoso" in aviso else (tema.VERDE if aviso.startswith("Nível bom") else tema.OURO)
            partes.append(f"<span style='font-size:12pt'>Nível <b>{e.nivel}</b></span>"
                          + (f" &nbsp;·&nbsp; {e.area}" if e.area else "")
                          + (f" <span style='color:{tema.APAGADO}'>(área nível {e.nivel_area}{f', ato {e.ato}' if e.ato else ''})</span>" if e.nivel_area else ""))
            if aviso:
                partes.append(f"<span style='color:{cor}'>{aviso}</span>")
            dur = int(time.time() - e.inicio_sessao)
            partes.append(f"<span style='color:{tema.APAGADO}'>Em jogo agora · sessão {dur // 3600}h{dur % 3600 // 60:02d} · mortes: {e.mortes_sessao}</span>")
        else:
            partes.append(f"<span style='font-size:12pt'>Nível <b>{i.get('nivel') or '?'}</b></span>"
                          + (f" &nbsp;·&nbsp; {i['area']}" if i.get("area") else ""))
            partes.append(f"<span style='color:{tema.APAGADO}'>Não está em jogo agora. Os dados são do último registro.</span>")
        ba = self.ctx.build_ativa(nome)
        ent, tipo = self.ctx.escolha_build(nome)
        if ba:
            rot = "Build favorita" if tipo == "favorita" else "Seguindo"
            partes.append(f"<span style='color:{tema.AZUL}'>{rot}:</span> {ba[0]['nome']}")
        self.cartao.setText("<br>".join(partes))

    # ---------- anotações e equipamento ----------
    def salvar(self):
        b = self.ctx.perfil["build"]
        for k, e in self.campos.items():
            b[k] = e.text().strip()
        b["notas"] = self.notas.toPlainText().strip()
        self.ctx.salvar_perfil()

    def _aprendeu_imagem(self):
        self._chave_equip = None
        self.atualizar_equip()

    def _imagem_pronta(self, url):
        if url in self._esperando_img:
            self._chave_equip = None     # redesenha a lista com a imagem nova
            self.atualizar_equip()

    def atualizar_equip(self):
        nome = self.ctx.personagem()
        eq = self.ctx.equipamento()
        foco = self.ctx.foco_equip()
        # o log do jogo chama isto a cada poucos segundos: se nada mudou, não mexe na lista nem na dica
        chave = (nome, repr(sorted(eq.items())), repr(foco))
        if chave == getattr(self, "_chave_equip", None):
            return
        self._chave_equip = chave
        self._foco = foco
        atual = getattr(self, "_slot_sel", None)   # lido antes do clear(), que desmarca a lista
        self.lista.blockSignals(True)
        self.lista.clear()
        self._esperando_img = set()
        self.sec_equip.setText(f"Equipamento de {nome}" if nome else "Equipamento salvo")
        for slot in SLOTS:
            if slot in eq:
                it = ler(eq[slot])
                li = QListWidgetItem(f"{slot}:  {it.titulo if it else '?'}")
                li.setData(Qt.UserRole, slot)
                if it:
                    li.setForeground(QColor(tema.COR_RARIDADE.get(it.raridade, tema.TEXTO)))
                    base = it.base
                    if it.raridade == "magico" and hasattr(self.ctx, "avaliador"):
                        try:
                            base = self.ctx.avaliador._base_real(it)    # mágico traz prefixo/sufixo no nome
                        except Exception:
                            pass
                    url = IMG.url_item(base=base, unico=it.nome if it.raridade == "unico" else None)
                    pm = IMG.carregador().pixmap(url, 30) if url else None
                    if pm:
                        li.setIcon(QIcon(pm))
                    elif url:
                        self._esperando_img.add(url)
                    elif it.raridade in ("normal", "magico", "raro", "unico") and hasattr(self.ctx, "trade"):
                        IMG.carregador().procurar_no_trade(
                            self.ctx.trade, self.ctx.avaliador.liga, it.idioma,
                            base=None if base == it.base and it.raridade == "magico" else base,
                            unico=it.nome if it.raridade == "unico" else None)
                self.lista.addItem(li)
            elif slot in self._foco:
                li = QListWidgetItem(f"{slot}:  (nada salvo)")
                li.setData(Qt.UserRole, slot)
                li.setForeground(QColor(tema.APAGADO))
                self.lista.addItem(li)
        if not eq and not self._foco:
            self.lista.addItem("Nada salvo para este personagem ainda.")
        sel = None
        for i in range(self.lista.count()):
            if self.lista.item(i).data(Qt.UserRole) == atual:
                self.lista.setCurrentRow(i)
                sel = self.lista.item(i)
                break
        self.lista.blockSignals(False)
        self._mostrar_foco(sel)

    def _mostrar_foco(self, li):
        slot = li.data(Qt.UserRole) if li else None
        self._slot_sel = slot
        if not self._foco:
            self.foco.setHtml(f"<span style='color:{tema.APAGADO}'>Siga uma build na aba Builds para ver aqui "
                              "quais modificadores procurar em cada espaço.</span>")
            return
        if not slot:
            self.foco.setHtml(f"<span style='color:{tema.APAGADO}'>Clique num espaço para ver o que a build "
                              "pede nele e o que falta no seu item.</span>")
            return
        f = self._foco.get(slot)
        if not f:
            self.foco.setHtml(f"<b style='color:{tema.OURO_CLARO}'>{slot}</b><br>"
                              f"<span style='color:{tema.APAGADO}'>O guia não tem item para este espaço.</span>")
            return
        from .foco import html_comparacao
        t = f"<b style='color:{tema.OURO_CLARO}'>{slot}</b><br><span style='color:{tema.TEXTO}'>{f['frase']}</span>"
        texto = self.ctx.equipamento().get(slot)
        if texto and f["grupos"]:
            t += "<br>" + html_comparacao(texto, f["grupos"], tema.VERDE)
        self.foco.setHtml(t)

    def ver_item(self, li):
        if not li or not li.data(Qt.UserRole):
            return
        QMessageBox.information(self, li.data(Qt.UserRole), self.ctx.equipamento().get(li.data(Qt.UserRole), ""))

    def remover(self):
        li = self.lista.currentItem()
        if li and li.data(Qt.UserRole):
            self.ctx.remover_equip(li.data(Qt.UserRole))
            self.atualizar_equip()
