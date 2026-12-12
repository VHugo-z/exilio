"""Aba de builds: importar, escolher qual seguir e ver o que falta."""
import html
import re
import webbrowser

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QPlainTextEdit, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressBar, QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from . import builds as B
from . import catalogo as CAT
from . import imagens as IMG
from .arvore import NOME_CLASSE_PT
from . import traducao as TR
from .advisor import achar_claude
from . import tema
from .overlay import Tarefa


def icone_estrela(cheia=True, tam=18):
    pm = QPixmap(tam, tam)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    import math
    path = QPainterPath()
    for i in range(10):
        r = tam * (0.46 if i % 2 == 0 else 0.2)
        a = -math.pi / 2 + i * math.pi / 5
        pt = QPointF(tam / 2 + r * math.cos(a), tam / 2 + 0.5 + r * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.setPen(QPen(QColor("#2a1d0c"), 1.1))
    p.setBrush(QColor("#e8c66e") if cheia else QColor(0, 0, 0, 0))
    if not cheia:
        p.setPen(QPen(QColor("#8a7552"), 1.2))
    p.drawPath(path)
    p.end()
    return QIcon(pm)


class AbaBuilds(QWidget):
    mudou = Signal()            # build seguida mudou
    ver_arvore = Signal()
    perguntar = Signal(str)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.lista_b = []
        self._ver_original = False
        self._traduzindo = None
        self._erro_trad = {}
        self._renovadas = set()
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(10, 10, 10, 10)
        raiz.setSpacing(10)

        # ---- lista de builds
        esq = tema.Moldura()
        tema.lateral(esq, 257, 330)   # largura acompanha a janela (encolhe em telas pequenas)
        v = QVBoxLayout(esq)
        v.setContentsMargins(12, 10, 12, 12)
        v.addWidget(tema.Secao("Importar build"))
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Link do Maxroll, pobb.in, poe.ninja… ou código do PoB")
        self.ed.returnPressed.connect(self.importar)
        v.addWidget(self.ed)
        self.bt_imp = QPushButton("Importar")
        self.bt_imp.setObjectName("principal")
        self.bt_imp.clicked.connect(self.importar)
        v.addWidget(self.bt_imp)
        self.bt_arq = QPushButton("Abrir arquivo da build")
        self.bt_arq.setToolTip("Arquivo .build ou .zip do planejador de builds do jogo "
                               "(no Mobalytics: Build Planner Export > Download Build File)")
        self.bt_arq.clicked.connect(self.abrir_arquivo)
        v.addWidget(self.bt_arq)
        dica = tema.Rotulo("Maxroll: pontos e gemas por ato. Path of Building: árvore final, gemas e itens. "
                           "Mobalytics: no guia, clique em Download Build File e abra o .zip em \"Abrir arquivo da build\".",
                           tema.APAGADO, 9.5, versalete=False)
        dica.setWordWrap(True)
        v.addWidget(dica)
        self.bt_guias = QPushButton("Guias para a sua classe")
        self.bt_guias.setToolTip("Guias do Maxroll para a classe do personagem atual, com importação num clique")
        self.bt_guias.clicked.connect(self.mostrar_guias)
        v.addWidget(self.bt_guias)
        v.addWidget(tema.Secao("Suas builds"))
        self.lista = QListWidget()
        self.lista.setWordWrap(True)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.currentRowChanged.connect(self._mostrar)
        v.addWidget(self.lista, 1)
        self.bt_fav = QPushButton("Favoritar")
        self.bt_fav.setIcon(icone_estrela(False))
        self.bt_fav.setToolTip("A favorita é seguida por todos os personagens que não seguem outra build "
                               "e sempre entra nas recomendações do conselheiro")
        self.bt_fav.clicked.connect(self.favoritar)
        v.addWidget(self.bt_fav)
        h = QHBoxLayout()
        self.bt_seguir = QPushButton("Seguir com o personagem")
        self.bt_seguir.setObjectName("principal")
        self.bt_seguir.clicked.connect(self.seguir)
        bt_apagar = QPushButton("Apagar")
        bt_apagar.clicked.connect(self.apagar)
        h.addWidget(self.bt_seguir, 1)
        h.addWidget(bt_apagar)
        v.addLayout(h)
        raiz.addWidget(esq)

        # ---- detalhes
        dir_ = tema.Moldura()
        d = QVBoxLayout(dir_)
        d.setContentsMargins(14, 10, 14, 12)
        self.titulo = tema.Secao("Nenhuma build selecionada")
        d.addWidget(self.titulo)
        self.lb_info = tema.Rotulo("", tema.APAGADO, 10, versalete=False)
        self.lb_info.setTextFormat(Qt.RichText)
        self.lb_info.setOpenExternalLinks(True)
        d.addWidget(self.lb_info)
        h2 = QHBoxLayout()
        h2.addWidget(tema.Rotulo("Fase", tema.OURO, 10.5))
        self.cb_perfil = QComboBox()
        self.cb_perfil.currentIndexChanged.connect(self._trocar_perfil)
        h2.addWidget(self.cb_perfil, 1)
        h2.addWidget(tema.Rotulo("Árvore", tema.OURO, 10.5))
        self.cb_arv = QComboBox()
        self.cb_arv.currentIndexChanged.connect(self._render)
        h2.addWidget(self.cb_arv, 1)
        d.addLayout(h2)
        self.barra = QProgressBar()
        self.barra.setFormat("Árvore: %v de %m pontos")
        d.addWidget(self.barra)
        self.txt = QTextBrowser()
        self.txt.setOpenLinks(False)          # links do Maxroll abrem no navegador; "importar:" importa o guia
        self.txt.anchorClicked.connect(self._link)
        self.txt.document().setDefaultStyleSheet(tema.CSS_DOC)
        self._img_faltando = set()
        self._t_img = QTimer(self, singleShot=True, interval=400, timeout=self._redesenhar_imagens)
        IMG.carregador().pronto.connect(self._imagem_pronta)
        d.addWidget(self.txt, 1)
        h3 = QHBoxLayout()
        b1 = QPushButton("Ver na árvore")
        b1.clicked.connect(self._ver_arvore)
        b2 = QPushButton("O que melhorar agora?")
        b2.setObjectName("principal")
        b2.clicked.connect(self._o_que_melhorar)
        h3.addWidget(b1)
        h3.addStretch()
        h3.addWidget(b2)
        d.addLayout(h3)
        raiz.addWidget(dir_, 1)
        self.recarregar()

    # ---------- lista ----------
    def recarregar(self, selecionar=None):
        self.ctx.esquecer_build_cache()
        fav = (self.ctx.perfil.get("favorita") or {}).get("id")
        nome = self.ctx.personagem()
        seg = (self.ctx.perfil["seguindo"].get(nome) or {}).get("id")
        atual = selecionar or (self._atual() or {}).get("id")
        self.lista_b = sorted(B.listar(), key=lambda b: (b["id"] != fav, b["id"] != seg, b["nome"].lower()))
        self.lista.blockSignals(True)
        self.lista.clear()
        alvo = 0
        for i, b in enumerate(self.lista_b):
            marcas = []
            if b["id"] == seg:
                marcas.append(f"seguindo com {nome}")
            elif b["id"] == fav and nome and not seg:
                marcas.append(f"seguida por {nome}")
            it = QListWidgetItem(b["nome"] + (f"\n({', '.join(marcas)})" if marcas else ""))
            if b["id"] == fav:
                it.setIcon(icone_estrela(True))
                it.setForeground(QColor(tema.OURO_CLARO))
            it.setToolTip(f"{b['fonte']} · importada em {b.get('importado', '')}")
            self.lista.addItem(it)
            if b["id"] == (atual or seg or fav):
                alvo = i
        self.lista.blockSignals(False)
        nm = self.ctx.personagem()
        self.bt_seguir.setEnabled(bool(nm))
        self._rotulo_guias()
        if self.lista_b:
            self.lista.setCurrentRow(alvo)
            self._mostrar(alvo)
        else:
            self.mostrar_guias()

    # ---------- guias do Maxroll para a classe ----------
    def _classe(self):
        a = self.ctx.arvore
        if not a:
            return None
        return self.ctx.asc_e_classe(self.ctx.personagem())[1]

    def _rotulo_guias(self):
        c = self._classe()
        pt = NOME_CLASSE_PT.get(c, c) if c else ""
        self.bt_guias.setText(f"Guias para {pt}" if pt else "Guias para a sua classe")

    def catalogo_mudou(self):
        if not self.lista_b or self.lista.currentRow() < 0:
            self.mostrar_guias()

    def mostrar_guias(self):
        """Mostra à direita os guias do Maxroll da classe do personagem, com "Importar e seguir"."""
        self.lista.blockSignals(True)
        self.lista.setCurrentRow(-1)
        self.lista.clearSelection()
        self.lista.blockSignals(False)
        self._limpar_detalhes()
        a, cat = self.ctx.arvore, self.ctx.catalogo or {}
        classe = self._classe()
        nome = self.ctx.personagem()
        pt = NOME_CLASSE_PT.get(classe, classe) if classe else ""
        self.titulo.setText(f"Guias para {pt}" if pt else "Guias do Maxroll")
        partes = []
        if not self.lista_b:
            partes.append(f"<p style='color:{tema.APAGADO}'>Você ainda não tem builds. Importe um guia abaixo ou cole "
                          "à esquerda o link de um planner do Maxroll ou um código do Path of Building.</p>")
        if not cat.get("guias"):
            partes.append(f"<p style='color:{tema.APAGADO}'>Montando o catálogo de guias do Maxroll… "
                          "(leva cerca de 1 minuto)</p>")
        elif not classe:
            partes.append(f"<p style='color:{tema.APAGADO}'>Ainda não sei a classe de {html.escape(nome or 'seu personagem')}: "
                          "o jogo só escreve a classe no log quando o personagem sobe de nível.</p>")
        else:
            gs = CAT.da_classe(cat, a, classe)
            if not gs:
                partes.append(f"<p style='color:{tema.APAGADO}'>O Maxroll ainda não tem guia para {pt}. "
                              "Assim que publicar, ele aparece aqui (o catálogo é atualizado todo dia e a cada árvore nova).</p>")
            else:
                partes.append(f"<p>{len(gs)} guia(s) do Maxroll para {pt}. <b>Importar e seguir</b> traz a ordem dos "
                              f"pontos e as gemas por ato e passa a seguir a build com {html.escape(nome or 'o personagem')}.</p><ul>")
                for g in gs:
                    asc = a.ascensoes.get(g.get("asc_id"), ("", ""))[1] if a else ""
                    nivel = " · nivelamento" if "leveling" in g.get("slug", "") else ""
                    partes.append(f"<li><span style='color:{tema.OURO_CLARO}'>{html.escape(g['titulo'])}</span>"
                                  f"<span style='color:{tema.APAGADO}'>{(' · ' + html.escape(asc)) if asc else ''}{nivel}</span><br>"
                                  f"<a href='importar:{html.escape(g['slug'])}'>Importar e seguir</a> &nbsp;·&nbsp; "
                                  f"<a href='{html.escape(g['url'])}'>abrir o guia</a></li>")
                partes.append("</ul>")
        self.txt.setHtml("".join(partes))

    def _limpar_detalhes(self):
        self.lb_info.setText("")
        for cb in (self.cb_perfil, self.cb_arv):
            cb.blockSignals(True)
            cb.clear()
            cb.blockSignals(False)
        self.barra.hide()
        self.bt_fav.setText("Favoritar")
        self.bt_fav.setIcon(icone_estrela(False))
        nome = self.ctx.personagem()
        self.bt_seguir.setText(f"Seguir com {nome}" if nome else "Seguir")

    def _link(self, url):
        u = url.toString()
        if u in ("notas:original", "notas:pt"):
            self._ver_original = u == "notas:original"
            if u == "notas:pt":
                self._erro_trad.clear()
            barra = self.txt.verticalScrollBar().value()
            self._render()
            self.txt.verticalScrollBar().setValue(barra)
            return
        if u == "notas:colar":
            self._colar_notas()
            return
        if u == "notas:apagar":
            b = self._atual()
            if b and QMessageBox.question(self, "Notas do autor", "Apagar as notas que você colou nesta build?") \
                    == QMessageBox.StandardButton.Yes:
                B.definir_notas(b, "")
                self.ctx.esquecer_build_cache()
                self._render()
            return
        if u.startswith("importar:"):
            g = next((g for g in (self.ctx.catalogo or {}).get("guias", []) if g["slug"] == u[len("importar:"):]), None)
            if g:
                self._importar_guia(g)
        else:
            webbrowser.open(u)

    def _importar_guia(self, g):
        self.titulo.setText(f"Importando {g['titulo']}…")
        self._t = Tarefa(lambda: B.salvar(B.importar(g["planner_url"])), self)

        def pronto(b):
            nome = self.ctx.personagem()
            self.ctx.esquecer_build_cache()
            if nome:
                self.ctx.seguir(b["id"], 0, 0, nome=nome)
            if not self.ctx.perfil.get("favorita"):
                self.ctx.favoritar(b["id"])
            self.recarregar(b["id"])
            self.mudou.emit()
        self._t.ok.connect(pronto)
        self._t.falha.connect(self._falhou)
        self._t.start()

    def importar(self):
        txt = self.ed.text().strip()
        if not txt:
            return
        self.bt_imp.setEnabled(False)
        self.bt_imp.setText("Importando…")
        self._t = Tarefa(lambda: B.salvar(B.importar(txt)), self)
        self._t.ok.connect(self._importou)
        self._t.falha.connect(self._falhou)
        self._t.start()

    def abrir_arquivo(self):
        import os
        pasta = os.path.join(os.path.expanduser("~"), "Downloads")
        caminho, _ = QFileDialog.getOpenFileName(self, "Abrir arquivo da build", pasta if os.path.isdir(pasta) else "",
                                                 "Build do jogo (*.zip *.build);;Todos os arquivos (*)")
        if not caminho:
            return
        self.ed.setText(caminho)
        self.importar()

    def _importou(self, b):
        if b.get("nos_faltando"):
            QMessageBox.information(self, "Importar build", f"{b['nos_faltando']} ponto(s) da árvore desse arquivo não "
                                    "existem na árvore atual e ficaram de fora. O resto da build foi importado.")
        self.bt_imp.setEnabled(True)
        self.bt_imp.setText("Importar")
        self.ed.clear()
        if not self.ctx.perfil.get("favorita"):
            self.ctx.esquecer_build_cache()
            self.ctx.favoritar(b["id"])
            self.mudou.emit()
        self.recarregar(b["id"])

    def _falhou(self, msg):
        self.bt_imp.setEnabled(True)
        self.bt_imp.setText("Importar")
        QMessageBox.warning(self, "Importar build", msg)

    def _atual(self):
        i = self.lista.currentRow()
        return self.lista_b[i] if 0 <= i < len(self.lista_b) else None

    def _indices(self):
        return max(0, self.cb_perfil.currentIndex()), max(0, self.cb_arv.currentIndex())

    def seguir(self):
        b = self._atual()
        nome = self.ctx.personagem()
        if not b or not nome:
            return
        if (self.ctx.perfil["seguindo"].get(nome) or {}).get("id") == b["id"]:
            self.ctx.parar_de_seguir(nome)
        else:
            self.ctx.seguir(b["id"], *self._indices(), nome=nome)
        self.recarregar(b["id"])
        self.mudou.emit()

    def favoritar(self):
        b = self._atual()
        if not b:
            return
        self.ctx.favoritar(b["id"], *self._indices())
        self.recarregar(b["id"])
        self.mudou.emit()

    def apagar(self):
        b = self._atual()
        if not b:
            return
        if QMessageBox.question(self, "Apagar build", f"Apagar “{b['nome']}” da sua lista?") != QMessageBox.Yes:
            return
        self.ctx.apagar_build(b["id"])
        self.recarregar()
        self.mudou.emit()

    def _botoes(self, b):
        fav = (self.ctx.perfil.get("favorita") or {}).get("id") == b["id"]
        self.bt_fav.setText("Tirar dos favoritos" if fav else "Favoritar")
        self.bt_fav.setIcon(icone_estrela(fav))
        nome = self.ctx.personagem()
        seg = (self.ctx.perfil["seguindo"].get(nome) or {}).get("id") == b["id"]
        self.bt_seguir.setText("Parar de seguir" if seg else (f"Seguir com {nome}" if nome else "Seguir"))
        self.bt_seguir.setToolTip(f"Parar de seguir esta build com {nome}" if seg else "")

    # ---------- detalhes ----------
    def _mostrar(self, i):
        b = self._atual()
        if not b:
            return
        self.titulo.setText(b["nome"])
        asc = ""
        if self.ctx.arvore and b.get("asc_id"):
            asc = " · ".join(x for x in self.ctx.arvore.ascensoes.get(b["asc_id"], ("", "")) if x)
        asc = asc or " · ".join(x for x in (b.get("classe"), b.get("ascensao")) if x)
        link = f" · <a href='{b['url']}'>abrir original</a>" if b.get("url") else ""
        self.lb_info.setText(f"{b['fonte']}{(' · ' + asc) if asc else ''}{link}")
        self._botoes(b)
        ent = next((e for e in (self.ctx.perfil["seguindo"].get(self.ctx.personagem()), self.ctx.perfil.get("favorita"))
                    if e and e.get("id") == b["id"]), {})
        self.cb_perfil.blockSignals(True)
        self.cb_perfil.clear()
        for p in b["perfis"]:
            self.cb_perfil.addItem(p["nome"])
        self.cb_perfil.setCurrentIndex(min(ent.get("perfil", 0), self.cb_perfil.count() - 1))
        self.cb_perfil.blockSignals(False)
        self._trocar_perfil(self.cb_perfil.currentIndex(), arv=ent.get("arvore", 0))

    def _trocar_perfil(self, i, arv=0):
        b = self._atual()
        if not b or i < 0:
            return
        p = b["perfis"][i]
        self.cb_arv.blockSignals(True)
        self.cb_arv.clear()
        for a in p["arvores"]:
            self.cb_arv.addItem(a["nome"] or "Árvore")
        self.cb_arv.setCurrentIndex(min(arv, max(0, self.cb_arv.count() - 1)))
        self.cb_arv.blockSignals(False)
        self._render()

    def _render(self, *_):
        b = self._atual()
        if not b:
            return
        ip = max(0, self.cb_perfil.currentIndex())
        p = b["perfis"][ip]
        if self.cb_arv.currentIndex() >= 0 and self.ctx.atualizar_indices(b["id"], ip, self.cb_arv.currentIndex()):
            self.mudou.emit()
        a = self.ctx.arvore
        if a:
            a.usar_classe(self.ctx.asc_e_classe(self.ctx.personagem())[1])   # nós que mudam por classe na 1.0
        partes = []
        plano = p["arvores"][self.cb_arv.currentIndex()] if p["arvores"] and self.cb_arv.currentIndex() >= 0 else None
        if a and plano:
            pegos = self.ctx.pegos_sids()
            pr = B.progresso(a, plano, pegos)
            self.barra.setMaximum(max(1, len(pr["alvo"])))
            self.barra.setValue(len(pr["feitos"]))
            self.barra.show()
            prox = []
            for r in pr["remover"][:8]:
                prox.append(f"<li><span style='color:{tema.VERMELHO}'>Tirar</span> {html.escape(a.nos[r].nome)}</li>")
            for sid, mot in pr["proximos"][:12]:
                n = a.nos[sid]
                cor = tema.OURO_CLARO if n.tipo in ("notavel", "keystone") else tema.BEGE
                prox.append(f"<li><span style='color:{cor}'>{html.escape(n.nome)}</span>"
                            f"{' <i>(respec)</i>' if mot else ''}</li>")
            if prox:
                partes.append("<h3>Próximos pontos</h3><ol>" + "".join(prox) + "</ol>")
            elif pr["alvo"]:
                partes.append(f"<h3>Árvore</h3><p style='color:{tema.VERDE}'>Você já tem todos os pontos desta fase.</p>")
            if pr["fora"]:
                partes.append(f"<p style='color:{tema.APAGADO}'>{len(pr['fora'])} ponto(s) seus não estão no plano: "
                              + ", ".join(html.escape(a.nos[s].nome) for s in list(pr["fora"])[:10]) + "</p>")
        else:
            self.barra.hide()
        # gemas
        ato = (self.ctx.estado_log().ato if self.ctx.estado_log() else None)
        if p["gemas"]:
            partes.append("<h3>Gemas</h3>")
            aqui = None             # etapas por nível ("Nível 31-40"): a do nível do personagem
            if not (ato and any(re.search(rf"\b(?:Act|Ato)\s*\d", et["etapa"], re.I) for et in p["gemas"])):
                from .aba_gemas import nivel_da_etapa
                nv_pers = int((self.ctx.info_personagem(self.ctx.personagem()) or {}).get("nivel") or 0) \
                    if self.ctx.personagem() else 0
                nv, niveis = 0, []
                for et in p["gemas"]:
                    nv = nivel_da_etapa(et["etapa"], p.get("nome", ""), nv)
                    niveis.append(nv)
                if nv_pers and len(set(niveis)) > 1:
                    aqui = max([i for i, n in enumerate(niveis) if n <= nv_pers], default=0)
            for i_et, et in enumerate(p["gemas"]):
                atual = (i_et == aqui) if aqui is not None else \
                    (ato and re.search(rf"\bAct\s*{ato}\b|\bAto\s*{ato}\b", et["etapa"], re.I))
                cab = html.escape(et["etapa"]) + (f" <span style='color:{tema.VERDE}'>(você está aqui)</span>" if atual else "")
                linhas = []
                for g in et["grupos"]:
                    skill = [x for x in g if x.get("tipo") != "suporte"]
                    sup = [x for x in g if x.get("tipo") == "suporte"]
                    principal = ", ".join(self._img(x["nome"], 20) + html.escape(x["nome"]) for x in skill) or \
                        self._img(g[0]["nome"], 20) + html.escape(g[0]["nome"])
                    linha = f"<b>{principal}</b>"
                    if sup:
                        linha += f" <span style='color:{tema.APAGADO}'>+ " + ", ".join(
                            self._img(x["nome"], 18) + html.escape(x["nome"]) for x in sup) + "</span>"
                    linhas.append(f"<li>{linha}</li>")
                partes.append(f"<h4 style='margin-bottom:2px'>{cab}</h4><ul>{''.join(linhas)}</ul>")
        if p["itens"]:
            partes.append("<h3>Itens</h3><table>" + "".join(
                f"<tr><td>{self._img_item(i)}</td><td style='color:{tema.APAGADO}'>{html.escape(i['slot'])}</td>"
                f"<td style='color:{tema.COR_RARIDADE.get({'rare': 'raro', 'unique': 'unico', 'magic': 'magico'}.get((i.get('raridade') or '').lower(), 'normal'), tema.BEGE)}'>"
                f"{html.escape(i['titulo'])}</td></tr>" for i in p["itens"]) + "</table>")
        if p.get("stats"):
            chaves = ["Life", "EnergyShield", "Mana", "Spirit", "FireResist", "ColdResist", "LightningResist", "ChaosResist",
                      "TotalDPS", "CombinedDPS", "Evasion", "Armour"]
            ls = [f"<tr><td style='color:{tema.APAGADO}'>{k}</td><td>{html.escape(str(p['stats'][k]))}</td></tr>"
                  for k in chaves if k in p["stats"]]
            if ls:
                partes.append("<h3>Metas da build (Path of Building)</h3><table>" + "".join(ls) + "</table>")
        coladas = B.limpar_notas_coladas(b.get("notas_autor") or "")   # notas coladas antes da 1.4.6 também
        notas = coladas or (p.get("notas") or b.get("notas") or "")[:4000]
        if b.get("fonte") == "Maxroll" and b.get("notas_v", 1) < 2 and b["id"] not in self._renovadas:
            self._renovadas.add(b["id"])
            t = Tarefa(lambda: B.renovar_notas(b), self)
            t.ok.connect(lambda _b: (self.ctx.esquecer_build_cache(), self.recarregar(b["id"])))
            self._t_renovar = t
            t.start()
            partes.append("<h3>Notas do autor</h3><p style='color:#7f735f'>Atualizando as notas do guia…</p>")
            notas = ""
        if notas:
            partes.append(self._html_notas(notas))
            if coladas:
                partes.append(f"<p style='color:{tema.APAGADO}; font-size:9pt'>Notas coladas por você · "
                              "<a href='notas:colar'>trocar</a> · <a href='notas:apagar'>apagar</a></p>")
        elif b.get("fonte") != "Maxroll":
            partes.append("<h3>Notas do autor</h3>"
                          f"<p style='color:{tema.APAGADO}'>Esta build não traz o texto do guia. "
                          "Abra o guia no site, selecione o texto (Ctrl+A pega a página toda), copie e "
                          "<a href='notas:colar'>cole as notas do autor aqui</a>. Elas aparecem nesta parte "
                          "e são traduzidas como as do Maxroll.</p>")
        self.txt.setHtml("".join(partes))

    # ---------- notas do autor coladas pelo usuário ----------
    # ---------- imagens ----------
    def _img(self, nome, tam=20):
        """Imagem de gema/item pelo nome em inglês (as builds vêm em inglês)."""
        from .aba_gemas import nome_gema
        url = IMG.url_item(base=nome_gema(nome)) or IMG.url_item(base=nome)
        if not url:
            return ""
        tag = IMG.html_img(url, tam)
        if not tag:
            self._img_faltando.add(url)
            return ""
        return tag + " "

    def _img_item(self, i):
        unico = (i.get("raridade") or "").lower() == "unique"
        linhas = [l.strip() for l in (i.get("texto") or "").split("\n") if l.strip()]
        base = linhas[1] if unico and len(linhas) > 1 and linhas[0] == i["titulo"] else (linhas[0] if linhas else i["titulo"])
        url = IMG.url_item(base=base, unico=i["titulo"] if unico else None) or IMG.url_item(base=i["titulo"])
        if not url:
            return ""
        tag = IMG.html_img(url, 34)
        if not tag:
            self._img_faltando.add(url)
        return tag

    def _redesenhar_imagens(self):
        """Imagens que acabaram de baixar: redesenha sem perder a posição da rolagem."""
        if not self.isVisible():
            return
        barra = self.txt.verticalScrollBar()
        pos = barra.value()
        self._render()
        barra.setValue(pos)

    def _imagem_pronta(self, url):
        if url in self._img_faltando:
            self._img_faltando.discard(url)
            self._t_img.start()

    def _colar_notas(self):
        b = self._atual()
        if not b:
            return
        d = QDialog(self)
        d.setWindowTitle("Notas do autor")
        d.setMinimumSize(620, 460)
        d.setStyleSheet(f"QDialog {{ background: {tema.FUNDO}; background-image: url(\"{tema.TEX.get('pedra', '')}\"); }}")
        v = QVBoxLayout(d)
        v.addWidget(tema.Secao("Notas do autor"))
        dica = tema.Rotulo("Cole o texto do guia (no site: selecione o texto, Ctrl+C, e aqui Ctrl+V). "
                           f"Até {B.MAX_NOTAS_COLADAS // 1000} mil caracteres; o resto é cortado.",
                           tema.APAGADO, 9.5, versalete=False)
        dica.setWordWrap(True)
        v.addWidget(dica)
        ed = QPlainTextEdit(b.get("notas_autor", ""))
        ed.setPlaceholderText("Cole aqui o texto do guia…")
        v.addWidget(ed, 1)
        h = QHBoxLayout()
        h.addStretch()
        bc = QPushButton("Cancelar")
        bc.clicked.connect(d.reject)
        bs = QPushButton("Salvar")
        bs.setObjectName("principal")
        bs.clicked.connect(d.accept)
        h.addWidget(bc)
        h.addWidget(bs)
        v.addLayout(h)
        tema.aplicar_versalete(d)
        self._dlg_notas = d
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        B.definir_notas(b, ed.toPlainText())
        self.ctx.esquecer_build_cache()
        self._ver_original = False
        self._render()

    # ---------- notas do autor, traduzidas ----------
    def _html_notas(self, notas):
        pt = TR.notas_traduzidas(notas)
        cab = "<h3>Notas do autor</h3>"
        if pt and not self._ver_original:
            return (cab + f"<p style='color:{tema.APAGADO}; font-size:9pt'>Traduzidas pelo Claude · "
                    "<a href='notas:original'>ver o original em inglês</a></p>"
                    f"<p style='white-space:pre-wrap'>{html.escape(pt)}</p>")
        if pt:
            aviso = "<a href='notas:pt'>ver em português</a>"
        elif self._traduzindo == notas:
            aviso = "Traduzindo para o português…"
        elif self._erro_trad.get(notas):
            aviso = f"Não deu para traduzir ({html.escape(self._erro_trad[notas])}). <a href='notas:pt'>Tentar de novo</a>"
        else:
            aviso = self._traduzir(notas)
        return (cab + f"<p style='color:{tema.APAGADO}; font-size:9pt'>{aviso}</p>"
                f"<p style='white-space:pre-wrap'>{html.escape(notas)}</p>")

    def _traduzir(self, notas):
        if self._traduzindo:
            return "Traduzindo outras notas; estas vêm em seguida."
        exe = achar_claude(self.ctx.cfg.get("claude_exe", ""))
        if not exe:
            return "Para traduzir, instale o Claude Code (o mesmo do Conselheiro)."
        self._traduzindo = notas
        self._t_notas = Tarefa(lambda: TR.traduzir_notas(exe, notas), self)

        def fim(*_):
            self._traduzindo = None
            self._render()
        self._t_notas.ok.connect(fim)
        self._t_notas.falha.connect(lambda m: (self._erro_trad.__setitem__(notas, str(m)[:120]), fim()))
        self._t_notas.start()
        return "Traduzindo para o português…"

    def _ver_arvore(self):
        b = self._atual()
        if b and self.ctx.escolha_build()[0] and self.ctx.escolha_build()[0].get("id") != b["id"]:
            self.seguir()
        elif b and not self.ctx.escolha_build()[0]:
            self.seguir()
        self.ver_arvore.emit()

    def _o_que_melhorar(self):
        b = self._atual()
        self.perguntar.emit("Compare o meu personagem atual com a build que estou seguindo. Diga, em ordem de prioridade: "
                            "1) os próximos pontos da árvore; 2) gemas e suportes que faltam para o meu ato; "
                            "3) o que procurar de equipamento e quais metas (vida, resistências, dano) atingir agora.")
