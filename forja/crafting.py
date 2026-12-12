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
    ("Tower Shields", "Escudo de torre", "Arma secundária / Escudo"),
    ("Crest Shields", "Escudo de brasão", "Arma secundária / Escudo"),
    ("Targes", "Targe", "Arma secundária / Escudo"),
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
    ("Traps", "Armadilha", "Arma principal"),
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


FORMATO = 3   # 2: arte (imagem) de cada base, gema e moeda; 3: arte dos únicos


def precisa_atualizar():
    d = _ler()
    if not d or d.get("formato", 1) < FORMATO:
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
    if d and d.get("versao") == ver and not forcar and d.get("formato", 1) >= FORMATO:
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
    try:    # arte dos únicos (só para as imagens; sem ela o resto funciona)
        r = requests.get(FONTE + "uniques.min.json", headers=UA, timeout=60)
        r.raise_for_status()
        baixados["uniques"] = r.json()
    except (requests.RequestException, ValueError) as e:
        log("crafting: únicos", repr(e))
        baixados["uniques"] = {}
    if aviso:
        aviso("Organizando os modificadores...")
    novo = _resumir(baixados["mods"], baixados["base_items"], baixados["mods_by_base"], baixados["uniques"])
    novo.update(versao=ver, conferido=time.time(), formato=FORMATO)
    _gravar(novo)
    return True


