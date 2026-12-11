"""Catálogo de builds para comparar com o caminho do jogador.

Lê a lista pública de guias do Maxroll e o planner de cada guia (a árvore), guarda em cache por 24 h
e compara com os pontos que o jogador pegou.
"""
import html
import os
import re
import time
from collections import Counter

import requests

from .base import PASTA_CACHE, gravar_json, ler_json, log

ARQ = os.path.join(PASTA_CACHE, "catalogo_builds.json")
LISTA = "https://maxroll.gg/poe2/build-guides"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ForjaDoExilio/1.1"}
VALIDADE = 24 * 3600
R_GUIA = re.compile(r'href="(?:https://maxroll\.gg)?(/poe2/build-guides/[a-z0-9-]+)"')
R_PERFIL = re.compile(r'data-poe2-profile="([a-z0-9]+)"')
R_TITULO = re.compile(r"<title>([^<]+)</title>")


def _titulo(t):
    t = html.unescape(t).split("|")[0]
    t = re.sub(r"\s+for Path of Exile 2.*$", "", t)
    t = re.sub(r"\s*-\s*Path of Exile 2\s*$", "", t)
    return re.sub(r"\s+Build Guide\s*$", "", t.strip()).strip()


def nos_da_build(build):
    """Todos os nós usados em qualquer fase da build (ids numéricos)."""
    nos = set()
    for p in build.get("perfis", []):
        for a in p.get("arvores", []):
            conj = set()
            for ac in a.get("acoes", []):
                for r in ac.get("remove", []):
                    conj.discard(r)
                conj.update(ac.get("add", []))
            nos |= conj
    return nos


def carregar():
    return ler_json(ARQ, {"guias": [], "atualizado": 0})


def precisa_atualizar():
    c = carregar()
    if not c["guias"] or time.time() - c.get("atualizado", 0) > VALIDADE:
        return True
    # árvore nova (patch, 1.0): os guias também mudam, então atualiza na hora
    try:
        from .arvore import PASTA as PASTA_ARVORE
        return os.path.getmtime(os.path.join(PASTA_ARVORE, "data.json")) > c.get("atualizado", 0)
    except OSError:
        return False


def classe_do_guia(g, arvore=None):
    """Classe base do guia: pela ascensão do planner ou, se não tiver, pelo título (ex.: "Dagger Shadow")."""
    if arvore and g.get("asc_id"):
        c = arvore.classe_da_asc(g["asc_id"])
        if c:
            return c
    if g.get("classe"):
        return g["classe"]
    nomes = [c["name"] for c in arvore.classes] if arvore else []
    asc = {an.lower(): cls for cls, an in (arvore.ascensoes.values() if arvore else []) if an}
    t = (g.get("titulo") or "").lower()
    for an, cls in asc.items():
        if an in t:
            return cls
    for n in nomes:
        if re.search(rf"\b{n.lower()}\b", t):
            return n
    return ""


def da_classe(catalogo, arvore, classe):
    """Guias da classe (os de nivelamento primeiro)."""
    gs = [g for g in catalogo.get("guias", []) if classe and classe_do_guia(g, arvore) == classe]
    return sorted(gs, key=lambda g: ("leveling" not in g.get("slug", ""), g.get("titulo", "")))


def atualizar(aviso=None, forcar=False):
    """Baixa a lista de guias e a árvore de cada um. Reaproveita guias que não mudaram de planner."""
    from .builds import importar_maxroll
    antigo = carregar()
    if not forcar and not precisa_atualizar():
        return antigo
    por_slug = {g["slug"]: g for g in antigo.get("guias", [])}
    r = requests.get(LISTA, headers=UA, timeout=25)
    r.raise_for_status()
    slugs = list(dict.fromkeys(R_GUIA.findall(r.text)))
    # 1ª passada: perfis citados em cada guia
    paginas = {}
    for i, slug in enumerate(slugs, 1):
        if aviso:
            aviso(f"Lendo guias de build ({i}/{len(slugs)})…")
        try:
            pg = requests.get("https://maxroll.gg" + slug, headers=UA, timeout=25)
            if pg.status_code == 200:
                paginas[slug] = (_titulo((R_TITULO.search(pg.text) or [None, slug])[1]),
                                 Counter(R_PERFIL.findall(pg.text)))
        except requests.RequestException as e:
            log("catalogo", slug, repr(e))
        time.sleep(0.2)
    # planners que aparecem em muitos guias são genéricos (leveling compartilhado)
    uso = Counter(pid for _, c in paginas.values() for pid in c)
    guias = []
    for i, (slug, (titulo, cont)) in enumerate(paginas.items(), 1):
        if aviso:
            aviso(f"Lendo árvores das builds ({i}/{len(paginas)})…")
        proprios = [(n, pid) for pid, n in cont.items() if uso[pid] < 3]
        pid = max(proprios)[1] if proprios else (cont.most_common(1)[0][0] if cont else None)
        if not pid:
            continue
        velho = por_slug.get(slug)
        if velho and velho.get("planner") == pid and velho.get("nos"):
            velho["titulo"] = titulo
            guias.append(velho)
            continue
        try:
            b = importar_maxroll(pid)
        except Exception as e:
            log("catalogo planner", slug, repr(e))
            continue
        guias.append({"slug": slug, "url": "https://maxroll.gg" + slug, "titulo": titulo, "planner": pid,
                      "planner_url": f"https://maxroll.gg/poe2/planner/{pid}", "asc_id": b.get("asc_id", ""),
                      "classe": b.get("classe", ""), "ascensao": b.get("ascensao", ""),
                      "nos": sorted(nos_da_build(b))})
        time.sleep(0.3)
    if not guias:
        return antigo
    dados = {"guias": guias, "atualizado": time.time(), "fonte": "Maxroll"}
    gravar_json(ARQ, dados)
    return dados


def parecidas(catalogo, arvore, pegos, no=None, asc_id=None, limite=8, classe=None):
    """Builds do catálogo ordenadas pelo quanto seguem o caminho do jogador.

    Retorna [(guia, cobertura 0-1, tem_o_no, mesma_ascensao)].
    """
    pegos = {s for s in pegos if s in arvore.nos and not arvore.nos[s].asc and arvore.nos[s].tipo != "classe"}
    saida = []
    for g in catalogo.get("guias", []):
        nos = set(g["nos"])
        tem = bool(no and no in nos)
        if no and not tem and arvore.nos.get(no) and arvore.nos[no].tipo in ("notavel", "keystone"):
            continue
        cob = len(pegos & nos) / len(pegos) if pegos else 0.0
        mesma = bool(asc_id and g.get("asc_id") == asc_id)
        sua = bool(classe and classe_do_guia(g, arvore) == classe)
        saida.append((g, cob, tem, mesma, sua))
    # a sua classe vem primeiro: guias de outra classe começam em outro canto da árvore
    saida.sort(key=lambda t: (t[2], t[4], t[1] + (0.15 if t[3] else 0)), reverse=True)
    saida = [t[:4] for t in saida]
    return saida[:limite]


def link_poe_ninja(liga, nome_passiva=None, ascensao=None):
    slug = re.sub(r"[^a-z0-9]", "", (liga or "standard").lower()) or "standard"
    from urllib.parse import urlencode
    q = {}
    if nome_passiva:
        q["keypassives"] = nome_passiva
    if ascensao:
        q["class"] = ascensao
    return f"https://poe.ninja/poe2/builds/{slug}" + (("?" + urlencode(q)) if q else "")
