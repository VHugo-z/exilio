"""Importa builds para seguir: planner do Maxroll, código do Path of Building ou links de sites de build."""
import base64
import hashlib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
import zlib

import requests

from . import gemas_db as GDB
from .base import PASTA_DADOS, gravar_json, ler_json, log

PASTA_BUILDS = os.path.join(PASTA_DADOS, "builds")
os.makedirs(PASTA_BUILDS, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 ForjaDoExilio/1.1"}

# sites que o Path of Building aceita, com o endereço do código cru
SITES_POB = [
    (r"maxroll\.gg/poe2/pob/([\w-]+)", "https://maxroll.gg/poe2/api/pob/{}"),
    (r"pob\.codes/b/([\w-]+)", "https://api.pob.codes/{}/raw"),
    (r"pobb\.in/([\w-]+)", "https://pobb.in/pob/{}"),
    (r"poe2?\.ninja/(?:poe2/)?pob/([\w-]+)", "https://poe.ninja/poe2/pob/raw/{}"),
    (r"poe2db\.tw/pob/([\w-]+)", "https://poe2db.tw/pob/{}/raw"),
    (r"pastebin\.com/(\w+)", "https://pastebin.com/raw/{}"),
]
R_MAXROLL = re.compile(r"maxroll\.gg/poe2/planner/([\w-]+)")
R_MOBALYTICS = re.compile(r"mobalytics\.gg/", re.I)
MAX_NOTAS_COLADAS = 15000

SLOT_PT = {"Weapon": "Arma principal", "Weapon 1": "Arma principal", "Offhand": "Arma secundária / Escudo",
           "Weapon 2": "Arma secundária / Escudo", "Weapon2": "Arma (troca)", "Weapon 1 Swap": "Arma (troca)",
           "Offhand2": "Secundária (troca)", "Weapon 2 Swap": "Secundária (troca)", "Helm": "Elmo",
           "Helmet": "Elmo", "BodyArmour": "Peito", "Body Armour": "Peito", "Gloves": "Luvas", "Boots": "Botas",
           "Belt": "Cinto", "Amulet": "Amuleto", "Ring": "Anel esquerdo", "Ring 1": "Anel esquerdo",
           "Ring2": "Anel direito", "Ring 2": "Anel direito", "Flask1": "Frasco de vida", "Flask 1": "Frasco de vida",
           "Flask2": "Frasco de mana", "Flask 2": "Frasco de mana", "Charm1": "Charm 1", "Charm2": "Charm 2",
           "Charm3": "Charm 3", "Charm 1": "Charm 1", "Charm 2": "Charm 2", "Charm 3": "Charm 3"}


def _nome_gema(meta):
    """'Metadata/Items/Gems/SupportGemFireInfusion' -> 'Fire Infusion'."""
    base = meta.rsplit("/", 1)[-1]
    tipo = "suporte" if base.startswith("SupportGem") else "skill"
    base = re.sub(r"^(SkillGem|SupportGem|Gem)", "", base)
    base = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", base)
    return base.strip(), tipo


def _texto_lexical(no):
    """Extrai o texto das notas do Maxroll (formato de editor rico)."""
    if isinstance(no, dict):
        tipo = no.get("type")
        if tipo in ("text", "embed"):          # embed = gema/habilidade com ícone no meio do texto
            return no.get("text", "")
        if tipo == "linebreak":
            return "\n"
        if tipo == "horizontalrule":
            return "\n"
        if tipo == "rotation":                 # rotação de habilidades: A → B → C
            d = no.get("data") or {}
            nomes = [((x.get("entity") or {}).get("name") or "") for x in (d.get("opener") or []) + (d.get("loop") or [])]
            nomes = [n for n in nomes if n]
            return ("Rotação: " + " → ".join(nomes) + "\n") if nomes else ""
        filhos = no.get("children") or (no.get("root") or {}).get("children") or []
        sep = "\n" if tipo in ("paragraph", "heading", "listitem", "root", "rotation-title", "rotation-description",
                                "collapsible-title", "quote") else ""
        aninhada = any(isinstance(f, dict) and f.get("type") == "list" for f in filhos)
        pre = "• " if tipo == "listitem" and not aninhada else ""
        if aninhada:
            sep = ""
        return pre + "".join(_texto_lexical(f) for f in filhos) + sep
    if isinstance(no, list):
        return "".join(_texto_lexical(f) for f in no)
    return ""


# ====================================================================== Maxroll
def importar_maxroll(pid):
    r = requests.get(f"https://planners.maxroll.gg/profiles/poe2/{pid}", headers=UA, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"O Maxroll respondeu {r.status_code} para esse planner.")
    bruto = r.json()
    dados = json.loads(bruto["data"])
    itens_db = dados.get("items", {})
    perfis = []
    for p in dados.get("profiles", []):
        if p.get("hidden"):
            continue
        arvores = []
        for v in (p.get("passives") or {}).get("variants", []):
            acoes = []
            for h in v.get("history", []):
                if isinstance(h, int):
                    acoes.append({"add": [str(h)], "remove": []})
                elif isinstance(h, dict):
                    acoes.append({"add": [str(x) for x in h.get("add", [])],
                                  "remove": [str(x) for x in h.get("remove", [])], "respec": True})
            arvores.append({"nome": v.get("name", ""), "acoes": acoes, "atributos": v.get("attributes", {}),
                            "ordenada": True})
        gemas = []
        for st in (p.get("skills") or {}).get("steps", []):
            grupos = []
            for sk in st.get("skills", []):
                g = [dict(zip(("nome", "tipo"), _nome_gema(x["id"])), nivel=x.get("level"), meta=x["id"])
                     for x in sk.get("gems", [])]
                if g:
                    grupos.append(g)
            gemas.append({"etapa": st.get("name", ""), "grupos": grupos})
        itens = []
        variantes = (p.get("equipment") or {}).get("variants", [])
        if variantes:
            for slot, iid in variantes[0].get("items", {}).items():
                it = itens_db.get(str(iid)) or {}
                if not it:
                    continue
                base = (it.get("base") or "").rsplit("/", 1)[-1]
                base = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", base)
                nome = it.get("name") or (it.get("unique") and f"Único ({it['unique']})") or ""
                stats = []
                for grupo, st in (it.get("stats") or {}).items():
                    for k, val in (st or {}).items():
                        stats.append(f"{k.replace('_', ' ')}: {val}")
                itens.append({"slot": SLOT_PT.get(slot, slot), "titulo": nome or base,
                              "raridade": it.get("rarity", ""), "base": base,
                              "texto": "\n".join([nome, base, f"Raridade: {it.get('rarity', '')}"] + stats[:14])})
        notas = _texto_lexical((p.get("widgetNotes") or {}).get("skills")).strip()
        perfis.append({"nome": p.get("name", ""), "nivel": p.get("level"), "arvores": arvores, "gemas": gemas,
                       "itens": itens, "notas": notas[:6000], "stats": {}})
    classe_asc = dados.get("profiles", [{}])[0].get("ascendancy", "")
    notas_gerais = _texto_lexical(dados.get("globalNotes")).strip()
    return {"nome": bruto.get("name", "Build do Maxroll"), "fonte": "Maxroll", "url": f"https://maxroll.gg/poe2/planner/{pid}",
            "asc_id": classe_asc, "classe": "", "ascensao": "", "perfis": perfis, "notas": notas_gerais[:6000],
            "notas_v": 2}


def renovar_notas(build):
    """Builds do Maxroll importadas antes da 1.3.8 perderam os nomes das gemas no meio das notas: busca de novo só as notas."""
    m = R_MAXROLL.search(build.get("url") or "")
    if not m:
        return build
    novo = importar_maxroll(m.group(1))
    por_nome = {p["nome"]: p.get("notas", "") for p in novo["perfis"]}
    for p in build.get("perfis", []):
        if p.get("nome") in por_nome:
            p["notas"] = por_nome[p["nome"]]
    build["notas"] = novo.get("notas", "")
    build["notas_v"] = 2
    gravar_json(os.path.join(PASTA_BUILDS, build["id"] + ".json"), build)
    return build


# ====================================================================== Path of Building
def decodificar_pob(codigo):
    codigo = codigo.strip().replace("-", "+").replace("_", "/")
    codigo += "=" * (-len(codigo) % 4)
    bruto = base64.b64decode(codigo)
    for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS, zlib.MAX_WBITS | 32):
        try:
            return zlib.decompress(bruto, wbits).decode("utf-8", "replace")
        except zlib.error:
            continue
    raise ValueError("Código do Path of Building inválido.")


