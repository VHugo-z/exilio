"""Filtros de item: catálogo do NeverSink, filtros da pasta do jogo, leitura das regras
(para a prévia de como os itens aparecem no chão) e instalação no jogo."""
import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse

import requests

from .base import PASTA_CACHE, PASTA_DADOS, gravar_json, ler_json, log

REPO = "NeverSinkDev/NeverSink-Filter-for-PoE2"
API = f"https://api.github.com/repos/{REPO}"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"
UA = {"User-Agent": "Exilio/1.1 (assistente pessoal de PoE2)"}
PASTA = os.path.join(PASTA_CACHE, "filtros")
ARQ_ESTADO = os.path.join(PASTA, "estado.json")
ARQ_EXTRAS = os.path.join(PASTA_DADOS, "filtros_extras.json")
ARQ_BACKUP_INI = os.path.join(PASTA_DADOS, "backup_config_poe2.ini")
CONFERIR_SEG = 6 * 3600
os.makedirs(PASTA, exist_ok=True)

NIVEIS = [
    ("0-SOFT", "Suave", "Mostra quase tudo. Bom para quem está começando ou quer ver todo item que cai."),
    ("1-REGULAR", "Normal", "O recomendado para a campanha: esconde só o lixo óbvio."),
    ("2-SEMI-STRICT", "Semi-rigoroso", "Fim da campanha e começo dos mapas: some com a maior parte dos itens brancos e mágicos."),
    ("3-STRICT", "Rigoroso", "Mapas: só raros de bases boas, moedas que valem algo, gemas e únicos."),
    ("4-VERY-STRICT", "Muito rigoroso", "Mapas avançados: tela limpa, só o que costuma valer a pena pegar."),
    ("5-UBER-STRICT", "Ultra rigoroso", "Farm de endgame: quase só moeda boa e itens raros de verdade."),
    ("6-UBER-PLUS-STRICT", "Máximo", "Para quem só quer ver o que vale muito. Esconde até moedas comuns."),
]
ESTILOS = [("", "Padrão"), ("(STYLE) DARKMODE", "Modo escuro"), ("(STYLE) AURA", "Aura"),
           ("(STYLE) COBALT", "Cobalto"), ("(STYLE) MYTHIC", "Mítico"), ("(STYLE) VAAL", "Vaal"),
           ("(STYLE) ZEN", "Zen")]


# ---------------------------------------------------------------- pasta do jogo
def pasta_jogo():
    buf = ctypes.create_unicode_buffer(260)
    try:
        ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)   # CSIDL_PERSONAL (Documentos)
        docs = buf.value
    except Exception:
        docs = ""
    docs = docs or os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs, "My Games", "Path of Exile 2")


def arq_config_jogo():
    return os.path.join(pasta_jogo(), "poe2_production_Config.ini")


def jogo_aberto():
    try:
        r = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                           creationflags=0x08000000, timeout=10)
        return "pathofexile" in r.stdout.lower()
    except Exception:
        return False


def filtro_no_jogo():
    """Nome que está escolhido no jogo (sem extensão) ou código de filtro online."""
    try:
        with open(arq_config_jogo(), encoding="utf-8-sig") as f:
            for l in f:
                if l.startswith("item_filter="):
                    return l.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def filtros_locais():
    p = pasta_jogo()
    try:
        return sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(".filter"))
    except OSError:
        return []


# ---------------------------------------------------------------- NeverSink
def _estado():
    return ler_json(ARQ_ESTADO, {})


def _nome_arquivo(nivel, estilo):
    if not estilo:
        return f"NeverSink's filter 2 - {nivel}.filter"
    nome = estilo.replace("(STYLE) ", "").lower()
    return f"NeverSink's filter 2 - {nivel} ({nome}) .filter"


def caminho_neversink(nivel, estilo):
    e = _estado()
    nome = (e.get("arquivos", {}).get(estilo or "-", {}) or {}).get(nivel) or _nome_arquivo(nivel, estilo)
    rel = f"{estilo}/{nome}" if estilo else nome
    prefixo = estilo.replace("(STYLE) ", "").lower() + "__" if estilo else ""
    return rel, os.path.join(PASTA, prefixo + nome)


_TRAVA = threading.RLock()   # um download/consulta por vez: cliques rápidos não gravam o mesmo arquivo juntos


def conferir_neversink(forcar=False):
    """Uma consulta à API por vez a cada 6 h: descobre o commit mais novo e os nomes dos arquivos."""
    with _TRAVA:
        return _conferir_neversink(forcar)


