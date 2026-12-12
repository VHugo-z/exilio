"""Árvore de passivas oficial do PoE 2 (exportada pela GGG no GitHub).

Baixa e atualiza sozinha: https://github.com/grindinggear/poe2-skilltree-export
"""
import json
import math
import os
import re
import time
from collections import deque

import requests

from .base import PASTA_CACHE, log

REPO = "grindinggear/poe2-skilltree-export"
RAW = f"https://raw.githubusercontent.com/{REPO}/{{ref}}/{{arq}}"
ARQUIVOS = ["data.json", "assets/skills.webp", "assets/skills.json", "assets/skills-disabled.webp",
            "assets/skills-disabled.json", "assets/frame.webp", "assets/frame.json"]
PASTA = os.path.join(PASTA_CACHE, "arvore")
UA = {"User-Agent": "ForjaDoExilio/1.1 (assistente pessoal de PoE2)"}

# Na 1.0 classes que dividem o início (Sombra/Monge, Guerreiro/Duelista...) veem alguns nós diferentes.
# A árvore publicada pela GGG ainda não traz isso; o Path of Building traz (montada com os arquivos do jogo).
POB_ARVORE = "https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/dev/src/TreeData/{v}/tree.lua"
ARQ_VARIANTES = os.path.join(PASTA, "variantes.json")
CLASSES_BASE = {"Warrior", "Duelist", "Mercenary", "Ranger", "Huntress", "Shadow", "Monk", "Sorceress", "Witch",
                "Druid", "Templar", "Marauder"}


def _lua_para_json(texto):
    s = texto[texto.index("{"):]
    s = re.sub(r'\[(\d+)\]=', r'"\1":', s)
    s = re.sub(r'\["([^"\n]*)"\]=', r'"\1":', s)
    s = re.sub(r'(?m)^(\s*)([A-Za-z_][A-Za-z0-9_]*)=', r'\1"\2":', s)
    s = re.sub(r',(\s*\})', r'\1', s)
    return json.loads(s)


def baixar_variantes(forcar=False):
    """{sid: {Classe: {name, icon, stats}}} dos nós que mudam por classe. Confere 1x a cada 12 h."""
    try:
        with open(ARQ_VARIANTES, encoding="utf-8") as f:
            atual = json.load(f)
    except (OSError, ValueError):
        atual = {}
    if atual and atual.get("ids") and not forcar and time.time() - atual.get("conferido", 0) < 12 * 3600:
        return atual.get("nos", {})
    try:
        r = requests.get(POB_ARVORE.format(v="1_0"), headers=UA, timeout=60)
        r.raise_for_status()
        nos = _lua_para_json(r.text).get("nodes", {})
        var, ids = {}, {}
        for sid, n in nos.items():
            if isinstance(n, dict) and n.get("stringId"):
                ids[n["stringId"]] = str(n.get("skill") or sid)
            if not isinstance(n, dict) or not n.get("options"):
                continue
            por_classe = {c: {"name": o.get("name", ""), "icon": o.get("icon", ""),
                              "stats": list((o.get("stats") or {}).values()) if isinstance(o.get("stats"), dict) else (o.get("stats") or [])}
                          for c, o in n["options"].items() if c in CLASSES_BASE and isinstance(o, dict)}
            if por_classe:
                var[sid] = por_classe
        if len(var) < 5:
            raise ValueError(f"só {len(var)} nós com variação")
        os.makedirs(PASTA, exist_ok=True)
        with open(ARQ_VARIANTES + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"conferido": time.time(), "nos": var, "ids": ids}, f, ensure_ascii=False)
        os.replace(ARQ_VARIANTES + ".tmp", ARQ_VARIANTES)
        log("arvore: variações por classe", len(var))
        return var
    except Exception as e:
        log("arvore: sem variações por classe", repr(e))
        return atual.get("nos", {})

def ids_texto():
    """Nome interno do nó ('spells18', usado nos arquivos .build do planejador do jogo) -> id numérico da árvore."""
    try:
        with open(ARQ_VARIANTES, encoding="utf-8") as f:
            ids = json.load(f).get("ids") or {}
    except (OSError, ValueError):
        ids = {}
    if not ids:
        baixar_variantes(forcar=True)
        try:
            with open(ARQ_VARIANTES, encoding="utf-8") as f:
                ids = json.load(f).get("ids") or {}
        except (OSError, ValueError):
            ids = {}
    return ids


# índice do jogo -> nome da classe (ordem de data.json["classes"])
NOME_CLASSE_PT = {"Witch": "Bruxa", "Ranger": "Patrulheira", "Warrior": "Guerreiro", "Sorceress": "Feiticeira",
                  "Huntress": "Caçadora", "Mercenary": "Mercenário", "Monk": "Monge", "Druid": "Druida",
                  "Duelist": "Duelista", "Shadow": "Sombra", "Marauder": "Marauder", "Templar": "Templar"}

MARCACAO = re.compile(r"\[(?:[^|\]]*\|)?([^\]]*)\]")


