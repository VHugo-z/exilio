"""Aba da árvore de passivas: acompanha o personagem, a build seguida e mostra ganhos e builds parecidas."""
import html
import webbrowser

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar,
                               QPushButton, QStackedLayout, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import builds as B
from . import catalogo as CAT
from . import explica as EXP
from . import tema
from .arvore_view import ATRIB_COR, ATRIB_NOME
from .ganhos import comparar, linha, somar
from .overlay import Tarefa

TIPOS = {"notavel": "Notável", "keystone": "Keystone", "joia": "Encaixe de joia", "classe": "Início de classe",
         "asc_inicio": "Ascensão"}


class AbaArvore(QWidget):
    perguntar = Signal(str)
    personagem_mudou = Signal(str)
    build_importada = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.planejar = False
        self._rt = (None, None)
        self.ctx = ctx
        self.visao = None
        self.prog = None
        self.sel = None
        self._focou = True
        self._parecidas = []

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(10, 10, 10, 10)
        raiz.setSpacing(10)

        # ---- centro: busca + árvore
        centro = QVBoxLayout()
        barra = QHBoxLayout()
        barra.addWidget(tema.Rotulo("Destacar", tema.OURO, 11))
        self.ed_busca = QLineEdit()
        self.ed_busca.setPlaceholderText("Palavras-chave em inglês ou português (minion, fire, crítico, energy shield)…")
        self.ed_busca.textChanged.connect(self._buscar)
        self.lb_busca = tema.Rotulo("", tema.APAGADO, 10)
        b1 = QPushButton("Meu personagem")
        b1.clicked.connect(lambda: self.visao and self.visao.focar_personagem())
        b2 = QPushButton("Árvore inteira")
        b2.clicked.connect(lambda: self.visao and self.visao.ajustar())
        barra.addWidget(self.ed_busca, 1)
        barra.addWidget(self.lb_busca)
        barra.addWidget(b1)
        barra.addWidget(b2)
        centro.addLayout(barra)
        self.pilha = QStackedLayout()
        self.lb_carregando = tema.Rotulo("Carregando a árvore oficial…", tema.APAGADO, 13)
        self.lb_carregando.setAlignment(Qt.AlignCenter)
        self.pilha.addWidget(self.lb_carregando)
        centro.addLayout(self.pilha, 1)
        legenda = tema.Rotulo("", tema.APAGADO, 9.5, versalete=False)
        legenda.setTextFormat(Qt.RichText)
        legenda.setWordWrap(True)   # quebra a linha em telas estreitas em vez de alargar a janela
        legenda.setText("<span style='color:#d4a94e'>■</span> pego &nbsp; <span style='color:#4f7fb5'>■</span> plano da build &nbsp; "
                        "<span style='color:#78dc6e'>■</span> próximos &nbsp; <span style='color:#efe6c8'>■</span> caminho &nbsp; "
                        "<span style='color:#ffd650'>■</span> busca &nbsp; <span style='color:#46d7c3'>■</span> rascunho &nbsp; <span style='color:#dc503c'>■</span> tirar &nbsp; <span style='color:#d0614f'>F</span>/<span style='color:#79c26a'>D</span>/<span style='color:#6f9ee0'>I</span> atributo da build &nbsp;&nbsp; Clique: detalhes · clique duplo: pegar/soltar · botão direito: menu · roda: zoom")
        centro.addWidget(legenda)
        raiz.addLayout(centro, 1)

        # ---- painel lateral
        lado = tema.Moldura()
        tema.lateral(lado, 288, 370)   # largura acompanha a janela (encolhe em telas pequenas)
        v = QVBoxLayout(lado)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(5)
        v.addWidget(tema.Secao("Personagem"))
        self.cb_pers = QComboBox()
        self.cb_pers.currentTextChanged.connect(self._trocar_personagem)
        hp = QHBoxLayout()
        hp.addWidget(self.cb_pers, 1)
        self.bt_reset = QPushButton("Resetar árvore")
        self.bt_reset.setToolTip("Tira todos os pontos deste personagem no app (não mexe no jogo)")
        self.bt_reset.clicked.connect(self._resetar)
        hp.addWidget(self.bt_reset)
        v.addLayout(hp)
        hm = QHBoxLayout()
        self.bt_plan = QPushButton("Modo planejamento")
        self.bt_plan.setCheckable(True)
        self.bt_plan.setToolTip("Monta uma árvore de rascunho separada: a real (do jogo) não muda")
        self.bt_plan.toggled.connect(self._modo_plan)
        self.bt_copiar = QPushButton("Copiar a real")
        self.bt_copiar.setToolTip("Começa o rascunho igual à árvore real")
        self.bt_copiar.clicked.connect(self._copiar_real)
        self.bt_copiar.hide()
        hm.addWidget(self.bt_plan, 1)
        hm.addWidget(self.bt_copiar)
        v.addLayout(hm)
        self.lb_pers = tema.Rotulo("", tema.BEGE, 10.5, versalete=False)
        self.lb_pers.setWordWrap(True)
        self.lb_pers.setTextFormat(Qt.RichText)
        v.addWidget(self.lb_pers)
        self.lb_build = tema.Rotulo("", tema.BEGE, 10, versalete=False)
        self.lb_build.setWordWrap(True)
        self.lb_build.setTextFormat(Qt.RichText)
        v.addWidget(self.lb_build)
        self.barra = QProgressBar()
        self.barra.setFormat("%v de %m pontos do plano")
        v.addWidget(self.barra)

        self.abas = QTabWidget()
        self.abas.setStyleSheet("QTabBar::tab { min-width: 44px; padding: -2px 0px 4px 0px; margin-right: -7px; }")
        self.abas.tabBar().setUsesScrollButtons(False)
        self.abas.tabBar().setExpanding(True)
        self.abas.tabBar().setFont(tema.fonte(10))
        # aba: passiva
        w1 = QWidget()
        v1 = QVBoxLayout(w1)
        v1.setContentsMargins(0, 2, 0, 0)
        self.det = QTextBrowser()
        self.det.setOpenLinks(False)
        self.det.anchorClicked.connect(self._link)
        self.det.document().setDefaultStyleSheet(tema.CSS_DOC)
        self.det.setHtml(f"<p style='color:{tema.APAGADO}'>Clique numa passiva da árvore para ver o que ela dá, "
                         "quanto você ganha pegando o caminho até ela e quais builds a usam.</p>")
        v1.addWidget(self.det, 1)
        h = QHBoxLayout()
        self.bt_cam = QPushButton("Mostrar caminho")
        self.bt_cam.clicked.connect(lambda: self.sel and self._mostrar_caminho(self.sel))
        self.bt_marcar = QPushButton("Marcar como pego")
        self.bt_marcar.clicked.connect(self._alternar_marcado)
        h.addWidget(self.bt_cam)
        h.addWidget(self.bt_marcar)
        v1.addLayout(h)
        self.abas.addTab(w1, "Passiva")
        # aba: próximos pontos
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        v2.setContentsMargins(0, 2, 0, 0)
        self.lista = QListWidget()
        self.lista.itemClicked.connect(lambda it: self._ir_para(it.data(Qt.UserRole)))
        v2.addWidget(self.lista, 1)
        self.bt_sugerir = QPushButton("Sugerir notáveis com o conselheiro")
        self.bt_sugerir.setObjectName("principal")
        self.bt_sugerir.clicked.connect(self._sugerir)
        v2.addWidget(self.bt_sugerir)
        self.abas.addTab(w2, "Próximos")
        # aba: totais
        self.tot = QTextBrowser()
        self.tot.document().setDefaultStyleSheet(tema.CSS_DOC)
        self.abas.addTab(self.tot, "Totais")
        # aba: builds parecidas
        w4 = QWidget()
        v4 = QVBoxLayout(w4)
        v4.setContentsMargins(0, 2, 0, 0)
        self.lb_par = tema.Rotulo("", tema.APAGADO, 9.5, versalete=False)
        self.lb_par.setWordWrap(True)
        v4.addWidget(self.lb_par)
        self.lista_par = QListWidget()
        self.lista_par.setWordWrap(True)
        self.lista_par.itemDoubleClicked.connect(lambda *_: self._importar_parecida())
        v4.addWidget(self.lista_par, 1)
        h4 = QHBoxLayout()
        self.bt_guia = QPushButton("Abrir guia")
        self.bt_guia.clicked.connect(self._abrir_guia)
        self.bt_imp = QPushButton("Importar e seguir")
        self.bt_imp.setObjectName("principal")
        self.bt_imp.clicked.connect(self._importar_parecida)
        h4.addWidget(self.bt_guia)
        h4.addWidget(self.bt_imp)
        v4.addLayout(h4)
        self.bt_ninja = QPushButton("Jogadores com esta passiva (poe.ninja)")
        self.bt_ninja.clicked.connect(self._abrir_ninja)
        v4.addWidget(self.bt_ninja)
        self.abas.addTab(w4, "Builds")
        v.addWidget(self.abas, 1)
        raiz.addWidget(lado)

    # ---------- carga ----------
    def arvore_pronta(self):
        from .arvore_view import VisaoArvore
        self.visao = VisaoArvore(self.ctx.arvore, traduzir=self.ctx.texto_pt)
        self.visao.clicado.connect(self._selecionar)
        self.visao.marcar.connect(self._marcar)
        self.visao.pedir_caminho.connect(self._mostrar_caminho)
        self.visao.duplo.connect(self._pegar_ou_soltar)
        self.pilha.addWidget(self.visao)
        self.pilha.setCurrentWidget(self.visao)
        self._focou = False
        self.atualizar(forcar=True)
        if self.isVisible():
            self._focar_uma_vez()

    def erro_arvore(self, msg):
        self.lb_carregando.setText(f"Não consegui baixar a árvore oficial: {msg}")

    def catalogo_mudou(self):
        self._atualizar_parecidas()

    def showEvent(self, e):
        super().showEvent(e)
        self._focar_uma_vez()

    def _focar_uma_vez(self):
        if self.visao and not self._focou:
            self._focou = True
            QTimer.singleShot(0, self.visao.focar_personagem)

    # ---------- atualização ----------
    def atualizar(self, forcar=False):
        if not self.ctx.arvore or not self.visao:
            return
        e = self.ctx.estado_log()
        nomes = self.ctx.nomes()
        nome = self.ctx.personagem()
        self.cb_pers.blockSignals(True)
        if [self.cb_pers.itemText(i) for i in range(self.cb_pers.count())] != nomes:
            self.cb_pers.clear()
            self.cb_pers.addItems(nomes)
        if nome in nomes:
            self.cb_pers.setCurrentText(nome)
        self.cb_pers.blockSignals(False)
        pegos = self._pegos(nome)
        asc_id, classe = self.ctx.asc_e_classe(nome)
        if self.ctx.arvore.usar_classe(classe):      # nós que mudam por classe na 1.0 (Sombra x Monge...)
            self.visao.viewport().update()
            forcar = True
        if forcar or asc_id != self.visao.asc_atual:
            self.visao.definir_asc(asc_id, classe)
        info = self.ctx.info_personagem(nome) if nome else {}
        self.lb_pers.setText(f"{info.get('classe') or 'classe desconhecida'} · nível {info.get('nivel') or '?'} · "
                             f"<span style='color:{tema.OURO_CLARO}'>{len(pegos)}</span> pontos"
                             + ("" if not e or nome == e.personagem else f" <span style='color:{tema.APAGADO}'>(fora de jogo)</span>"))
        ativa = self.ctx.build_ativa(nome)
        if ativa:
            b, perfil, plano = ativa
            ent, tipo = self.ctx.escolha_build(nome)
            self.prog = B.progresso(self.ctx.arvore, plano, pegos)
            # etapa completa (Act 1 -> Act 2...): passa sozinho para a próxima árvore da build
            while (tipo == "seguindo" and not self.planejar and self.prog["alvo"]
                   and len(self.prog["feitos"]) >= len(self.prog["alvo"])):
                i = min(ent.get("arvore", 0), len(perfil["arvores"]) - 1)
                if i + 1 >= len(perfil["arvores"]):
                    break
                plano = perfil["arvores"][i + 1]
                ent["arvore"] = i + 1
                self.ctx.salvar_perfil()
                self.prog = B.progresso(self.ctx.arvore, plano, pegos)
            alvo = set(self.prog["alvo"])
            self.visao.definir_atributos({k: v for k, v in self._atributos_do_plano(plano).items() if k in alvo})
            self.lb_build.setText(f"<span style='color:{tema.AZUL}'>{'Favorita' if tipo == 'favorita' else 'Seguindo'}:</span> "
                                  f"<b>{html.escape(b['nome'])}</b> <span style='color:{tema.APAGADO}'>· {html.escape(perfil['nome'])}"
                                  + (f" · {html.escape(plano['nome'])}" if len(perfil["arvores"]) > 1 and plano.get("nome") else "")
                                  + "</span>")
            self.barra.setMaximum(max(1, len(self.prog["alvo"])))
            self.barra.setValue(len(self.prog["feitos"]))
            self.barra.show()
            self.visao.definir_estado(*self._estado_visao(nome, pegos), self.prog["alvo"], self.prog["proximos"], *self._rt)
        else:
            self.prog = None
            self.visao.definir_atributos({})
            self.lb_build.setText(f"<span style='color:{tema.APAGADO}'>Nenhuma build seguida. Favorite ou siga uma na aba Builds.</span>")
            self.barra.hide()
            self.visao.definir_estado(*self._estado_visao(nome, pegos), None, None, *self._rt)
        if self.planejar:
            real = self.ctx.pegos_sids(nome)
            self.lb_pers.setText(self.lb_pers.text() + f"<br><span style='color:#46d7c3'>Rascunho:</span> "
                                 f"{len(pegos - real)} a pegar · <span style='color:#dc503c'>{len(real - pegos)} a tirar</span>"
                                 f" · {len(pegos)} pontos no total")
        self._preencher_proximos()
        self._preencher_totais(pegos)
        if self.sel:
            self._selecionar(self.sel)
        else:
            self._atualizar_parecidas()

    def _estado_visao(self, nome, pegos):
        """No modo planejamento: real em dourado, só no rascunho em verde-água, real fora do rascunho em vermelho."""
        self._rt = (None, None)
        if not self.planejar:
            return (pegos,)
        real = self.ctx.pegos_sids(nome)
        self._rt = (pegos - real, real - pegos)
        return (real,)

    def _atributos_do_plano(self, plano):
        """Escolhas de atributo da build: o Maxroll guarda 0 = força, 1 = destreza, 2 = inteligência."""
        a = self.ctx.arvore
        out = {}
        for sid, v in (plano.get("atributos") or {}).items():
            sid = str(sid)
            if sid not in a.nos and a.sid_de(sid):
                sid = a.sid_de(sid)
            if sid in a.nos and v in (0, 1, 2):
                out[sid] = ("str", "dex", "int")[v]
        return out

    def _preencher_proximos(self):
        self.lista.clear()
        a = self.ctx.arvore
        if not self.prog:
            self.lista.addItem("Siga uma build para ver a ordem dos pontos.")
            return
        for r in self.prog["remover"][:10]:
            it = QListWidgetItem(f"Tirar: {a.nos[r].nome}")
            it.setData(Qt.UserRole, r)
            it.setForeground(QColor(tema.VERMELHO))
            self.lista.addItem(it)
        for i, (sid, motivo) in enumerate(self.prog["proximos"][:30], start=1):
            n = a.nos[sid]
            atr = self.visao.atributos.get(sid)
            it = QListWidgetItem(f"{i}. {n.nome}" + (f" ({ATRIB_NOME[atr]})" if atr else "") + ("  (respec)" if motivo else ""))
            if atr:
                it.setForeground(QColor(ATRIB_COR[atr][0]))
            it.setData(Qt.UserRole, sid)
            if n.tipo in ("notavel", "keystone"):
                it.setForeground(QColor(tema.OURO_CLARO))
            it.setToolTip("\n".join(self.ctx.texto_pt(s) for s in n.stats))
            self.lista.addItem(it)
        if not self.prog["proximos"] and not self.prog["remover"]:
            self.lista.addItem("Plano completo nesta fase!")

    def _preencher_totais(self, pegos):
        a = self.ctx.arvore
        tot = self.ctx.totais([s for s in pegos if a.nos[s].tipo != "classe"])
        if not tot:
            self.tot.setHtml(f"<p style='color:{tema.APAGADO}'>Nenhum ponto pego ainda.</p>")
            return
        nots = sorted({a.nos[s].nome for s in pegos if a.nos[s].tipo in ("notavel", "keystone")})
        partes = [f"<p style='color:{tema.APAGADO}'>Tudo o que os {len(pegos)} pontos da sua árvore dão, somado.</p>"]
        itens = sorted(tot.items(), key=lambda kv: -kv[1]["qtd"])
        partes.append("<table width='100%'>" + "".join(
            f"<tr><td style='color:{tema.AZUL_MOD}'>{html.escape(self.ctx.texto_pt(linha(m, g)))}</td>"
            f"<td style='color:{tema.APAGADO}' align='right'>{g['qtd']}x</td></tr>" for m, g in itens) + "</table>")
        if nots:
            partes.append(f"<h4>Notáveis e keystones</h4><p>{html.escape(', '.join(nots))}</p>")
        self.tot.setHtml("".join(partes))

    # ---------- interação ----------
    def _trocar_personagem(self, nome):
        if nome and nome != self.ctx.personagem():
            self.ctx.personagem_sel = nome
            self.sel = None
            self._focou = False
            self.atualizar(forcar=True)
            self._focar_uma_vez()
            self.personagem_mudou.emit(nome)

    def _buscar(self, txt):
        if not self.visao:
            return
        termo = txt.strip().lower()
        ach = set(self.ctx.arvore.buscar(txt)) if termo else set()
        if len(termo) >= 3:   # busca também no texto em português
            for sid, n in self.ctx.arvore.nos.items():
                if any(termo in self.ctx.texto_pt(s).lower() for s in n.stats):
                    ach.add(sid)
        self.visao.destacar_busca(ach)
        self.lb_busca.setText(f"{len(ach)} passivas" if termo else "")

    def _ir_para(self, sid):
        if sid and self.visao:
            self.visao.centralizar(sid, zoom=0.32)
            self.visao.selecionar(sid)
            self._selecionar(sid)

    def _selecionar(self, sid):
        self.sel = sid
        self.abas.setCurrentIndex(0) if self.abas.currentIndex() == 1 else None
        a = self.ctx.arvore
        n = a.nos[sid]
        pegos = self._pegos()
        cam = a.caminho(pegos, sid) if (pegos and sid not in pegos) else None
        perfil = self._perfil(pegos)
        stats = "".join(f"<div style='color:{tema.AZUL_MOD}'>{html.escape(self.ctx.texto_pt(s))}</div>"
                        + self._porque(s, perfil) for s in n.stats)
        partes = [f"<h3 style='margin:0'>{html.escape(n.nome)}</h3>"
                  f"<div style='color:{tema.APAGADO}; font-variant:small-caps'>{TIPOS.get(n.tipo, 'Passiva')}</div>{stats}"]
        if perfil and n.stats:
            bate = sorted({t for s in n.stats for t in EXP.combina(s, perfil)})
            if self.prog and sid in self.prog["alvo"]:
                partes.append(f"<p style='color:{tema.VERDE}'><b>Combina com a sua build</b> "
                              f"<span style='color:{tema.APAGADO}'>(está no plano da build que você segue"
                              + (f"; ajuda em {', '.join(bate)}" if bate else "") + ")</span></p>")
            elif bate:
                partes.append(f"<p style='color:{tema.VERDE}'><b>Combina com a sua build</b> "
                              f"<span style='color:{tema.APAGADO}'>(sua build foca em {', '.join(perfil[:4])}; esta passiva ajuda em "
                              f"{', '.join(bate)})</span></p>")
            else:
                partes.append(f"<p style='color:#c8a060'>Não é o foco da sua build "
                              f"<span style='color:{tema.APAGADO}'>(sua build foca em {', '.join(perfil[:4])}). "
                              f"Pode valer como caminho até algo melhor.</span></p>")
        atr = self.visao.atributos.get(sid)
        if atr:
            partes.append(f"<p style='color:{ATRIB_COR[atr][0]}'><b>Na build: escolha {ATRIB_NOME[atr]}</b>"
                          f" <span style='color:{tema.APAGADO}'>(no jogo, ao pegar este ponto, escolha +5 de {ATRIB_NOME[atr].lower()})</span></p>")
        if n.flavour:
            partes.append(f"<p style='color:{tema.APAGADO}'><i>{html.escape(n.flavour)}</i></p>")
        atual = self.ctx.totais(pegos)
        if sid in pegos:
            partes.append(f"<p style='color:{tema.VERDE}'>Você já pegou esta passiva.</p>")
            ls = [self.ctx.texto_pt(linha(m, atual[m])) for m in somar(n.stats) if m in atual]
            if ls:
                partes.append("<h4>Total desta linha na sua árvore</h4>" + "".join(f"<div>{html.escape(l)}</div>" for l in ls))
        elif cam:
            partes.append(f"<p>A <b>{len(cam)}</b> ponto(s) dos seus.</p>")
            linhas = []
            for g, antes, depois in comparar(somar([l for s in cam for l in a.nos[s].stats]), atual):
                txt = f"<b style='color:{tema.VERDE}'>{html.escape(self.ctx.texto_pt(g))}</b>"
                if EXP.combina(g, perfil):
                    txt += f" <span style='color:{tema.OURO_CLARO}'>· combina com a build</span>"
                if depois:
                    txt += (f"<br><span style='color:{tema.APAGADO}'>&nbsp;&nbsp;total: {html.escape(self.ctx.texto_pt(antes))}"
                            f" → {html.escape(self.ctx.texto_pt(depois))}</span>")
                linhas.append(f"<div style='margin-bottom:3px'>{txt}{self._porque(g, None)}</div>")
            partes.append(f"<h4>Pegando o caminho até aqui você ganha</h4>{''.join(linhas)}")
        elif pegos:
            partes.append(f"<p style='color:{tema.APAGADO}'>Fora de alcance dos seus pontos.</p>")
        if n.tipo in ("notavel", "keystone"):
            partes.append("<p><a href='builds:'>Ver builds que usam esta passiva</a></p>")
        self.det.setHtml("".join(partes))
        self.bt_marcar.setText("Desmarcar" if sid in pegos else "Marcar como pego")
        self._atualizar_parecidas()

    def _perfil(self, pegos):
        """Temas da build seguida (ou, sem build, da árvore do personagem)."""
        base = set(self.prog["alvo"]) if self.prog and self.prog.get("alvo") else set(pegos)
        chave = frozenset(base)
        if getattr(self, "_perfil_cache", (None,))[0] != chave:
            self._perfil_cache = (chave, EXP.perfil_da_build(self.ctx.arvore, base))
        return self._perfil_cache[1]

    def _porque(self, linha_en, perfil):
        txt = EXP.explicacao(linha_en)
        if not txt:
            return ""
        return f"<div style='color:{tema.APAGADO}; font-size:9pt; margin:0 0 4px 10px'><i>Por quê: {html.escape(txt)}</i></div>"

    def _link(self, url):
        if url.toString().startswith("builds:"):
            self.abas.setCurrentIndex(3)

    def _mostrar_caminho(self, sid):
        pegos = self._pegos()
        cam = self.ctx.arvore.caminho(pegos, sid) if pegos else []
        self.visao.mostrar_caminho(cam or [])
        self._selecionar(sid)

    # ---------- real x rascunho ----------
    def _pegos(self, nome=None):
        nome = nome or self.ctx.personagem()
        if self.planejar:
            r = self.ctx.rascunho(nome)
            return r if r is not None else self.ctx.pegos_sids(nome)
        return self.ctx.pegos_sids(nome)

    def _set(self, nome, sid, pego):
        if self.planejar:
            if self.ctx.rascunho(nome) is None:
                self.ctx.definir_rascunho(nome, self.ctx.pegos_sids(nome))
            self.ctx.marcar_rascunho(nome, sid, pego)
        else:
            self.ctx.marcar_passiva(nome, sid, pego)

    def _modo_plan(self, ligado):
        self.planejar = ligado
        self.bt_plan.setObjectName("principal" if ligado else "")
        self.bt_plan.setText("Planejando (clique para voltar à real)" if ligado else "Modo planejamento")
        self.bt_plan.style().unpolish(self.bt_plan)
        self.bt_plan.style().polish(self.bt_plan)
        self.bt_copiar.setVisible(ligado)
        self.bt_reset.setText("Limpar rascunho" if ligado else "Resetar árvore")
        nome = self.ctx.personagem()
        if ligado and nome and self.ctx.rascunho(nome) is None:
            self.ctx.definir_rascunho(nome, self.ctx.pegos_sids(nome))
        self.atualizar(forcar=True)

    def _copiar_real(self):
        nome = self.ctx.personagem()
        if nome:
            self.ctx.definir_rascunho(nome, self.ctx.pegos_sids(nome))
            self.atualizar(forcar=True)

    def _resetar(self):
        nome = self.ctx.personagem()
        if not nome or not self.ctx.leitor:
            return
        if self.planejar:
            self.ctx.definir_rascunho(nome, set())
            self.sel = None
            self.atualizar(forcar=True)
            return
        n = len(self._pegos(nome))
        r = QMessageBox.question(self, "Resetar árvore",
                                 f"Tirar os {n} pontos da árvore de {nome} no app?\n\n"
                                 "Isso não mexe no jogo e não dá para desfazer. Os pontos que você pegar no jogo "
                                 "daqui para frente continuam aparecendo sozinhos.")
        if r != QMessageBox.Yes:
            return
        self.ctx.leitor.resetar_arvore(nome)
        self.sel = None
        self.visao.mostrar_caminho([])
        self.atualizar(forcar=True)
        self.personagem_mudou.emit(nome)

    def _origem(self, sid):
        """Pontos de partida para o caminho: os pegos + início da classe (e da ascensão, se for nó de ascensão)."""
        a = self.ctx.arvore
        nome = self.ctx.personagem()
        origem = set(self._pegos(nome))
        asc_id, classe = self.ctx.asc_e_classe(nome)
        if classe and a.inicio_classe.get(classe):
            origem.add(a.inicio_classe[classe])
        alvo_asc = a.nos[sid].asc
        if alvo_asc:
            origem |= {s for s, n in a.nos.items() if n.asc == alvo_asc and n.tipo == "asc_inicio"}
        return origem

    def _pegar_ou_soltar(self, sid):
        """Clique duplo: pega a passiva (com o caminho até ela) ou solta, se já estiver pega."""
        a = self.ctx.arvore
        n = a.nos[sid]
        nome = self.ctx.personagem()
        if not nome or n.tipo in ("classe", "asc_inicio"):
            return
        pegos = self._pegos(nome)
        if sid in pegos:
            self._set(nome, sid, False)
        else:
            cam = a.caminho(self._origem(sid), sid)
            for s in (cam or [sid]):
                if a.nos[s].tipo not in ("classe", "asc_inicio"):
                    self._set(nome, s, True)
        self.visao.mostrar_caminho([])
        self.sel = sid
        self.visao.selecionar(sid)
        self.atualizar()

    def _alternar_marcado(self):
        if self.sel:
            self._marcar(self.sel, self.sel not in self._pegos())

    def _marcar(self, sid, pego):
        self._set(self.ctx.personagem(), sid, pego)
        self.sel = sid
        self.atualizar()

    # ---------- builds parecidas ----------
    def _atualizar_parecidas(self):
        a = self.ctx.arvore
        cat = self.ctx.catalogo or {}
        self.lista_par.clear()
        self._parecidas = []
        if not a or not cat.get("guias"):
            self.lb_par.setText("Montando o catálogo de builds do Maxroll… (só uma vez por dia, leva cerca de 1 minuto)")
            return
        nome = self.ctx.personagem()
        pegos = self._pegos(nome)
        asc_id, classe = self.ctx.asc_e_classe(nome)
        no = self.sel if (self.sel and a.nos[self.sel].tipo in ("notavel", "keystone")) else None
        res = CAT.parecidas(cat, a, pegos, no=no, asc_id=asc_id, limite=10, classe=classe)
        if no and not res:
            res = CAT.parecidas(cat, a, pegos, asc_id=asc_id, limite=10, classe=classe)
            self.lb_par.setText(f"Nenhum guia usa {a.nos[no].nome}. Estas são as que mais seguem o seu caminho:")
        elif no:
            self.lb_par.setText(f"Builds com {a.nos[no].nome}, da que mais segue o seu caminho para a que menos segue:")
        else:
            self.lb_par.setText("Builds que seguem o caminho de nós que você está seguindo (clique num notável para filtrar):")
        self._parecidas = res
        for g, cob, tem, mesma in res:
            asc = a.ascensoes.get(g.get("asc_id"), ("", ""))[1] or g.get("ascensao", "")
            it = QListWidgetItem(f"{g['titulo']}\n{int(round(cob * 100))}% do seu caminho"
                                 + (f" · {asc}" if asc else "") + (" · sua ascensão" if mesma else ""))
            if mesma:
                it.setForeground(QColor(tema.OURO_CLARO))
            it.setToolTip(g["url"])
            self.lista_par.addItem(it)
        if res:
            self.lista_par.setCurrentRow(0)
        self.bt_ninja.setEnabled(True)

    def _guia_sel(self):
        i = self.lista_par.currentRow()
        return self._parecidas[i][0] if 0 <= i < len(self._parecidas) else None

    def _abrir_guia(self):
        g = self._guia_sel()
        if g:
            webbrowser.open(g["url"])

    def _abrir_ninja(self):
        a = self.ctx.arvore
        nome = a.nos[self.sel].nome if (a and self.sel and a.nos[self.sel].tipo in ("notavel", "keystone")) else None
        webbrowser.open(CAT.link_poe_ninja(self.ctx.avaliador.liga(), nome))

    def _importar_parecida(self):
        g = self._guia_sel()
        if not g:
            return
        self.bt_imp.setEnabled(False)
        self.bt_imp.setText("Importando…")
        self._t = Tarefa(lambda: B.salvar(B.importar(g["planner_url"])), self)
        self._t.ok.connect(self._importou)
        self._t.falha.connect(lambda m: (self.bt_imp.setEnabled(True), self.bt_imp.setText("Importar e seguir"),
                                         self.lb_par.setText(f"Erro ao importar: {m}")))
        self._t.start()

    def _importou(self, b):
        self.bt_imp.setEnabled(True)
        self.bt_imp.setText("Importar e seguir")
        self.ctx.esquecer_build_cache()
        self.ctx.seguir(b["id"], 0, 0)
        self.build_importada.emit()
        self.atualizar(forcar=True)

    def _sugerir(self):
        a = self.ctx.arvore
        pegos = self._pegos()
        if not pegos:
            self.perguntar.emit("Ainda não peguei nenhum ponto de passiva. Por onde começo na árvore com a minha build?")
            return
        dist = a.distancias(pegos, limite=10)
        cands = sorted((d, s) for s, d in dist.items() if d > 0 and a.nos[s].tipo in ("notavel", "keystone"))
        linhas = [f"- {a.nos[s].nome} (a {d} pontos): " + "; ".join(a.nos[s].stats) for d, s in cands[:45]]
        pegos_nomes = sorted({a.nos[s].nome for s in pegos if a.nos[s].tipo in ("notavel", "keystone")})
        txt = ("Estes são os notáveis e keystones que estão ao meu alcance na árvore (com a distância em pontos). "
               "Escolha os 5 melhores para a minha build, em ordem, explicando em uma linha cada e dizendo o que "
               "pegar no caminho. Notáveis que já tenho: " + (", ".join(pegos_nomes) or "nenhum") + ".\n\n" + "\n".join(linhas))
        self.perguntar.emit(txt)
