"""Aba Gemas: a ordem certinha de gemas da build seguida (favorita ou do personagem), etapa por etapa,
com a etapa atual marcada pelo nível do personagem e o que muda de uma etapa para a outra."""
import html
import re

from urllib.parse import quote, unquote

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QTextBrowser, QVBoxLayout, QWidget

from . import gemas_db as GDB
from . import imagens as IMG
from . import tema

COR_SKILL = "#e8c97a"
COR_SUP = "#8fb0d8"
NIVEL_ATO = {1: 1, 2: 16, 3: 33, 4: 46, 5: 54, 6: 60}
NIVEL_PERFIL = {"mapping": 65, "maps": 65, "atlas": 65, "endgame": 75, "end game": 75, "late": 85}


def nome_gema(n):
    """'Martial Tempo Two' -> 'Martial Tempo (2ª cópia)'."""
    for fim, txt in ((" Two", " (2ª cópia)"), (" Three", " (3ª cópia)")):
        if n.endswith(fim):
            return n[: -len(fim)] + txt
    return n


def nivel_da_etapa(etapa, perfil, anterior):
    """Nível mínimo de uma etapa, pelo nome dela ('Level 6-14', 'Act 2', 'Ice Shot Swap Level 31').
    Nunca volta para trás: as etapas vêm em ordem."""
    return max(anterior, _nivel(etapa.lower(), (perfil or "").lower(), anterior))


def _nivel(t, perfil, anterior):
    if (m := re.search(r"(?:level|lvl|lv|nível|nivel)\s*(\d+)", t)):
        return int(m.group(1))
    if (m := re.search(r"(?:act|ato)\s*(\d+)", t)):
        return NIVEL_ATO.get(int(m.group(1)), anterior)
    if "interlude" in t or "interlúdio" in t:
        return 54
    if "campaign" in t or "campanha" in t:
        return anterior
    if (m := re.search(r"\b(\d+)\s*[-–]\s*\d+\b", t)):
        return int(m.group(1))
    for chave, nv in NIVEL_PERFIL.items():
        if chave in t:
            return nv
    for chave, nv in NIVEL_PERFIL.items():
        if chave in perfil:
            return nv
    return anterior


def etapas(build):
    """Todas as etapas de gemas da build, em ordem: [{perfil, etapa, nivel, grupos}]."""
    out, nv = [], 1
    for p in build.get("perfis", []):
        for g in p.get("gemas", []):
            if not g.get("grupos"):
                continue
            nv = nivel_da_etapa(g["etapa"], p.get("nome", ""), nv)
            out.append({"perfil": p.get("nome", ""), "etapa": g["etapa"] or p.get("nome", ""), "nivel": nv,
                        "grupos": g["grupos"]})
    return out


VERDE_TEM = "#6fc46f"
VERMELHO_FALTA = "#c4524a"
CSS_LINKS = "a { text-decoration: none; }"


def chave(nome, skill=None):
    """Cada suporte é uma gema própria em cada habilidade: Brutality em Viper Strike e Brutality em Shrapnel Trap
    são duas gemas. A habilidade principal é marcada pelo nome."""
    return f"{skill} > {nome}" if skill else nome


UNCUT = {"espirito": "Uncut Spirit Gem", "suporte": "Uncut Support Gem", "skill": "Uncut Skill Gem"}


def _tier(gm):
    """'tier 4 · Uncut Spirit Gem nível 4+': de qual gema sem lapidação ela sai."""
    if not gm.get("tier"):
        return ""
    ent = GDB.achar(gm.get("meta") or gm.get("nome")) or {}
    u = ent.get("uncut")
    if u == "espirito":
        txt = f"tier {gm['tier']} · Uncut Spirit Gem nível {gm['tier']}+"
        cor = "#8fb8d8"
    else:
        txt = f"tier {gm['tier']}"
        cor = tema.APAGADO
    dica = f"Sai de uma {UNCUT.get(u, 'Uncut Gem')} de nível {gm['tier']} ou mais" if u else ""
    return f" <span style='color:{cor}; font-size:8.5pt' title='{dica}'>{txt}</span>"

