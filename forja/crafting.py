"""Dados e regras do simulador de crafting.

Fonte: RePoE (repoe-fork.github.io/poe2), que exporta direto dos arquivos do jogo as bases de item,
os modificadores (prefixos e sufixos), o nível mínimo do item para cada tier e o peso de sorteio.
O app baixa uma vez, guarda um resumo em dados/cache/crafting.json e confere 1x por dia se saiu versão nova.

As moedas seguem as regras conhecidas do PoE 2 (simulação: o jogo pode ter exceções que não estão aqui).

Pesos: os arquivos do jogo só dizem se um modificador PODE vir (peso 0 ou 1); os pesos reais ficam no servidor.
Por isso o app considera cada tipo de modificador (grupo) igualmente provável, e os tiers dentro dele também.
"""
import json
import os
import random
import re
import time

import requests

from .base import PASTA_CACHE, log

FONTE = "https://repoe-fork.github.io/poe2/"
ARQ = os.path.join(PASTA_CACHE, "crafting.json")
CONFERIR_SEG = 24 * 3600
UA = {"User-Agent": "Exilio (assistente pessoal de PoE2)"}

# classe do jogo -> (nome em português, espaço de equipamento usado nas dicas da build)
CLASSES = [
    ("Helmets", "Elmo", "Elmo"),
    ("Body Armours", "Peito", "Peito"),
    ("Gloves", "Luvas", "Luvas"),
    ("Boots", "Botas", "Botas"),
    ("Belts", "Cinto", "Cinto"),
    ("Amulets", "Amuleto", "Amuleto"),
    ("Rings", "Anel", "Anel esquerdo"),
    ("Shields", "Escudo", "Arma secundária / Escudo"),
    ("Bucklers", "Broquel", "Arma secundária / Escudo"),
    ("Foci", "Foco", "Arma secundária / Escudo"),
    ("Quivers", "Aljava", "Arma secundária / Escudo"),
    ("Bows", "Arco", "Arma principal"),
    ("Crossbows", "Besta", "Arma principal"),
    ("Quarterstaves", "Bordão", "Arma principal"),
    ("Spears", "Lança", "Arma principal"),
    ("Wands", "Varinha", "Arma principal"),
    ("Staves", "Cajado", "Arma principal"),
    ("Sceptres", "Cetro", "Arma principal"),
    ("One Hand Maces", "Maça de uma mão", "Arma principal"),
    ("Two Hand Maces", "Maça de duas mãos", "Arma principal"),
    ("One Hand Swords", "Espada de uma mão", "Arma principal"),
    ("Two Hand Swords", "Espada de duas mãos", "Arma principal"),
    ("One Hand Axes", "Machado de uma mão", "Arma principal"),
    ("Two Hand Axes", "Machado de duas mãos", "Arma principal"),
    ("Daggers", "Adaga", "Arma principal"),
    ("Claws", "Garra", "Arma principal"),
    ("Flails", "Mangual", "Arma principal"),
    ("Talismans", "Talismã", "Arma principal"),
    ("Jewels", "Joia", "Joia 1"),
    ("Life Flasks", "Frasco de vida", "Frasco de vida"),
    ("Mana Flasks", "Frasco de mana", "Frasco de mana"),
    ("Charms", "Charm", "Charm 1"),
]
NOME_CLASSE = {c: n for c, n, _ in CLASSES}
SLOT_CLASSE = {c: s for c, _, s in CLASSES}

# moedas: (id, nome, explicação). Nível mínimo do modificador nas versões Maior/Perfeita.
MOEDAS = [
    ("transmutar", "Transmutação", "Normal vira mágico com 1 modificador."),
    ("aumentar", "Aumento", "Mágico com 1 modificador ganha mais 1."),
    ("regal", "Régio", "Mágico vira raro e ganha mais 1 modificador."),
    ("alquimia", "Alquimia", "Normal vira raro com 4 modificadores."),
    ("exaltar", "Exaltado", "Raro ganha mais 1 modificador (até 6)."),
    ("caos", "Caos", "Raro: tira 1 modificador ao acaso e coloca outro."),
    ("anular", "Anulação", "Tira 1 modificador ao acaso."),
    ("divino", "Divino", "Sorteia de novo os valores dos modificadores."),
]
NIVEL_MOEDA = {  # versão -> nível mínimo do modificador sorteado
    "transmutar": {"maior": 55, "perfeita": 70}, "aumentar": {"maior": 55, "perfeita": 70},
    "regal": {"maior": 35, "perfeita": 50}, "exaltar": {"maior": 35, "perfeita": 50},
    "caos": {"maior": 35, "perfeita": 50},
}
LIMITE = {"normal": (0, 0), "magico": (1, 1), "raro": (3, 3)}