def _conferir_neversink(forcar=False):
    e = _estado()
    if not forcar and time.time() - e.get("conferido", 0) < CONFERIR_SEG:
        return e
    try:
        r = requests.get(f"{API}/commits?per_page=1", headers=UA, timeout=20)
        r.raise_for_status()
        c = r.json()[0]
        sha, msg, data = c["sha"], c["commit"]["message"].split("\n")[0], c["commit"]["author"]["date"]
        if sha != e.get("sha"):
            arquivos = {}
            for estilo, _ in ESTILOS:
                url = f"{API}/contents/{urllib.parse.quote(estilo)}" if estilo else f"{API}/contents/"
                lr = requests.get(url, headers=UA, timeout=20)
                if lr.status_code != 200:
                    continue
                m = {}
                for it in lr.json():
                    for nivel, _, _ in NIVEIS:
                        if it["name"].endswith(".filter") and f"- {nivel}" in it["name"] and \
                                (nivel != "6-UBER-PLUS-STRICT" or "UBER-PLUS" in it["name"]) and \
                                not (nivel == "5-UBER-STRICT" and "UBER-PLUS" in it["name"]):
                            m[nivel] = it["name"]
                arquivos[estilo or "-"] = m
            e.update(sha=sha, versao=msg, data=data, arquivos=arquivos or e.get("arquivos", {}))
        e["conferido"] = time.time()
        gravar_json(ARQ_ESTADO, e)
    except (requests.RequestException, ValueError, KeyError, IndexError) as ex:
        log("filtros conferir", repr(ex))
    return e


def baixar_neversink(nivel, estilo):
    """Devolve o caminho local do filtro, baixando se não houver ou se o repositório mudou."""
    with _TRAVA:
        return _baixar_neversink(nivel, estilo)


def _baixar_neversink(nivel, estilo):
    e = conferir_neversink()
    rel, local = caminho_neversink(nivel, estilo)
    baixados = e.get("baixados", {})
    if os.path.exists(local) and baixados.get(local) == e.get("sha"):
        return local
    r = requests.get(RAW + urllib.parse.quote(rel), headers=UA, timeout=60)
    r.raise_for_status()
    with open(local + ".tmp", "wb") as f:
        f.write(r.content)
    os.replace(local + ".tmp", local)
    e = _estado()
    e.setdefault("baixados", {})[local] = e.get("sha")
    gravar_json(ARQ_ESTADO, e)
    return local


def baixar_link(url):
    """Filtro de outra pessoa, por link. Links do GitHub viram o arquivo cru."""
    url = url.strip()
    m = re.match(r"https?://github\.com/([^/]+/[^/]+)/blob/(.+)$", url)
    if m:
        url = f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}"
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    texto = r.content.decode("utf-8-sig", errors="replace")
    if not re.search(r"^\s*(Show|Hide)\b", texto, re.M):
        raise ValueError("Esse link não é um arquivo de filtro (.filter).")
    nome = urllib.parse.unquote(url.rstrip("/").split("/")[-1].split("?")[0]) or "filtro.filter"
    if not nome.lower().endswith(".filter"):
        nome += ".filter"
    nome = re.sub(r'[\\/:*?"<>|]', "_", nome)
    pasta = os.path.join(PASTA, "extras")
    os.makedirs(pasta, exist_ok=True)
    local = os.path.join(pasta, nome)
    with open(local, "w", encoding="utf-8") as f:
        f.write(texto)
    adicionar_extra(local, url)
    return local


def extras():
    return [x for x in ler_json(ARQ_EXTRAS, []) if os.path.exists(x.get("arquivo", ""))]


def adicionar_extra(arquivo, origem=""):
    lst = [x for x in ler_json(ARQ_EXTRAS, []) if x.get("arquivo") != arquivo]
    lst.append({"arquivo": arquivo, "origem": origem, "quando": time.strftime("%d/%m/%Y")})
    gravar_json(ARQ_EXTRAS, lst)


def remover_extra(arquivo):
    gravar_json(ARQ_EXTRAS, [x for x in ler_json(ARQ_EXTRAS, []) if x.get("arquivo") != arquivo])


def versao_do_arquivo(caminho):
    try:
        with open(caminho, encoding="utf-8-sig", errors="replace") as f:
            cab = f.read(3000)
    except OSError:
        return ""
    m = re.search(r"#\s*VERSION:\s*(\S+)", cab)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- instalar