def limpar_texto(t):
    return MARCACAO.sub(r"\1", t or "")


def baixar_se_preciso(forcar=False, aviso=None):
    """Garante os arquivos da árvore no cache. Confere se há versão nova no máximo a cada 6 h."""
    os.makedirs(os.path.join(PASTA, "assets"), exist_ok=True)
    arq_ver = os.path.join(PASTA, "versao.json")
    ver = {}
    try:
        with open(arq_ver, encoding="utf-8") as f:
            ver = json.load(f)
    except (OSError, ValueError):
        pass
    falta = [a for a in ARQUIVOS if not os.path.isfile(os.path.join(PASTA, a))]
    if not falta and not forcar and time.time() - ver.get("conferido", 0) < 3600:
        return ver
    sha = ver.get("sha", "")
    try:
        r = requests.get(f"https://api.github.com/repos/{REPO}/commits/main", headers=UA, timeout=12)
        if r.status_code == 200:
            sha = r.json()["sha"]
    except requests.RequestException as e:
        log("arvore: sem acesso ao GitHub", e)
        if not falta:
            return ver
    if sha and sha == ver.get("sha") and not falta:
        ver["conferido"] = time.time()
        _gravar(arq_ver, ver)
        return ver
    ref = sha or "main"
    for a in ARQUIVOS:
        if aviso:
            aviso(f"Baixando árvore oficial: {a.split('/')[-1]}…")
        r = requests.get(RAW.format(ref=ref, arq=a), headers=UA, timeout=60)
        r.raise_for_status()
        destino = os.path.join(PASTA, a)
        with open(destino + ".tmp", "wb") as f:
            f.write(r.content)
        os.replace(destino + ".tmp", destino)
    ver = {"sha": sha, "conferido": time.time(), "baixado": time.strftime("%d/%m/%Y %H:%M")}
    _gravar(arq_ver, ver)
    log("arvore atualizada", sha[:8])
    return ver


def _gravar(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f)


class No:
    __slots__ = ("sid", "id", "nome", "icone", "stats", "x", "y", "grupo", "orbita", "tipo", "asc", "base",
                 "vizinhos", "classe_inicio", "flavour", "atributo")

    def __init__(self, sid, d):
        self.sid = sid
        self.id = d.get("id", "")
        self.nome = d.get("name") or ("(ainda não revelada)" if d.get("x") is not None else "")
        self.icone = d.get("icon", "")
        self.stats = [limpar_texto(s) for s in d.get("stats", [])]
        self.x, self.y = d.get("x", 0.0), d.get("y", 0.0)
        self.grupo, self.orbita = d.get("group"), d.get("orbit", 0)
        self.asc = d.get("ascendancyId")
        self.vizinhos = set()
        self.classe_inicio = d.get("classStartIndex")
        self.flavour = d.get("flavourText", "")
        self.base = (self.nome, self.icone, self.stats)
        self.atributo = bool(d.get("isGenericAttribute"))
        if d.get("isKeystone"):
            self.tipo = "keystone"
        elif d.get("isJewelSocket"):
            self.tipo = "joia"
        elif d.get("isAscendancyStart"):
            self.tipo = "asc_inicio"
        elif self.classe_inicio is not None:
            self.tipo = "classe"
        elif d.get("isMastery"):
            self.tipo = "maestria"
        elif d.get("isNotable"):
            self.tipo = "notavel"
        else:
            self.tipo = "normal"