def importar_pob_xml(xml_txt, url=""):
    raiz = ET.fromstring(xml_txt)
    b = raiz.find("Build")
    if b is None:
        raise ValueError("Esse código não tem uma build do Path of Building.")
    classe, asc = b.get("className", ""), b.get("ascendClassName", "")
    stats = {ps.get("stat"): ps.get("value") for ps in b.findall("PlayerStat")}
    arvores = []
    tree = raiz.find("Tree")
    for spec in (tree.findall("Spec") if tree is not None else []):
        nos = [n for n in (spec.get("nodes") or "").split(",") if n.strip()]
        arvores.append({"nome": spec.get("title") or f"Árvore {len(arvores) + 1}",
                        "acoes": [{"add": nos, "remove": []}], "ordenada": False})
    gemas = []
    skills = raiz.find("Skills")
    if skills is not None:
        conjuntos = skills.findall("SkillSet") or [skills]
        for cj in conjuntos:
            grupos = []
            for sk in cj.findall("Skill"):
                g = []
                for gm in sk.findall("Gem"):
                    nome = gm.get("nameSpec") or gm.get("skillId") or ""
                    sup = "Support" in (gm.get("gemId") or "") or "Support" in (gm.get("skillId") or "")
                    g.append({"nome": nome, "tipo": "suporte" if sup else "skill", "nivel": gm.get("level")})
                if g:
                    grupos.append(g)
            if grupos:
                gemas.append({"etapa": cj.get("title") or (f"Conjunto {cj.get('id')}" if cj.get("id") else "Gemas"), "grupos": grupos})
    itens = []
    items = raiz.find("Items")
    if items is not None:
        por_id = {i.get("id"): (i.text or "").strip() for i in items.findall("Item")}
        conj = items.find("ItemSet")
        slots = conj.findall("Slot") if conj is not None else items.findall("Slot")
        for s in slots:
            txt = por_id.get(s.get("itemId"))
            if not txt or s.get("itemId") == "0":
                continue
            linhas = [l.strip() for l in txt.splitlines() if l.strip()]
            titulo = linhas[1] if len(linhas) > 1 and linhas[0].lower().startswith("rarity") else (linhas[0] if linhas else "")
            itens.append({"slot": SLOT_PT.get(s.get("name"), s.get("name")), "titulo": titulo, "texto": txt,
                          "raridade": (linhas[0].split(":", 1)[1].strip().lower() if linhas and ":" in linhas[0] else "")})
    notas = (raiz.findtext("Notes") or "").strip()
    perfil = {"nome": "Build", "nivel": b.get("level"), "arvores": arvores, "gemas": gemas, "itens": itens,
              "notas": notas[:6000], "stats": stats}
    nome = f"{asc or classe} (Path of Building)"
    return {"nome": nome, "fonte": "Path of Building", "url": url, "asc_id": "", "classe": classe,
            "ascensao": asc, "perfis": [perfil], "notas": ""}