def _status(k, tem):
    """Bolinha clicável: verde = você já tem a gema, vermelha = ainda falta."""
    cor = VERDE_TEM if tem else VERMELHO_FALTA
    return f"<a href='gema:{quote(k)}'><span style='color:{cor}'>●</span></a> "


IMG_FALTANDO = set()   # imagens de gemas pedidas e ainda não baixadas


def _img_gema(nome):
    atual = nome_gema(nome)
    url = IMG.url_item(base=atual) or IMG.url_item(base=nome)
    if not url:
        return ""
    tag = IMG.html_img(url, 20)
    if not tag:
        IMG_FALTANDO.add(url)
    return tag + " " if tag else ""


def _nome_link(nome, cor, negrito=False, riscado=False, k=None):
    t = _img_gema(nome) + html.escape(nome_gema(nome))
    if negrito:
        t = f"<b>{t}</b>"
    if riscado:
        t = f"<s>{t}</s>"
    return f"<a href='gema:{quote(k or nome)}'><span style='color:{cor}'>{t}</span></a>"


def _chave(grupo):
    return grupo[0]["nome"] if grupo else ""


class AbaGemas(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        raiz.setSpacing(10)

        esq = tema.Moldura()
        tema.lateral(esq, 296, 380)   # largura acompanha a janela (encolhe em telas pequenas)
        v = QVBoxLayout(esq)
        v.setContentsMargins(6, 6, 6, 6)
        v.addWidget(tema.Secao("Ordem para pegar"))
        self.lb_build = tema.Rotulo("", tema.BEGE, 10.5, versalete=False)
        self.lb_build.setWordWrap(True)
        self.lb_build.setTextFormat(Qt.RichText)
        v.addWidget(self.lb_build)
        self.ordem = QTextBrowser()
        self.ordem.setOpenLinks(False)
        self.ordem.document().setDefaultStyleSheet(CSS_LINKS)
        self.ordem.anchorClicked.connect(self._clicou)
        v.addWidget(self.ordem, 1)
        self._t_img = QTimer(self, singleShot=True, interval=400, timeout=lambda: self.isVisible() and self.atualizar(rolar=False))
        IMG.carregador().pronto.connect(self._imagem_pronta)
        raiz.addWidget(esq)

        dir_ = tema.Moldura()
        v2 = QVBoxLayout(dir_)
        v2.setContentsMargins(6, 6, 6, 6)
        v2.addWidget(tema.Secao("Montagem por etapa"))
        self.lb_dica = tema.Rotulo(
            "Cada linha é uma habilidade: a gema principal em dourado e, depois da seta, as gemas de suporte que vão "
            "nela. Em verde o que entra de novo naquela etapa; riscado o que sai. Bolinha verde: você já tem a gema; "
            "vermelha: ainda falta. Clique na gema para marcar ou desmarcar (o jogo não avisa o app quando você equipa "
            "uma gema). O tier diz o nível mínimo da gema sem lapidação (Uncut Gem) que cria a gema; gemas de "
            "espírito só saem da Uncut Spirit Gem.", tema.APAGADO, 9.5, versalete=False)
        self.lb_dica.setWordWrap(True)
        v2.addWidget(self.lb_dica)
        self.etapas = QTextBrowser()
        self.etapas.setOpenLinks(False)
        self.etapas.document().setDefaultStyleSheet(CSS_LINKS)
        self.etapas.anchorClicked.connect(self._clicou)
        v2.addWidget(self.etapas, 1)
        raiz.addWidget(dir_, 1)

    def showEvent(self, e):
        super().showEvent(e)
        self.atualizar()

    # ---------- gemas que o personagem já tem (marcadas à mão) ----------
    def _tenho(self):
        return set((self.ctx.perfil.get("gemas_tenho") or {}).get(self.ctx.personagem() or "", []))

    def _clicou(self, url):
        u = url.toString()
        nome = self.ctx.personagem()
        if not nome:
            return
        todas = self.ctx.perfil.setdefault("gemas_tenho", {})
        tenho = set(todas.get(nome, []))
        if u.startswith("gema:"):
            g = unquote(u[5:])
            tenho ^= {g}
        elif u.startswith("etapa:"):
            gs = set(unquote(u[6:]).split("\x1f"))
            tenho = tenho - gs if gs <= tenho else tenho | gs
        else:
            return
        todas[nome] = sorted(tenho)
        self.ctx.salvar_perfil()
        barras = (self.ordem.verticalScrollBar().value(), self.etapas.verticalScrollBar().value())
        self.atualizar(rolar=False)
        self.ordem.verticalScrollBar().setValue(barras[0])
        self.etapas.verticalScrollBar().setValue(barras[1])

    def _imagem_pronta(self, url):
        if url in IMG_FALTANDO:
            IMG_FALTANDO.discard(url)
            self._t_img.start()

    def atualizar(self, rolar=True):
        nome = self.ctx.personagem()
        ent, tipo = self.ctx.escolha_build(nome)
        if not ent:
            self.lb_build.setText(f"<span style='color:{tema.APAGADO}'>Nenhuma build seguida. Importe um guia na aba "
                                  "Builds e marque como favorita (estrela) ou siga com este personagem.</span>")
            self.ordem.setHtml("")
            self.etapas.setHtml("")
            return
        b = self.ctx.builds()[ent["id"]]
        lista = etapas(b)
        info = self.ctx.info_personagem(nome) if nome else {}
        nivel = int(info.get("nivel") or 0)
        atual = max([i for i, et in enumerate(lista) if et["nivel"] <= max(nivel, 1)], default=0)
        self.lb_build.setText(
            f"<span style='color:{tema.AZUL}'>{'Favorita' if tipo == 'favorita' else 'Seguindo'}:</span> "
            f"<b>{html.escape(b['nome'])}</b><br>{html.escape(nome or 'Sem personagem')} · nível "
            f"<span style='color:{tema.OURO_CLARO}'>{nivel or '?'}</span>"
            + (f" · etapa atual: <b style='color:{tema.VERDE}'>{html.escape(lista[atual]['etapa'])}</b>" if lista else ""))
        if not lista:
            self.ordem.setHtml(f"<p style='color:{tema.APAGADO}'>Esta build não traz gemas. Os planners do Maxroll e os "
                               "códigos do Path of Building com gemas trazem.</p>")
            self.etapas.setHtml("")
            return
        tenho = self._tenho()
        da_etapa = {chave(gm["nome"], g[0]["nome"] if j else None)
                    for g in lista[atual]["grupos"] for j, gm in enumerate(g)}
        falta = len(da_etapa - tenho)
        self.lb_build.setText(self.lb_build.text() + "<br>" + (
            f"<span style='color:{VERDE_TEM}'>Você tem todas as gemas desta etapa.</span>" if not falta else
            f"Gemas desta etapa: <span style='color:{VERDE_TEM}'>{len(da_etapa) - falta} tem</span>, "
            f"<span style='color:{VERMELHO_FALTA}'>{falta} falta(m)</span>"))
        self._ordem(lista, atual, tenho, rolar)
        self._etapas(lista, atual, tenho, rolar)

    # ---------- coluna da esquerda: primeira vez que cada gema aparece ----------
    def _ordem(self, lista, atual, tenho, rolar=True):
        vistos, linhas, n = set(), [], 0
        for i, et in enumerate(lista):
            novas = []
            for g in et["grupos"]:
                for j, gm in enumerate(g):
                    k = chave(gm["nome"], g[0]["nome"] if j else None)
                    if k in vistos:
                        continue
                    vistos.add(k)
                    novas.append((gm, g[0]["nome"] if j else None))
            if not novas:
                continue
            if i < atual:
                estado, cor_et = "já deveria ter", tema.APAGADO
            elif i == atual:
                estado, cor_et = "agora", tema.VERDE
            else:
                estado, cor_et = f"a partir do nível {et['nivel']}", tema.BEGE
            ancora = "<a name='aqui'></a>" if i == atual else ""
            nomes = [chave(gm["nome"], em) for gm, em in novas]
            todas = all(x in tenho for x in nomes)
            marcar = (f" <a href='etapa:{quote(chr(31).join(nomes))}'><span style='color:{tema.APAGADO}; font-size:8.5pt'>"
                      f"({'desmarcar todas' if todas else 'tenho todas'})</span></a>")
            linhas.append(f"{ancora}<div style='margin:8px 0 3px 0; color:{cor_et}'><b>{html.escape(et['etapa'])}</b>"
                          f" <span style='font-size:9pt'>· {estado}</span>{marcar}</div>")
            for gm, em in novas:
                n += 1
                sup = gm.get("tipo") == "suporte"
                cor = COR_SUP if sup else COR_SKILL
                k = chave(gm["nome"], em)
                tem = k in tenho
                txt = (f"<span style='color:{tema.APAGADO}'>{n:>2}.</span> {_status(k, tem)}"
                       + _nome_link(gm["nome"], tema.APAGADO if tem else cor, k=k)
                       + _tier(gm))
                if sup:
                    txt += f" <span style='color:{tema.APAGADO}; font-size:9pt'>suporte{(' em ' + html.escape(nome_gema(em))) if em else ''}</span>"
                linhas.append(f"<div style='margin-left:6px'>{txt}</div>")
        self.ordem.setHtml("".join(linhas))
        if rolar:
            self.ordem.scrollToAnchor("aqui")

    # ---------- coluna da direita: montagem completa e o que muda ----------
    def _etapas(self, lista, atual, tenho, rolar=True):
        h, ant = [], {}
        for i, et in enumerate(lista):
            grupos = {_chave(g): [x["nome"] for x in g[1:]] for g in et["grupos"]}
            if i == atual:
                cab = f"<a name='aqui'></a><span style='color:{tema.VERDE}'>VOCÊ ESTÁ AQUI</span> · "
                fundo = "background-color:#2a2416;"
            elif i < atual:
                cab, fundo = f"<span style='color:{tema.APAGADO}'>feito</span> · ", ""
            else:
                cab, fundo = f"<span style='color:{tema.APAGADO}'>nível {et['nivel']}+</span> · ", ""
            perfil = f" <span style='color:{tema.APAGADO}; font-size:9pt'>({html.escape(et['perfil'])})</span>" if et["perfil"] else ""
            h.append(f"<table width='100%' cellpadding='6' style='{fundo} margin-bottom:6px'><tr><td>"
                     f"<div style='font-size:9.5pt'>{cab}<b style='color:{tema.OURO_CLARO}; font-size:12pt'>"
                     f"{html.escape(et['etapa'])}</b>{perfil}</div>")
            for skill, sups in grupos.items():
                nova = i > 0 and skill not in ant
                cor = tema.VERDE if nova else COR_SKILL
                partes = []
                for s in sups:
                    novo_sup = i > 0 and (skill not in ant or s not in ant[skill])
                    k = chave(s, skill)
                    partes.append(_status(k, k in tenho) + _nome_link(s, tema.VERDE if novo_sup else COR_SUP, k=k))
                saem = [s for s in ant.get(skill, []) if s not in sups]
                partes += [f"<s style='color:#a0503c'>{html.escape(nome_gema(s))}</s>" for s in saem]
                h.append(f"<div style='margin:3px 0'>{_status(skill, skill in tenho)}{_nome_link(skill, cor, negrito=True)}"
                         + (f" <span style='color:{tema.APAGADO}'>→</span> " + ", ".join(partes) if partes else "")
                         + (f" <span style='color:{tema.VERDE}; font-size:9pt'>nova</span>" if nova else "") + "</div>")
            saiu = [s for s in ant if s not in grupos]
            if i > 0 and saiu:
                h.append(f"<div style='margin-top:4px; color:#a0503c; font-size:9.5pt'>Sai: "
                         + ", ".join(f"<s>{html.escape(nome_gema(s))}</s>" for s in saiu) + "</div>")
            h.append("</td></tr></table>")
            ant = grupos
        self.etapas.setHtml("".join(h))
        if rolar:
            self.etapas.scrollToAnchor("aqui")
