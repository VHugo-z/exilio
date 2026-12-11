"""Aba Mapa: onde o personagem está, o que tem de permanente na área e o checklist da campanha.
Também o aviso que aparece por cima do jogo ao entrar numa área com bônus que você ainda não pegou."""
import html
from urllib.parse import quote, unquote

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout, QWidget

from . import campanha as C
from . import tema

COR_TIPO = {"pontos": tema.OURO_CLARO, "espirito": "#b48cf0", "resist": "#78b4f0", "vida": "#e06a5a",
            "escolha": "#e0b060", "ascensao": "#46d7c3", "outro": tema.BEGE}
NOME_TIPO = {"pontos": "Pontos de passiva", "espirito": "Espírito", "resist": "Resistência", "vida": "Vida",
             "escolha": "Escolha permanente", "ascensao": "Ascensão", "outro": "Bônus"}


def _item_html(b, feito, destaque=False):
    cor = COR_TIPO.get(b["tipo"], tema.BEGE)
    link = "bonus:" + quote(C.chave(b))
    titulo = "Clique para marcar que ainda falta" if feito else "Clique para marcar como pego"
    estado = (f"<a href='{link}' title='{titulo}' style='color:{tema.VERDE}; text-decoration:none'>FEITO</a>" if feito
              else f"<a href='{link}' title='{titulo}' style='color:{tema.OURO_CLARO if destaque else tema.APAGADO}; "
                   f"text-decoration:none'>FALTA</a>")
    t = (f"<tr><td width='56' valign='top' style='padding:3px 6px 6px 0; font-size:9pt'>{estado}</td><td style='padding-bottom:6px'>"
         f"<b style='color:{cor}'>{html.escape(b['recompensa'])}</b><br>"
         f"<span style='color:{tema.BEGE}'>{html.escape(b['nomes'][0])}</span>"
         f" <span style='color:{tema.APAGADO}'>· {html.escape(b['fonte'])}</span><br>"
         f"<span style='color:{tema.APAGADO}'>{html.escape(b['como'])}</span>")
    if b.get("irreversivel"):
        t += f"<br><span style='color:#dc503c'>Escolha permanente: pense na build antes.</span>"
    if b.get("incerto"):
        t += f"<br><span style='color:#a08868'><i>{html.escape(b['incerto'])}</i></span>"
    return t + "</td></tr>"