# ====================================================================== entrada única
def importar(texto):
    texto = texto.strip()
    if (m := R_MAXROLL.search(texto)):
        return importar_maxroll(m.group(1))
    for rx, url in SITES_POB:
        if (m := re.search(rx, texto)):
            r = requests.get(url.format(m.group(1)), headers=UA, timeout=20)
            if r.status_code != 200:
                raise RuntimeError(f"O site respondeu {r.status_code}.")
            corpo = r.text.strip()
            xml = corpo if corpo.startswith("<") else decodificar_pob(corpo)
            return importar_pob_xml(xml, texto)
    if R_MOBALYTICS.search(texto):
        raise ValueError("O Mobalytics não deixa o app abrir a página da build. Para importar:\n\n"
                         "1. No guia do Mobalytics, desça até \"Build Planner Export\" (logo abaixo do vídeo).\n"
                         "2. Em \"Path of Building Code\", clique em Copy Code.\n"
                         "3. Cole o código aqui e clique em Importar.\n\n"
                         "O código traz árvore, gemas e itens de cada etapa. O texto do guia não vem junto: "
                         "depois de importar, use \"colar as notas do autor\" na build.")
    if texto.startswith("<"):
        return importar_pob_xml(texto)
    if re.fullmatch(r"[\w+/=\-\s]{40,}", texto):
        return importar_pob_xml(decodificar_pob(re.sub(r"\s", "", texto)))
    raise ValueError("Não reconheci. Cole um link do planner do Maxroll, um link de PoB "
                     "(pobb.in, pob.codes, poe.ninja, poe2db) ou o código do Path of Building.")