class Arvore:
    def __init__(self):
        with open(os.path.join(PASTA, "data.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.bruto = d
        self.classes = d["classes"]
        self.grupos = {k: (g["x"], g["y"]) for k, g in d["groups"].items()}
        self.nos = {}
        for k, v in d["nodes"].items():
            if k == "root" or "x" not in v:
                continue
            self.nos[k] = No(k, v)
        self.por_id = {n.id: k for k, n in self.nos.items()}
        # variações por classe (da própria árvore, se um dia a GGG incluir; senão, as baixadas do Path of Building)
        self.variantes = {}
        for k, v in d["nodes"].items():
            if isinstance(v, dict) and isinstance(v.get("options"), dict):
                pc = {c: o for c, o in v["options"].items() if c in CLASSES_BASE}
                if pc:
                    self.variantes[k] = pc
        if not self.variantes:
            try:
                with open(ARQ_VARIANTES, encoding="utf-8") as f:
                    self.variantes = json.load(f).get("nos", {})
            except (OSError, ValueError):
                pass
        self.classe_var = None
        self.arestas = []
        # até a 0.5 as ligações vinham numa lista "edges"; na 1.0 cada nó traz as suas em "out"
        if d.get("edges"):
            pares = [(str(e["from"]), str(e["to"])) for e in d["edges"]]
        else:
            pares = [(k, str(o)) for k, v in d["nodes"].items() for o in v.get("out", [])]
        vistos = set()
        for a, b in pares:
            if (a, b) in vistos or (b, a) in vistos:
                continue
            vistos.add((a, b))
            if a not in self.nos or b not in self.nos:
                continue
            na, nb = self.nos[a], self.nos[b]
            if "maestria" in (na.tipo, nb.tipo):
                continue
            # não liga o início da classe com a ascensão na árvore principal
            if bool(na.asc) != bool(nb.asc):
                continue
            na.vizinhos.add(b)
            nb.vizinhos.add(a)
            self.arestas.append((a, b))
        self.ascensoes = {}   # "Sorceress3" -> ("Sorceress", "Disciple of Varashta")
        for c in self.classes:
            for i, a in enumerate(c.get("ascendancies", []), start=1):
                if a and a.get("id"):
                    self.ascensoes[a["id"]] = (c["name"], a.get("name") or "")
        self.inicio_classe = {}   # nome da classe -> sid do início
        for sid, n in self.nos.items():
            if n.classe_inicio is not None:
                for idx in n.classe_inicio:
                    if idx < len(self.classes):
                        self.inicio_classe[self.classes[idx]["name"]] = sid
        self._centros_asc = {}
        for sid, n in self.nos.items():
            if n.asc:
                self._centros_asc.setdefault(n.asc, []).append((n.x, n.y))
        self.centros_asc = {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v))
                            for k, v in self._centros_asc.items()}

    # ---------- identificação ----------
    def usar_classe(self, classe):
        """Mostra os nós como a classe do personagem vê no jogo. Devolve True se mudou algo."""
        classe = classe if classe in CLASSES_BASE else None
        if classe == self.classe_var:
            return False
        self.classe_var = classe
        for sid, pc in self.variantes.items():
            n = self.nos.get(sid)
            if not n:
                continue
            o = pc.get(classe) if classe else None
            if o:
                n.nome, n.icone, n.stats = o.get("name") or n.base[0], o.get("icon") or n.base[1], \
                    [limpar_texto(s) for s in o.get("stats", [])] or n.base[2]
            else:
                n.nome, n.icone, n.stats = n.base
        return True

    def textos_variantes(self):
        """Todas as linhas de efeito das variações (para a tradução)."""
        return [limpar_texto(s) for pc in self.variantes.values() for o in pc.values() for s in o.get("stats", [])]

    def sid_de(self, chave):
        """Aceita o número (skill) ou o id textual que o jogo escreve no log."""
        chave = str(chave)
        if chave in self.nos:
            return chave
        return self.por_id.get(chave)

    def asc_por_nome(self, nome):
        nome = (nome or "").lower()
        for aid, (cls, an) in self.ascensoes.items():
            if an and an.lower() == nome:
                return aid
        return None

    def classe_da_asc(self, aid):
        return self.ascensoes.get(aid, (None, None))[0]

    def classe_por_nome(self, nome):
        nome = (nome or "").lower()
        for c in self.classes:
            if c["name"].lower() == nome:
                return c["name"]
        aid = self.asc_por_nome(nome)
        return self.classe_da_asc(aid) if aid else None

    # ---------- caminhos ----------
    def caminho(self, origem, destino, bloquear_asc=True):
        """Menor caminho (BFS) de qualquer nó do conjunto `origem` até `destino`.
        Retorna a lista de nós a pegar (sem os que já estão em `origem`)."""
        origem = set(origem)
        if destino in origem:
            return []
        if not origem:
            return None
        asc_dest = self.nos[destino].asc
        fila = deque(origem)
        pai = {o: None for o in origem}
        while fila:
            atual = fila.popleft()
            for v in self.nos[atual].vizinhos:
                if v in pai:
                    continue
                nv = self.nos[v]
                if nv.asc != asc_dest and bloquear_asc and nv.asc:
                    continue
                if nv.tipo == "classe" and v not in origem:
                    continue   # não atravessa o início de outra classe
                pai[v] = atual
                if v == destino:
                    trajeto = [v]
                    while pai[trajeto[-1]] is not None and pai[trajeto[-1]] not in origem:
                        trajeto.append(pai[trajeto[-1]])
                    return list(reversed(trajeto))
                fila.append(v)
        return None

    def distancias(self, origem, limite=12):
        """Distância (em pontos) de cada nó alcançável a partir do conjunto `origem`."""
        dist = {o: 0 for o in origem}
        fila = deque(origem)
        while fila:
            a = fila.popleft()
            if dist[a] >= limite:
                continue
            for v in self.nos[a].vizinhos:
                if v not in dist and not self.nos[v].asc and self.nos[v].tipo != "classe":
                    dist[v] = dist[a] + 1
                    fila.append(v)
        return dist

    def buscar(self, termo):
        termo = termo.strip().lower()
        if len(termo) < 2:
            return set()
        achados = set()
        for sid, n in self.nos.items():
            if n.tipo == "maestria":
                continue
            if termo in n.nome.lower() or any(termo in s.lower() for s in n.stats):
                achados.add(sid)
        return achados

    def descrever(self, sid):
        n = self.nos[sid]
        return f"{n.nome}: " + "; ".join(n.stats) if n.stats else n.nome


def angulo(cx, cy, x, y):
    return math.degrees(math.atan2(-(y - cy), x - cx))