class AbaMapa(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._assin = None
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        raiz.setSpacing(10)

        # ---- esquerda: área atual
        esq = tema.Moldura()
        tema.lateral(esq, 335, 430)   # largura acompanha a janela (encolhe em telas pequenas)
        v = QVBoxLayout(esq)
        v.setContentsMargins(6, 6, 6, 6)
        v.addWidget(tema.Secao("Onde você está"))
        self.cb = QComboBox()
        self.cb.currentTextChanged.connect(self._trocar)
        v.addWidget(self.cb)
        self.lb_area = tema.Rotulo("", tema.OURO_CLARO, 15, versalete=True)
        self.lb_area.setWordWrap(True)
        v.addWidget(self.lb_area)
        self.lb_info = tema.Rotulo("", tema.BEGE, 10.5, versalete=False)
        self.lb_info.setWordWrap(True)
        self.lb_info.setTextFormat(Qt.RichText)
        v.addWidget(self.lb_info)
        v.addWidget(tema.Secao("Nesta área"))
        self.aqui = QTextBrowser()
        self.aqui.setOpenExternalLinks(False)
        self.aqui.setOpenLinks(False)
        self.aqui.anchorClicked.connect(self._clicou)
        v.addWidget(self.aqui, 3)
        v.addWidget(tema.Secao("Próximo bônus que falta"))
        self.prox = QTextBrowser()
        self.prox.setOpenLinks(False)
        self.prox.anchorClicked.connect(self._clicou)
        v.addWidget(self.prox, 2)
        self.ck = QCheckBox("Avisar por cima do jogo ao entrar numa área com bônus")
        self.ck.setChecked(bool(ctx.cfg.get("aviso_mapa", True)))
        self.ck.toggled.connect(self._ck)
        v.addWidget(self.ck)
        raiz.addWidget(esq)

        # ---- direita: checklist da campanha
        dir_ = tema.Moldura()
        v2 = QVBoxLayout(dir_)
        v2.setContentsMargins(6, 6, 6, 6)
        v2.addWidget(tema.Secao("Bônus permanentes da campanha"))
        self.lb_resumo = tema.Rotulo("", tema.BEGE, 10.5, versalete=False)
        self.lb_resumo.setWordWrap(True)
        self.lb_resumo.setTextFormat(Qt.RichText)
        v2.addWidget(self.lb_resumo)
        self.lista = QTextBrowser()
        self.lista.setOpenLinks(False)
        self.lista.anchorClicked.connect(self._clicou)
        v2.addWidget(self.lista, 1)
        rod = tema.Rotulo("O app marca como feito pelo que o jogo escreve no log quando você recebe o bônus. "
                          "Se ele errar, clique em FEITO ou FALTA para trocar. "
                          "Recompensas de áreas novas (Atos 5 e 6 da 1.0) são aprendidas sozinhas e aparecem no fim da lista.",
                          tema.APAGADO, 9.5, versalete=False)
        rod.setWordWrap(True)
        v2.addWidget(rod)
        raiz.addWidget(dir_, 1)

    def _clicou(self, url):
        u = url.toString()
        nome = self.ctx.personagem()
        if not u.startswith("bonus:") or not nome:
            return
        k = unquote(u[6:])
        i = next((i for i, b in enumerate(C.BONUS) if C.chave(b) == k), None)
        if i is None:
            return
        pego = i in self._feitos(nome)
        manual = self.ctx.perfil.setdefault("bonus_manual", {}).setdefault(nome, {})
        manual[k] = not pego
        self.ctx.salvar_perfil()
        self.atualizar(forcar=True)

    def _ck(self, v):
        self.ctx.cfg["aviso_mapa"] = bool(v)
        self.ctx.cfg.salvar()

    def _trocar(self, nome):
        if nome and nome != self.ctx.personagem():
            self.ctx.personagem_sel = nome
        self.atualizar(forcar=True)

    def _dados(self, nome):
        e = self.ctx.estado_log()
        if not e:
            return "", "", {}, []
        if nome == e.personagem:
            area, aid = e.area, e.area_id
        else:
            area, aid = (list(e.areas.get(nome) or []) + ["", ""])[:2]
        rec = e.recompensas.get(nome, [])
        return area, aid, self._feitos(nome), rec

    def _feitos(self, nome):
        """Pelo log, mais as provas de ascensão deduzidas dos pontos de ascensão pegos na árvore."""
        e = self.ctx.estado_log()
        feito = C.feitos(e.recompensas.get(nome, []) if e else [])
        a = self.ctx.arvore
        if a:
            n_asc = sum(1 for s in self.ctx.pegos_sids(nome) if a.nos[s].asc and a.nos[s].tipo != "asc_inicio")
            info = self.ctx.info_personagem(nome) or {}
            tem_asc = n_asc > 0 or (info.get("classe") or "") in C.ASCENSOES
            provas = [i for i, b in enumerate(C.BONUS) if b["tipo"] == "ascensao"]
            if tem_asc:
                feito.update({i: "ascensão" for i in provas[:2]})
            if n_asc > 2:
                feito.update({i: "ascensão" for i in provas[2:3]})
        # marcado à mão (o jogo em português da 1.0 nem sempre escreve a recompensa no log)
        manual = (self.ctx.perfil.get("bonus_manual") or {}).get(nome, {})
        for i, b in enumerate(C.BONUS):
            v = manual.get(C.chave(b))
            if v is True:
                feito[i] = "marcado"
            elif v is False:
                feito.pop(i, None)
        return feito

    def atualizar(self, forcar=False):
        e = self.ctx.estado_log()
        nomes = self.ctx.nomes()
        nome = self.ctx.personagem()
        area, aid, feito, rec = self._dados(nome)
        assin = (tuple(nomes), nome, area, aid, len(rec), len(C.aprendidas()))
        if assin == self._assin and not forcar:
            return
        self._assin = assin
        self.cb.blockSignals(True)
        if [self.cb.itemText(i) for i in range(self.cb.count())] != nomes:
            self.cb.clear()
            self.cb.addItems(nomes)
        if nome in nomes:
            self.cb.setCurrentText(nome)
        self.cb.blockSignals(False)

        ato = C.ato_de(aid)
        self.lb_area.setText(area or "Área desconhecida")
        pen = C.PENALIDADE.get(ato)
        partes = []
        if ato:
            partes.append(f"{C.NOME_ATO.get(ato, f'Ato {ato}')}")
        if e and nome == e.personagem and e.nivel_area:
            partes.append(f"nível da área {e.nivel_area}")
        if e and nome != e.personagem:
            partes.append(f"<span style='color:{tema.APAGADO}'>última área registrada (fora de jogo)</span>")
        txt = " · ".join(partes)
        if pen:
            txt += (f"<br><span style='color:#dc503c'>Penalidade de resistência elemental: {pen}%</span>"
                    f" <span style='color:{tema.APAGADO}'>(valores de antes da 1.0)</span>")
        self.lb_info.setText(txt)

        # nesta área
        aqui = C.da_area(area, aid)
        idx = {id(b): i for i, b in enumerate(C.BONUS)}
        linhas = [_item_html(b, idx[id(b)] in feito, destaque=True) for b in aqui]
        apr = C.aprendidas().get(aid or area)
        if apr:
            linhas += [f"<tr><td style='padding:3px 6px 6px 0; font-size:9pt; color:{tema.AZUL}'>VISTO</td><td>"
                       f"<b style='color:{tema.OURO_CLARO}'>{html.escape(r)}</b><br>"
                       f"<span style='color:{tema.APAGADO}'>Aprendido pelo seu log nesta área.</span></td></tr>"
                       for r in apr["recompensas"]]
        if linhas:
            self.aqui.setHtml(f"<table width='100%'>{''.join(linhas)}</table>")
        else:
            self.aqui.setHtml(f"<p style='color:{tema.APAGADO}'>Nada de permanente conhecido nesta área. "
                              "Se o jogo der algum bônus aqui, o app guarda e passa a avisar.</p>")

        # próximo que falta (do ato atual em diante)
        faltam = [(i, b) for i, b in enumerate(C.BONUS) if i not in feito and (not ato or b["ato"] >= ato)]
        if faltam:
            self.prox.setHtml("<table width='100%'>" + "".join(_item_html(b, False) for _, b in faltam[:3]) + "</table>")
        else:
            self.prox.setHtml(f"<p style='color:{tema.VERDE}'>Você já pegou tudo o que o app conhece daqui para frente.</p>")

        # checklist
        pontos = sum(2 for i in feito if C.BONUS[i]["tipo"] == "pontos")
        esp = sum(30 if "+30" in C.BONUS[i]["recompensa"] else 40 for i in feito if C.BONUS[i]["tipo"] == "espirito")
        self.lb_resumo.setText(f"<b>{html.escape(nome or 'Nenhum personagem')}</b>: "
                               f"<span style='color:{tema.OURO_CLARO}'>{pontos}</span> pontos de passiva por livros · "
                               f"<span style='color:#b48cf0'>+{esp}</span> de Espírito · "
                               f"{len(feito)} de {sum(1 for b in C.BONUS if b.get('marca'))} bônus rastreáveis"
                               f"<br><span style='color:{tema.APAGADO}'>{C.TOTAIS}</span>")
        h = []
        for a in sorted({b["ato"] for b in C.BONUS}):
            h.append(f"<h3 style='color:{tema.OURO_CLARO}; margin:10px 0 4px 0'>{C.NOME_ATO.get(a, f'Ato {a}')}"
                     + (f" <span style='color:#a0503c; font-size:9pt'>· resistências {C.PENALIDADE[a]}%</span>" if C.PENALIDADE.get(a) else "")
                     + "</h3><table width='100%'>")
            for i, b in enumerate(C.BONUS):
                if b["ato"] == a:
                    h.append(_item_html(b, i in feito, destaque=b in aqui))
            h.append("</table>")
        apr_todas = C.aprendidas()
        if apr_todas:
            h.append(f"<h3 style='color:{tema.OURO_CLARO}'>Aprendido pelo seu log</h3><table width='100%'>")
            for chave, ent in sorted(apr_todas.items(), key=lambda kv: (kv[1].get("ato") or 99, kv[1]["area"])):
                h.append(f"<tr><td width='56' style='color:{tema.AZUL}; font-size:9pt'>Ato {ent.get('ato') or '?'}</td><td>"
                         f"<span style='color:{tema.BEGE}'>{html.escape(ent['area'])}</span>: "
                         f"<b style='color:{tema.OURO_CLARO}'>{html.escape(' · '.join(ent['recompensas']))}</b></td></tr>")
            h.append("</table>")
        rolar = self.lista.verticalScrollBar().value()
        self.lista.setHtml("".join(h))
        self.lista.verticalScrollBar().setValue(rolar)

    def pendentes_aqui(self):
        """Bônus que o personagem atual ainda não pegou na área onde está (para o aviso no jogo)."""
        e = self.ctx.estado_log()
        if not e or not e.personagem:
            return e, []
        feito = self._feitos(e.personagem)
        out = [b for i, b in enumerate(C.BONUS) if i not in feito and C._casa(b, e.area, e.area_id)]
        apr = C.aprendidas().get(e.area_id or e.area)
        if apr:
            out += [{"recompensa": r, "fonte": "visto antes nesta área", "como": "", "tipo": "outro", "nomes": [e.area]}
                    for r in apr["recompensas"]]
        return e, out


class AvisoMapa(QWidget):
    """Faixa no topo da tela, por cima do jogo, que some sozinha. Não pega cliques."""

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.titulo, self.linhas = "", []
        self.t = QTimer(self, singleShot=True, timeout=self.hide)

    def mostrar(self, area, itens, ms=9000):
        self.titulo = area
        self.linhas = [(b["recompensa"], b.get("fonte", ""), COR_TIPO.get(b.get("tipo"), tema.BEGE),
                        bool(b.get("irreversivel"))) for b in itens[:4]]
        larg = 560
        alt = 58 + 40 * len(self.linhas)
        tela = QGuiApplication.primaryScreen().geometry()
        self.setGeometry(tela.x() + (tela.width() - larg) // 2, tela.y() + 70, larg, alt)
        self.show()
        self.raise_()
        self.update()
        self.t.start(ms)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, QColor(34, 26, 18, 240))
        g.setColorAt(1, QColor(14, 11, 8, 240))
        p.setBrush(g)
        p.setPen(QPen(QColor(tema.BRONZE), 1.5))
        p.drawRect(r)
        p.setPen(QPen(QColor(90, 70, 40), 1))
        p.drawRect(r.adjusted(4, 4, -4, -4))
        p.setFont(tema.fonte(10, versalete=True))
        p.setPen(QColor(tema.APAGADO))
        p.drawText(QRectF(18, 10, r.width() - 36, 18), Qt.AlignLeft, "Nesta área")
        p.setFont(tema.fonte(13, versalete=True))
        p.setPen(QColor(tema.OURO_CLARO))
        p.drawText(QRectF(18, 26, r.width() - 36, 24), Qt.AlignLeft, self.titulo)
        y = 56
        for rec, fonte, cor, irr in self.linhas:
            p.setPen(QColor(cor))
            p.setFont(tema.fonte(11.5, versalete=False, negrito=True))
            p.drawText(QRectF(18, y, r.width() - 36, 20), Qt.AlignLeft | Qt.TextSingleLine,
                       p.fontMetrics().elidedText(rec, Qt.ElideRight, int(r.width() - 36)))
            p.setPen(QColor("#dc503c" if irr else tema.APAGADO))
            p.setFont(tema.fonte(9.5, versalete=False))
            p.drawText(QRectF(18, y + 19, r.width() - 36, 16), Qt.AlignLeft,
                       ("Escolha permanente · " if irr else "") + fonte)
            y += 40
        p.end()