def salvar(build):
    GDB.ajustar(build)
    build.setdefault("id", hashlib.md5((build.get("url") or json.dumps(build)[:2000]).encode()).hexdigest()[:10])
    build["importado"] = time.strftime("%d/%m/%Y %H:%M")
    gravar_json(os.path.join(PASTA_BUILDS, build["id"] + ".json"), build)
    return build


def definir_notas(build, texto):
    """Notas do autor coladas pelo usuário (guias cujo código não traz o texto, como os do Mobalytics)."""
    texto = (texto or "").strip()[:MAX_NOTAS_COLADAS]
    if texto:
        build["notas_autor"] = texto
    else:
        build.pop("notas_autor", None)
    gravar_json(os.path.join(PASTA_BUILDS, build["id"] + ".json"), build)
    return build


def listar():
    saida = []
    for f in sorted(os.listdir(PASTA_BUILDS)):
        if f.endswith(".json"):
            b = ler_json(os.path.join(PASTA_BUILDS, f), None)
            if b:
                saida.append(GDB.ajustar(b))
    return saida


def apagar(bid):
    try:
        os.remove(os.path.join(PASTA_BUILDS, bid + ".json"))
    except OSError:
        pass


# ====================================================================== progresso
def progresso(arvore, plano, pegos):
    """Compara o plano (ações em ordem) com os nós já pegos.

    Retorna dict com: alvo (set final), feitos, proximos (lista de (sid, motivo)),
    fora (pegos que não estão no plano), remover (pegos que o plano manda tirar).
    """
    alvo = set()
    for a in plano["acoes"]:
        for r in a.get("remove", []):
            alvo.discard(r)
        alvo.update(a.get("add", []))
    alvo = {s for s in alvo if s in arvore.nos}
    feitos = alvo & pegos
    proximos = []
    remover = []
    if plano.get("ordenada"):
        vistos = set()
        conj = set()
        for a in plano["acoes"]:
            if a.get("respec"):
                faltam_rem = [r for r in a["remove"] if r in pegos]
                faltam_add = [x for x in a["add"] if x not in pegos]
                if faltam_add or faltam_rem:
                    for r in faltam_rem:
                        if r not in remover:
                            remover.append(r)
                    for x in faltam_add:
                        if x in arvore.nos and x not in vistos:
                            proximos.append((x, "respec"))
                            vistos.add(x)
            else:
                for x in a["add"]:
                    if x not in pegos and x in alvo and x not in vistos and x in arvore.nos:
                        proximos.append((x, ""))
                        vistos.add(x)
            for r in a.get("remove", []):
                conj.discard(r)
            conj.update(a.get("add", []))
    else:
        # sem ordem: vai pegando o que está mais perto do que já foi pego
        base = set(pegos) & set(arvore.nos)
        faltam = alvo - base
        while faltam and len(proximos) < 40:
            dist = arvore.distancias(base, limite=40)
            cands = [f for f in faltam if f in dist]
            if not cands:
                break
            prox = min(cands, key=lambda f: (dist[f], arvore.nos[f].tipo != "notavel"))
            proximos.append((prox, ""))
            base.add(prox)
            faltam.discard(prox)
    fora = {p for p in pegos if p not in alvo and p in arvore.nos and not arvore.nos[p].asc}
    return {"alvo": alvo, "feitos": feitos, "proximos": proximos, "fora": fora, "remover": remover}