def instalar(origem, nome_no_jogo=None):
    """Copia o filtro para a pasta do jogo e, com o jogo fechado, deixa ele escolhido.
    Devolve (caminho, escolhido_automaticamente)."""
    destino_pasta = pasta_jogo()
    os.makedirs(destino_pasta, exist_ok=True)
    nome = nome_no_jogo or os.path.basename(origem)
    if "__" in nome and nome.split("__", 1)[0] in {e.replace("(STYLE) ", "").lower() for e, _ in ESTILOS if e}:
        nome = nome.split("__", 1)[1]
    nome = re.sub(r"\s+\.filter$", ".filter", nome)
    destino = os.path.join(destino_pasta, nome)
    if os.path.abspath(origem) != os.path.abspath(destino):
        shutil.copy2(origem, destino)
    escolhido = False
    if not jogo_aberto():
        escolhido = escolher_no_jogo(os.path.splitext(nome)[0])
    log("filtro instalado", nome, "escolhido" if escolhido else "")
    return destino, escolhido


def escolher_no_jogo(nome_sem_ext):
    ini = arq_config_jogo()
    try:
        with open(ini, "rb") as f:
            bruto = f.read()
    except OSError:
        return False
    if not os.path.exists(ARQ_BACKUP_INI):
        with open(ARQ_BACKUP_INI, "wb") as f:
            f.write(bruto)
    bom = bruto.startswith(b"\xef\xbb\xbf")
    texto = bruto.decode("utf-8-sig")
    linhas = texto.split("\n")
    achou = False
    for i, l in enumerate(linhas):
        if l.startswith("item_filter="):
            linhas[i] = "item_filter=" + nome_sem_ext + ("\r" if l.endswith("\r") else "")
            achou = True
    if not achou:
        for i, l in enumerate(linhas):
            if l.strip() == "[UI]":
                linhas.insert(i + 1, "item_filter=" + nome_sem_ext)
                achou = True
                break
    if not achou:
        return False
    novo = "\n".join(linhas).encode("utf-8")
    with open(ini + ".tmp", "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + novo)
    os.replace(ini + ".tmp", ini)
    return True


def voltar_filtro_anterior():
    """Devolve ao jogo o filtro que estava escolhido antes do primeiro uso desta aba."""
    if not os.path.exists(ARQ_BACKUP_INI):
        return None
    with open(ARQ_BACKUP_INI, encoding="utf-8-sig") as f:
        for l in f:
            if l.startswith("item_filter="):
                nome = l.split("=", 1)[1].strip()
                return nome if escolher_no_jogo(nome) else None
    return None


# ---------------------------------------------------------------- leitura das regras
TOKEN = re.compile(r'"[^"]*"|\S+')
OPS = ("==", "!=", "<=", ">=", "<", ">", "=", "!")
RARIDADE = {"normal": 0, "magic": 1, "rare": 2, "unique": 3}
CHAVES = {"arealevel": "area", "itemlevel": "ilvl", "stacksize": "pilha", "waystonetier": "tier_mapa",
          "quality": "qualidade", "sockets": "encaixes", "gemlevel": "nivel_gema", "width": "largura",
          "height": "altura", "unidentifieditemtier": "tier_nao_id", "droplevel": "nivel_base"}
BOOLS = {"corrupted": "corrompido", "mirrored": "espelhado", "identified": "identificado",
         "anyenchantment": "encantado", "twicecorrupted": "duas_vezes", "isvaalunique": "vaal",
         "hasvaaluniquemod": "vaal", "fractured": "fraturado"}
ACOES = {"settextcolor", "setbordercolor", "setbackgroundcolor", "setfontsize", "playeffect", "minimapicon",
         "playalertsound", "playalertsoundpositional", "customalertsound", "customalertsoundoptional",
         "disabledropsound", "enabledropsound", "disabledropsoundifalertsound", "enabledropsoundifalertsound"}


class Bloco:
    __slots__ = ("mostrar", "conds", "acoes", "continua", "rotulo", "linha")

    def __init__(self, mostrar, rotulo, linha):
        self.mostrar, self.rotulo, self.linha = mostrar, rotulo, linha
        self.conds, self.acoes, self.continua = [], {}, False


def _sem_comentario(l):
    fora, saida = True, []
    for ch in l:
        if ch == '"':
            fora = not fora
        if ch == "#" and fora:
            break
        saida.append(ch)
    return "".join(saida)


def ler(caminho):
    with open(caminho, encoding="utf-8-sig", errors="replace") as f:
        linhas = f.read().splitlines()
    blocos, b = [], None
    for n, cru in enumerate(linhas, 1):
        l = _sem_comentario(cru).strip()
        if not l:
            continue
        toks = TOKEN.findall(l)
        cab = toks[0].lower()
        if cab in ("show", "hide", "minimal"):
            rot = cru.split("#", 1)[1].strip() if "#" in cru else ""
            b = Bloco(cab != "hide", rot, n)
            blocos.append(b)
            continue
        if b is None:
            continue
        if cab == "continue":
            b.continua = True
        elif cab in ACOES:
            b.acoes[cab] = toks[1:]
        else:
            resto = toks[1:]
            op = ""
            if resto and resto[0] in OPS:
                op, resto = resto[0], resto[1:]
            elif resto and re.match(r"^(==|!=|<=|>=|<|>|=)\d", resto[0]):   # HasExplicitMod >=2 "..."
                m = re.match(r"^(==|!=|<=|>=|<|>|=)(\d+)$", resto[0])
                if m:
                    op, resto = m.group(1) + "#" + m.group(2), resto[1:]
            b.conds.append((cab, op, [t.strip('"') for t in resto]))
    return blocos


def _cmp(a, op, b):
    return {"==": a == b, "=": a == b, "": a == b, "!=": a != b, "!": a != b,
            "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}.get(op, False)


def _cond_ok(item, nome, op, vals):
    if nome in ("class", "basetype"):
        alvo = item["classe" if nome == "class" else "base"].lower()
        if op == "==":
            ok = any(alvo == v.lower() for v in vals)
        elif op in ("!=", "!"):
            return not any(v.lower() in alvo for v in vals)
        else:
            ok = any(v.lower() in alvo for v in vals)
        return ok
    if nome == "rarity":
        r = RARIDADE.get(item["raridade"], 0)
        alvos = [RARIDADE.get(v.lower(), -1) for v in vals]
        if op in ("", "=", "=="):
            return r in alvos
        return any(_cmp(r, op, a) for a in alvos)
    if nome in BOOLS:
        v = (vals[0].lower() == "true") if vals else True
        return bool(item.get(BOOLS[nome], False)) == v
    if nome in ("hasexplicitmod", "hasenchantment", "hasimplicitmod"):
        mods = [m.lower() for m in item.get("mods", [])]
        n = sum(1 for v in vals if any(v.lower() in m for m in mods))
        if "#" in op:
            o, q = op.split("#")
            return _cmp(n, o, int(q))
        return n > 0
    chave = CHAVES.get(nome, nome)
    try:
        nums = [float(v) for v in vals]
    except ValueError:
        return False
    if not nums:
        return False
    atual = float(item.get(chave, 0))
    if op in ("", "=", "=="):
        return atual in nums
    return _cmp(atual, op, nums[0])


COR_PADRAO = {"normal": (200, 200, 200), "magic": (136, 136, 255), "rare": (255, 255, 119),
              "unique": (175, 96, 37), "moeda": (170, 158, 130), "gema": (27, 162, 155)}


def _cor(toks, padrao=None):
    try:
        v = [int(t) for t in toks[:4]]
        return tuple(v + [255] * (4 - len(v)))[:4] if len(v) >= 3 else padrao
    except ValueError:
        return padrao


def avaliar(blocos, item):
    """Aplica as regras ao item, como o jogo faz. Devolve o visual do nome no chão."""
    if item["classe"] in ("Stackable Currency", "Augment", "Omen") or item["base"] == "Gold":
        texto = COR_PADRAO["moeda"]
    elif "Gem" in item["classe"]:
        texto = COR_PADRAO["gema"]
    else:
        texto = COR_PADRAO.get(item["raridade"], COR_PADRAO["normal"])
    v = {"mostrar": True, "texto": texto + (255,), "borda": None, "fundo": (0, 0, 0, 190), "fonte": 32,
         "feixe": None, "icone": None, "som": False, "regra": "", "casou": False}
    for b in blocos:
        if not all(_cond_ok(item, n, o, vs) for n, o, vs in b.conds):
            continue
        v["casou"] = True
        v["mostrar"] = b.mostrar
        v["regra"] = b.rotulo
        a = b.acoes
        if "settextcolor" in a:
            v["texto"] = _cor(a["settextcolor"], v["texto"])
        if "setbordercolor" in a:
            v["borda"] = _cor(a["setbordercolor"], v["borda"])
        if "setbackgroundcolor" in a:
            v["fundo"] = _cor(a["setbackgroundcolor"], v["fundo"])
        if "setfontsize" in a:
            try:
                v["fonte"] = max(1, min(45, int(a["setfontsize"][0])))
            except (ValueError, IndexError):
                pass
        if "playeffect" in a and a["playeffect"]:
            v["feixe"] = None if a["playeffect"][0].lower() == "none" else \
                (a["playeffect"][0], len(a["playeffect"]) > 1 and a["playeffect"][1].lower() == "temp")
        if "minimapicon" in a and len(a["minimapicon"]) >= 3:
            v["icone"] = None if a["minimapicon"][0] == "-1" else tuple(a["minimapicon"][:3])
        if any(k in a for k in ("playalertsound", "playalertsoundpositional", "customalertsound",
                                "customalertsoundoptional")):
            v["som"] = True
        if not b.continua:
            break
    return v


# ---------------------------------------------------------------- itens de teste
def _it(rotulo, classe, base, raridade="normal", **k):
    d = {"rotulo": rotulo, "classe": classe, "base": base, "raridade": raridade, "pilha": 1}
    d.update(k)
    return d


def itens_teste(area):
    """Itens que costumam cair, para ver como o filtro mostra cada um. area = nível da área."""
    il = area
    eq = dict(ilvl=il, nivel_base=max(1, il - 10))
    itens = [
        _it("Divine Orb", "Stackable Currency", "Divine Orb"),
        _it("Exalted Orb", "Stackable Currency", "Exalted Orb"),
        _it("Chaos Orb", "Stackable Currency", "Chaos Orb"),
        _it("Regal Orb", "Stackable Currency", "Regal Orb"),
        _it("Orb of Augmentation", "Stackable Currency", "Orb of Augmentation"),
        _it("Orb of Transmutation", "Stackable Currency", "Orb of Transmutation"),
        _it("Alchemy Shard", "Stackable Currency", "Alchemy Shard"),
        _it("1200 Gold", "Gold", "Gold", pilha=1200),
        _it("80 Gold", "Gold", "Gold", pilha=80),
        _it("Uncut Skill Gem (nível 12)", "Uncut Skill Gems", "Uncut Skill Gem", nivel_gema=12),
        _it("Uncut Support Gem", "Uncut Support Gems", "Uncut Support Gem", nivel_gema=1),
        _it("Iron Rune", "Augment", "Iron Rune"),
        _it("Omen of Chance", "Omen", "Omen of Chance"),
        _it("Sapphire Ring", "Rings", "Sapphire Ring", "rare", **eq),
        _it("Gold Amulet", "Amulets", "Gold Amulet", "rare", **eq),
        _it("Armoured Vest", "Body Armours", "Armoured Vest", "rare", **eq),
        _it("Cinched Boots", "Boots", "Cinched Boots", "magic", **eq),
        _it("Ruby Ring", "Rings", "Ruby Ring", "magic", **eq),
        _it("Armoured Cap", "Helmets", "Armoured Cap", "normal", **eq),
        _it("Gold Ring (único)", "Rings", "Gold Ring", "unique", **eq),
        _it("Engraved Bracers (único)", "Gloves", "Engraved Bracers", "unique", **eq),
        _it("Ultimate Life Flask", "Life Flasks", "Ultimate Life Flask", "normal", **eq),
        _it("Golden Charm", "Charms", "Golden Charm", "magic", **eq),
        _it("Sapphire (joia)", "Jewels", "Sapphire", "rare", **eq),
    ]
    if area >= 65:
        itens += [_it("Waystone (Tier 15)", "Waystones", "Waystone (Tier 15)", "rare", tier_mapa=15, ilvl=il),
                  _it("Waystone (Tier 5)", "Waystones", "Waystone (Tier 5)", "normal", tier_mapa=5, ilvl=il)]
    for it in itens:
        it["area"] = area
        it.setdefault("ilvl", area)
    return itens


def desconhecido(v):
    """O item caiu na regra de 'item desconhecido' (sinal de filtro desatualizado) ou em regra nenhuma."""
    r = (v.get("regra") or "").lower()
    return (not v["casou"]) or "anyremaining" in r or "unknown" in r