# ---------------------------------------------------------------- download e resumo
def _ler():
    try:
        with open(ARQ, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def versao_online():
    r = requests.head(FONTE + "mods_by_base.min.json", headers=UA, timeout=20)
    r.raise_for_status()
    return r.headers.get("last-modified", "")


def precisa_atualizar():
    d = _ler()
    if not d:
        return True
    return time.time() - d.get("conferido", 0) > CONFERIR_SEG


def atualizar(aviso=None, forcar=False):
    """Baixa os dados do RePoE se mudaram e grava o resumo. Devolve True se gravou dados novos."""
    d = _ler() or {}
    try:
        ver = versao_online()
    except requests.RequestException as e:
        log("crafting: sem conexão", repr(e))
        if d:
            return False
        raise
    if d and d.get("versao") == ver and not forcar:
        d["conferido"] = time.time()
        _gravar(d)
        return False
    baixados = {}
    for nome in ("mods", "base_items", "mods_by_base"):
        if aviso:
            aviso(f"Baixando dados de crafting ({nome})...")
        r = requests.get(FONTE + nome + ".min.json", headers=UA, timeout=180)
        r.raise_for_status()
        baixados[nome] = r.json()
    if aviso:
        aviso("Organizando os modificadores...")
    novo = _resumir(baixados["mods"], baixados["base_items"], baixados["mods_by_base"])
    novo.update(versao=ver, conferido=time.time())
    _gravar(novo)
    return True


def _gravar(d):
    os.makedirs(PASTA_CACHE, exist_ok=True)
    with open(ARQ + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(ARQ + ".tmp", ARQ)


def _resumir(mods, bases, por_base):
    classes = set(NOME_CLASSE)
    out_bases, out_ts, usados = {}, {}, set()
    for classe in classes:
        for ts, v in (por_base.get(classe) or {}).items():
            if "not_for_sale" in ts.split(","):
                continue
            pre = {g: sorted(t.items(), key=lambda x: x[1]) for g, t in (v.get("mods", {}).get("prefix") or {}).items()}
            suf = {g: sorted(t.items(), key=lambda x: x[1]) for g, t in (v.get("mods", {}).get("suffix") or {}).items()}
            if not pre and not suf:
                continue
            chave = classe + "|" + ts
            out_ts[chave] = {"prefix": pre, "suffix": suf}
            for t in list(pre.values()) + list(suf.values()):
                usados.update(m for m, _ in t)
            for bid in v.get("bases", []):
                b = bases.get(bid) or {}
                if b.get("release_state") != "released" or not b.get("name"):
                    continue
                impl = [mods[i]["text"] for i in b.get("implicits", []) if i in mods and mods[i].get("text")]
                props = b.get("properties") or {}
                out_bases[bid] = {"nome": b["name"], "classe": classe, "nivel": b.get("drop_level", 1),
                                  "tags": b.get("tags", []), "ts": chave, "impl": impl,
                                  "req": b.get("requirements") or {},
                                  "def": {k: v2.get("max") for k, v2 in props.items()
                                          if isinstance(v2, dict) and k in ("armour", "evasion", "energy_shield")}}
    out_mods = {}
    for mid in usados:
        m = mods.get(mid)
        if not m:
            continue
        out_mods[mid] = {"nome": m.get("name", ""), "texto": m.get("text", ""), "grupos": m.get("groups", []),
                         "nivel": m.get("required_level", 1),
                         "pesos": [[w["tag"], w["weight"]] for w in m.get("spawn_weights", [])],
                         "stats": [[s.get("min", 0), s.get("max", 0)] for s in m.get("stats", [])],
                         "tags": m.get("implicit_tags", [])}
    return {"bases": out_bases, "ts": out_ts, "mods": out_mods}


# ---------------------------------------------------------------- consultas
class Dados:
    def __init__(self, d):
        self.bases = d.get("bases", {})
        self.ts = d.get("ts", {})
        self.mods = d.get("mods", {})
        self.versao = d.get("versao", "")

    @classmethod
    def carregar(cls):
        d = _ler()
        return cls(d) if d and d.get("bases") else None

    def bases_da_classe(self, classe):
        lst = [(bid, b) for bid, b in self.bases.items() if b["classe"] == classe]
        return sorted(lst, key=lambda x: (x[1]["nivel"], x[1]["nome"]))

    def peso(self, mid, base):
        """Peso de sorteio do modificador nesta base: vale a primeira tag da lista que a base tem."""
        tags = set(base["tags"])
        for tag, w in self.mods[mid]["pesos"]:
            if tag in tags:
                return w
        return 0

    def tiers(self, base, tipo):
        """{grupo: [(mid, nível do item exigido, tier)]} com T1 = o melhor (maior nível)."""
        res = {}
        for g, lst in self.ts[base["ts"]][tipo].items():
            ok = [(m, n) for m, n in lst if m in self.mods]
            total = len(ok)
            res[g] = [(m, n, total - i) for i, (m, n) in enumerate(ok)]
        return res

    def candidatos(self, item, tipo=None, nivel_min=0, sem=None):
        """Modificadores que podem vir agora: respeita nível do item, espaços livres e grupos já usados."""
        base = self.bases[item.base]
        ocupados = set()
        for m in item.mods:
            if sem is not None and m is sem:
                continue
            ocupados.update(self.mods[m["id"]]["grupos"])
        livres = item.espacos_livres(self, sem)
        res = []
        for t in ("prefix", "suffix"):
            if (tipo and t != tipo) or livres[t] <= 0:
                continue
            for g, lst in self.ts[base["ts"]][t].items():
                ok = []
                for mid, nivel_req in lst:
                    md = self.mods.get(mid)
                    if not md or nivel_req > item.ilvl or md["nivel"] < nivel_min:
                        continue
                    if ocupados & set(md["grupos"]):
                        continue
                    if self.peso(mid, base) > 0:
                        ok.append(mid)
                # cada grupo vale 1 no sorteio, dividido entre os tiers possíveis (ver nota no topo)
                res.extend((mid, t, 1.0 / len(ok)) for mid in ok)
        return res


R_FAIXA = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)")


def rolar(md):
    """Valores sorteados para cada faixa do texto (inteiros, como no jogo)."""
    vals = []
    for a, b in R_FAIXA.findall(md["texto"]):
        a, b = float(a), float(b)
        if a.is_integer() and b.is_integer():
            vals.append(random.randint(int(min(a, b)), int(max(a, b))))
        else:
            vals.append(round(random.uniform(min(a, b), max(a, b)), 1))
    return vals


R_MARCA = re.compile(r"\[([^\]|]*\|)?([^\]]*)\]")


def limpo(texto):
    """'+21% of [Armour|Armour] also applies' -> '+21% of Armour also applies' (tira as marcações do jogo)."""
    return R_MARCA.sub(lambda m: m.group(2), texto or "")


def texto_rolado(md, vals):
    it = iter(vals)
    return limpo(R_FAIXA.sub(lambda m: str(next(it, m.group(0))), md["texto"]))


class Item:
    def __init__(self, base, ilvl=82):
        self.base = base
        self.ilvl = ilvl
        self.raridade = "normal"
        self.mods = []          # [{'id', 'tipo', 'vals'}]

    def copia(self):
        c = Item(self.base, self.ilvl)
        c.raridade = self.raridade
        c.mods = [dict(m, vals=list(m["vals"])) for m in self.mods]
        return c

    def contar(self, tipo, sem=None):
        return sum(1 for m in self.mods if m["tipo"] == tipo and m is not sem)

    def espacos_livres(self, dados=None, sem=None):
        lp, ls = LIMITE[self.raridade]
        return {"prefix": lp - self.contar("prefix", sem), "suffix": ls - self.contar("suffix", sem)}


class Simulador:
    """Aplica moedas num Item, guardando o histórico para desfazer."""

    def __init__(self, dados, base, ilvl):
        self.dados = dados
        self.item = Item(base, ilvl)
        self.historico = []
        self.gastos = {}

    def _novo_mod(self, nivel_min=0):
        c = self.dados.candidatos(self.item, nivel_min=nivel_min)
        if not c:
            return False
        mid, tipo, _ = random.choices(c, weights=[w for _, _, w in c])[0]
        self.item.mods.append({"id": mid, "tipo": tipo, "vals": rolar(self.dados.mods[mid])})
        return True

    def pode(self, moeda):
        it = self.item
        n = len(it.mods)
        livres = it.espacos_livres()
        tem_espaco = livres["prefix"] > 0 or livres["suffix"] > 0
        if moeda == "transmutar" or moeda == "alquimia":
            return it.raridade == "normal"
        if moeda == "aumentar":
            return it.raridade == "magico" and n < 2
        if moeda == "regal":
            return it.raridade == "magico"
        if moeda == "exaltar":
            return it.raridade == "raro" and n < 6 and tem_espaco
        if moeda == "caos":
            return it.raridade == "raro" and n > 0
        if moeda in ("anular", "divino"):
            return it.raridade in ("magico", "raro") and n > 0
        return False

    def usar(self, moeda, versao="comum"):
        """Devolve uma frase do que aconteceu (ou do motivo de não poder usar)."""
        if not self.pode(moeda):
            return None
        nivel = NIVEL_MOEDA.get(moeda, {}).get(versao, 0)
        self.historico.append((self.item.copia(), dict(self.gastos)))
        nome = dict((m, n) for m, n, _ in MOEDAS)[moeda] + ({"maior": " Maior", "perfeita": " Perfeita"}.get(versao, ""))
        self.gastos[nome] = self.gastos.get(nome, 0) + 1
        it = self.item
        if moeda == "transmutar":
            it.raridade = "magico"
            self._novo_mod(nivel)
        elif moeda == "aumentar":
            self._novo_mod(nivel)
        elif moeda == "regal":
            it.raridade = "raro"
            self._novo_mod(nivel)
        elif moeda == "alquimia":
            it.raridade = "raro"
            for _ in range(4):
                self._novo_mod()
        elif moeda == "exaltar":
            self._novo_mod(nivel)
        elif moeda == "caos":
            fora = random.choice(it.mods)
            it.mods.remove(fora)
            self._novo_mod(nivel)
        elif moeda == "anular":
            it.mods.remove(random.choice(it.mods))
        elif moeda == "divino":
            for m in it.mods:
                m["vals"] = rolar(self.dados.mods[m["id"]])
        return nome

    def colocar(self, mid, tipo):
        """Modo planejamento: coloca um modificador escolhido à mão (sem gastar moeda)."""
        it = self.item
        if it.raridade == "normal":
            it.raridade = "magico"
        livres = it.espacos_livres()
        if livres[tipo] <= 0 and it.raridade == "magico":
            it.raridade = "raro"
            livres = it.espacos_livres()
        if livres[tipo] <= 0:
            return False
        grupos = set(self.dados.mods[mid]["grupos"])
        if any(grupos & set(self.dados.mods[m["id"]]["grupos"]) for m in it.mods):
            return False
        self.historico.append((it.copia(), dict(self.gastos)))
        it.mods.append({"id": mid, "tipo": tipo, "vals": rolar(self.dados.mods[mid])})
        return True

    def desfazer(self):
        if self.historico:
            self.item, self.gastos = self.historico.pop()
            return True
        return False

    def recomecar(self):
        self.historico.append((self.item.copia(), dict(self.gastos)))
        self.item = Item(self.item.base, self.item.ilvl)
        self.gastos = {}

    def chances(self, moeda, versao="comum"):
        """{mid: chance} do próximo modificador que a moeda colocaria (para as que adicionam 1)."""
        nivel = NIVEL_MOEDA.get(moeda, {}).get(versao, 0)
        c = self.dados.candidatos(self.item, nivel_min=nivel)
        total = sum(w for _, _, w in c)
        return {mid: w / total for mid, _, w in c} if total else {}