def _gravar(d):
    os.makedirs(PASTA_CACHE, exist_ok=True)
    with open(ARQ + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(ARQ + ".tmp", ARQ)


def _resumir(mods, bases, por_base, uniques=None):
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
                                  "art": (b.get("visual_identity") or {}).get("dds_file", ""),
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
    # arte de todos os itens com nome (bases, gemas, moedas...), para as imagens do app
    artes = {}
    for b in bases.values():
        dds = (b.get("visual_identity") or {}).get("dds_file")
        if b.get("name") and dds and b.get("release_state") == "released":
            artes.setdefault(b["name"], dds)
    for u in (uniques or {}).values():
        dds = (u.get("visual_identity") or {}).get("dds_file")
        if u.get("name") and dds and not u.get("is_alternate_art"):
            artes.setdefault(u["name"], dds)
    return {"bases": out_bases, "ts": out_ts, "mods": out_mods, "artes": artes}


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


def nome_moeda(moeda, versao="comum"):
    if moeda not in NIVEL_MOEDA:
        versao = "comum"
    return dict((m, n) for m, n, _ in MOEDAS)[moeda] + {"maior": " Maior", "perfeita": " Perfeita"}.get(versao, "")


# id da moeda no poe.ninja (para o custo de cada passo)
NINJA = {
    ("transmutar", "comum"): "transmute", ("transmutar", "maior"): "greater-orb-of-transmutation",
    ("transmutar", "perfeita"): "perfect-orb-of-transmutation",
    ("aumentar", "comum"): "aug", ("aumentar", "maior"): "greater-orb-of-augmentation",
    ("aumentar", "perfeita"): "perfect-orb-of-augmentation",
    ("regal", "comum"): "regal", ("regal", "maior"): "greater-regal-orb", ("regal", "perfeita"): "perfect-regal-orb",
    ("exaltar", "comum"): "exalted", ("exaltar", "maior"): "greater-exalted-orb",
    ("exaltar", "perfeita"): "perfect-exalted-orb",
    ("caos", "comum"): "chaos", ("caos", "maior"): "greater-chaos-orb", ("caos", "perfeita"): "perfect-chaos-orb",
    ("alquimia", "comum"): "alch", ("anular", "comum"): "annul", ("divino", "comum"): "divine",
}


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
        if moeda not in NIVEL_MOEDA:
            versao = "comum"          # só Transmutação, Aumento, Régio, Exaltado e Caos têm Maior/Perfeita
        nome = nome_moeda(moeda, versao)
        self.gastos[(moeda, versao)] = self.gastos.get((moeda, versao), 0) + 1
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

    # ---------- deixar igual ao item do jogo ----------
    def faixa(self, i, j):
        """(mínimo, máximo, inteiro?) do valor j do modificador i."""
        a, b = (float(x) for x in R_FAIXA.findall(self.dados.mods[self.item.mods[i]["id"]]["texto"])[j])
        return min(a, b), max(a, b), a.is_integer() and b.is_integer()

    def ajustar(self, i, j, passo=0, valor=None):
        """Muda o valor rolado (um passo para cima/baixo, ou um valor exato), sem sair da faixa do tier."""
        a, b, inteiro = self.faixa(i, j)
        vals = self.item.mods[i]["vals"]
        v = vals[j] if valor is None else float(valor)
        v += passo * (1 if inteiro else 0.1)
        v = min(b, max(a, v))
        vals[j] = int(round(v)) if inteiro else round(v, 1)

    def trocar_tier(self, i, melhor):
        """Passa o modificador i para o tier vizinho (melhor=True: T menor). Devolve '' ou o motivo de não dar."""
        m = self.item.mods[i]
        base = self.dados.bases[self.item.base]
        for lst in self.dados.tiers(base, m["tipo"]).values():
            ids = [x[0] for x in lst]
            if m["id"] not in ids:
                continue
            k = ids.index(m["id"]) + (1 if melhor else -1)
            if not 0 <= k < len(lst):
                return "Já é o melhor tier." if melhor else "Já é o tier mais baixo."
            mid, nivel_req, _t = lst[k]
            if nivel_req > self.item.ilvl:
                return f"Esse tier precisa de item nível {nivel_req}."
            self.historico.append((self.item.copia(), dict(self.gastos)))
            antigos = [self.faixa(i, j) for j in range(len(m["vals"]))]
            m["id"] = mid
            novos = rolar(self.dados.mods[mid])
            for j in range(min(len(novos), len(antigos))):     # mesma posição relativa dentro da faixa
                a0, b0, _ = antigos[j]
                pos = (m["vals"][j] - a0) / (b0 - a0) if b0 > a0 else 0.5
                a1, b1, inteiro = self.faixa(i, j)
                v = a1 + pos * (b1 - a1)
                novos[j] = int(round(v)) if inteiro else round(v, 1)
            m["vals"] = novos
            return ""
        return "Não achei os outros tiers desse modificador."

    def tirar(self, i):
        self.historico.append((self.item.copia(), dict(self.gastos)))
        self.item.mods.pop(i)

    def copiar_do_jogo(self, mods, raridade):
        """mods: [(id, tipo, vals)] já achados com achar_mod. Substitui os modificadores do item."""
        self.historico.append((self.item.copia(), dict(self.gastos)))
        self.item.raridade = raridade if raridade in LIMITE else ("raro" if len(mods) > 2 else "magico")
        self.item.mods = [{"id": mid, "tipo": tipo, "vals": list(vals)} for mid, tipo, vals in mods]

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
        item = self.item
        if moeda == "regal":            # o Régio vira raro antes de colocar o modificador
            item = item.copia()
            item.raridade = "raro"
        c = self.dados.candidatos(item, nivel_min=nivel)
        total = sum(w for _, _, w in c)
        return {mid: w / total for mid, _, w in c} if total else {}


# ---------------------------------------------------------------- vale continuar?
TAXA_DIV = None   # quantos Exalted vale 1 Divine (preenchido pela aba)


def _fmt(ex):
    if ex is None:
        return "?"
    if TAXA_DIV and ex >= TAXA_DIV * 0.8:
        return f"{ex / TAXA_DIV:.1f} div"
    return f"{ex:.2f} ex" if ex < 0.95 else (f"{ex:.1f} ex".replace(".0 ", " ") if ex < 10 else f"{ex:.0f} ex")


def conselho(c):
    """(título, cor, texto) dizendo se vale continuar o craft ou parar e vender.

    c: raridade, n_mods, livres (espaços livres), tem_build, bons (mods que a build pede), otimos (bons com tier
    alto), p_bom (chance de a próxima moeda que adiciona trazer algo da build), prox (nome dessa moeda),
    custo_prox (ex), caos_tira_bom / caos_traz_bom (chances num Caos), custo_caos, gasto (ex já gasto),
    preco (ex típico no mercado ou None)."""
    VERDE, AMARELO, VERMELHO, CINZA = "#8fc46f", "#e0c060", "#d0614f", "#b3a17f"
    bons, otimos, livres, p = c["bons"], c["otimos"], c["livres"], c["p_bom"]
    alvo = "algo que a build pede" if c["tem_build"] else "um modificador de tier alto"
    custo = f" (cada {c['prox']} custa ~{_fmt(c['custo_prox'])})" if c.get("custo_prox") else ""
    if c["raridade"] == "normal":
        return ("Comece", VERDE, "Item normal: Transmutação ou Alquimia custam pouco. Ainda não há o que vender.")
    if c["raridade"] == "magico":
        if bons:
            return ("Vale continuar", VERDE, f"Já tem {bons} modificador(es) bom(ns). Aumento e Régio são baratos"
                    f"{custo}: continue para virar raro.")
        if livres:
            return ("Vale continuar", VERDE, f"Ainda tem espaço e as moedas desta fase são baratas{custo}. "
                    f"Chance de vir {alvo} no próximo {c['prox']}: {p * 100:.0f}%.")
        return ("Base fraca até agora", AMARELO, f"Nada bom ainda. Um {c['prox']} traz {alvo} {p * 100:.0f}% "
                f"das vezes{custo}. Se não vier, recomece com outra base e venda esta ao vendedor do jogo (NPC).")
    # raro
    if livres:
        if otimos >= 3:
            return ("Pode parar: item bom", VERDE, f"Já tem {otimos} modificador(es) forte(s). Ainda há {livres} espaço(s): "
                    f"um {c['prox']} não estraga nada, mas só traz {alvo} {p * 100:.0f}% das vezes{custo}. "
                    "Se o preço no mercado já cobre o gasto, use ou venda agora.")
        if p >= 0.25:
            return ("Vale continuar", VERDE, f"{p * 100:.0f}% de chance de o próximo {c['prox']} trazer {alvo}"
                    f"{custo}, e ele nunca tira o que já tem.")
        if p > 0:
            media = f" Em média ~{_fmt(c['custo_prox'] / p)} por acerto." if c.get("custo_prox") else ""
            return ("Arriscado", AMARELO, f"Só {p * 100:.0f}% de chance de vir {alvo} no próximo {c['prox']}.{media} "
                    "Se o item já vale mais do que isso no mercado, pare e venda.")
        return ("Melhor parar", VERMELHO, f"Os espaços que sobram não aceitam {alvo} neste item. "
                "Gastar mais aqui não melhora o que interessa: use ou venda.")
    # raro cheio: só Caos/Anulação mexem
    tira, traz = c.get("caos_tira_bom", 0), c.get("caos_traz_bom", 0)
    custo_c = f" Cada Caos custa ~{_fmt(c['custo_caos'])}." if c.get("custo_caos") else ""
    if bons >= 4 or otimos >= 3:
        return ("Pare e venda (ou use)", VERDE, f"Item cheio e bom ({bons} modificador(es) da build). Um Caos tem "
                f"{tira * 100:.0f}% de chance de tirar um deles.{custo_c} Melhor ficar com ele ou vender.")
    if traz > tira:
        return ("Caos pode valer", AMARELO, f"Item cheio com {bons} modificador(es) bom(ns). Num Caos, {traz * 100:.0f}% "
                f"de vir algo bom contra {tira * 100:.0f}% de perder um.{custo_c} É aposta: pare quando o preço "
                "no mercado cobrir o que você gastou.")
    return ("Melhor parar", VERMELHO, f"Item cheio e o Caos mais atrapalha do que ajuda ({tira * 100:.0f}% de perder algo "
            f"bom, {traz * 100:.0f}% de ganhar).{custo_c} Venda (se valer algo) e recomece com outra base.")


def onde_vender(preco, gasto, taxa_div=None):
    """Frase de onde vender, a partir do preço típico (ex) que o mercado de jogadores mostrou."""
    if preco is None:
        return "Mercado: ninguém vende algo parecido, o preço é incerto. Anuncie e veja se aparece oferta."
    valor = _fmt(preco)
    if preco < 1:
        return f"Mercado: ~{valor}. Não compensa anunciar: venda ao vendedor do jogo (NPC)."
    frase = f"Mercado de jogadores: parecidos saem por ~{valor}."
    if gasto:
        frase += (" Já cobre o gasto: vender agora dá lucro." if preco >= gasto else
                  f" Ainda não cobre o gasto (~{_fmt(gasto)}).")
    return frase


R_VALOR_FAIXA = re.compile(r"(-?\d+(?:\.\d+)?)\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)")


def achar_mod(dados, base, tipo, tier, textos):
    """Acha o modificador dos dados pela cópia avançada do jogo: tipo, tier e as faixas "(20-29)" (vale em
    qualquer idioma). textos: as linhas do modificador como no item. Devolve (id, valores) ou None."""
    pares = [m for t in textos for m in R_VALOR_FAIXA.findall(t)]
    if not pares:
        return None
    faixas = [(float(a), float(b)) for _v, a, b in pares]
    vals = [float(v) for v, _a, _b in pares]
    achados = []
    for lst in dados.tiers(base, tipo).values():
        for mid, _n, t in lst:
            fx = [(float(a), float(b)) for a, b in R_FAIXA.findall(dados.mods[mid]["texto"])]
            if sorted(fx) == sorted(faixas):
                achados.append((t != tier, mid, fx))
    if not achados:
        return None
    achados.sort(key=lambda x: x[0])
    _x, mid, fx = achados[0]
    # põe os valores na ordem das faixas do texto dos dados
    sobra = list(zip(faixas, vals))
    ordem = []
    for f in fx:
        for k, (ff, v) in enumerate(sobra):
            if ff == f:
                ordem.append(int(v) if float(v).is_integer() else v)
                sobra.pop(k)
                break
    return mid, ordem


# categoria do site de trade -> classes dos dados de crafting
CLASSE_DA_CATEGORIA = {
    "armour.helmet": ["Helmets"], "armour.chest": ["Body Armours"], "armour.gloves": ["Gloves"],
    "armour.boots": ["Boots"], "accessory.belt": ["Belts"], "accessory.amulet": ["Amulets"], "accessory.ring": ["Rings"],
    "armour.shield": ["Shields", "Tower Shields", "Crest Shields", "Targes"], "armour.buckler": ["Bucklers"],
    "armour.focus": ["Foci"], "armour.quiver": ["Quivers"], "weapon.bow": ["Bows"], "weapon.crossbow": ["Crossbows"],
    "weapon.warstaff": ["Quarterstaves"], "weapon.spear": ["Spears"], "weapon.wand": ["Wands"], "weapon.staff": ["Staves"],
    "weapon.sceptre": ["Sceptres"], "weapon.onemace": ["One Hand Maces"], "weapon.twomace": ["Two Hand Maces"],
    "weapon.onesword": ["One Hand Swords"], "weapon.twosword": ["Two Hand Swords"], "weapon.oneaxe": ["One Hand Axes"],
    "weapon.twoaxe": ["Two Hand Axes"], "weapon.dagger": ["Daggers"], "weapon.claw": ["Claws"], "weapon.flail": ["Flails"],
    "weapon.talisman": ["Talismans"], "weapon.trap": ["Traps"], "jewel": ["Jewels"], "flask.life": ["Life Flasks"],
    "flask.mana": ["Mana Flasks"], "flask.charm": ["Charms"],
}
R_DEFESA = {
    "armour": re.compile(r"^(?:Armour|Armadura)\s*:", re.I | re.M),
    "evasion": re.compile(r"^(?:Evasion Rating|Evasão|Índice de Evasão)\s*:", re.I | re.M),
    "energy_shield": re.compile(r"^(?:Energy Shield|Escudo de Energia)\s*:", re.I | re.M),
}


def achar_base(dados, nome_en, categoria, texto, ilvl, grupos_mods, preferida=None):
    """Base dos dados de crafting para um item copiado do jogo. Pelo nome (inglês) quando dá; senão pelo tipo de
    item, pelas defesas que ele mostra e pelos modificadores que a base aceita. grupos_mods: [(tipo, tier, textos)]."""
    if nome_en:
        for bid, b in dados.bases.items():
            if b["nome"] == nome_en:
                return bid
    classes = CLASSE_DA_CATEGORIA.get(categoria or "", [])
    if not classes:
        return None
    defesas = {k for k, rx in R_DEFESA.items() if rx.search(texto or "")}
    melhor, nota_melhor = None, None
    for bid, b in dados.bases.items():
        if b["classe"] not in classes:
            continue
        acha = sum(1 for tipo, tier, textos in grupos_mods if achar_mod(dados, b, tipo, tier, textos))
        nota = (acha, set((b.get("def") or {}).keys()) == defesas, bid == preferida,
                b["nivel"] <= (ilvl or 100), not b["nome"].startswith(("Runeforged", "Runemastered")),
                b["nivel"] if b["nivel"] <= (ilvl or 100) else -b["nivel"])
        if nota_melhor is None or nota > nota_melhor:
            melhor, nota_melhor = bid, nota
    return melhor
