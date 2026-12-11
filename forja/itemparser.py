"""Lê o texto que o PoE 2 copia com Ctrl+C / Ctrl+Alt+C (cópia avançada, com tiers)."""
import re
from dataclasses import dataclass, field

SEP = "--------"

RARIDADES = {
    "normal": "normal", "magic": "magico", "mágico": "magico", "magico": "magico",
    "rare": "raro", "raro": "raro", "unique": "unico", "único": "unico", "unico": "unico",
    "currency": "moeda", "moeda": "moeda", "gem": "gema", "gema": "gema",
    "divination card": "carta", "carta de adivinhação": "carta", "quest": "missao",
}
NOME_RARIDADE = {"normal": "Normal", "magico": "Mágico", "raro": "Raro", "unico": "Único",
                 "moeda": "Moeda", "gema": "Gema", "carta": "Carta", "missao": "Missão"}

# Classe do item (texto do jogo, inglês e português) -> categoria do site de trade
CLASSES = {
    "rings": "accessory.ring", "anéis": "accessory.ring", "aneis": "accessory.ring",
    "amulets": "accessory.amulet", "amuletos": "accessory.amulet",
    "belts": "accessory.belt", "cintos": "accessory.belt",
    "helmets": "armour.helmet", "elmos": "armour.helmet", "capacetes": "armour.helmet",
    "body armours": "armour.chest", "armaduras de corpo": "armour.chest", "armaduras corporais": "armour.chest",
    "gloves": "armour.gloves", "luvas": "armour.gloves",
    "boots": "armour.boots", "botas": "armour.boots",
    "shields": "armour.shield", "escudos": "armour.shield",
    "bucklers": "armour.buckler", "broquéis": "armour.buckler",
    "tower shields": "armour.shield", "crest shields": "armour.shield", "targes": "armour.shield",
    "traps": "weapon.trap", "armadilhas": "weapon.trap",
    "fishing rods": "weapon.rod", "varas de pesca": "weapon.rod",
    "map fragments": "map.fragment", "fragmentos de mapa": "map.fragment",
    "expedition logbook": "map.logbook", "expedition logbooks": "map.logbook",
    "pinnacle keys": "map.bosskey", "augment": "currency.socketable", "augments": "currency.socketable",
    "foci": "armour.focus", "focos": "armour.focus",
    "quivers": "armour.quiver", "aljavas": "armour.quiver",
    "claws": "weapon.claw", "garras": "weapon.claw",
    "daggers": "weapon.dagger", "adagas": "weapon.dagger",
    "one hand swords": "weapon.onesword", "espadas de uma mão": "weapon.onesword",
    "two hand swords": "weapon.twosword", "espadas de duas mãos": "weapon.twosword",
    "one hand axes": "weapon.oneaxe", "machados de uma mão": "weapon.oneaxe",
    "two hand axes": "weapon.twoaxe", "machados de duas mãos": "weapon.twoaxe",
    "one hand maces": "weapon.onemace", "maças de uma mão": "weapon.onemace",
    "two hand maces": "weapon.twomace", "maças de duas mãos": "weapon.twomace",
    "spears": "weapon.spear", "lanças": "weapon.spear",
    "flails": "weapon.flail", "manguais": "weapon.flail",
    "quarterstaves": "weapon.warstaff", "bastões": "weapon.warstaff",
    "talismans": "weapon.talisman", "talismãs": "weapon.talisman",
    "bows": "weapon.bow", "arcos": "weapon.bow",
    "crossbows": "weapon.crossbow", "bestas": "weapon.crossbow",
    "wands": "weapon.wand", "varinhas": "weapon.wand",
    "sceptres": "weapon.sceptre", "cetros": "weapon.sceptre",
    "staves": "weapon.staff", "cajados": "weapon.staff",
    "jewels": "jewel", "joias": "jewel", "jóias": "jewel",
    "life flasks": "flask.life", "frascos de vida": "flask.life",
    "mana flasks": "flask.mana", "frascos de mana": "flask.mana",
    "charms": "flask.charm", "amuletos de sorte": "flask.charm", "talismãs de sorte": "flask.charm",
    "waystones": "map.waystone", "pedras de caminho": "map.waystone",
    "tablet": "map.tablet", "tablets": "map.tablet", "precursor tablets": "map.tablet",
    "skill gems": "gem.activegem", "gemas de habilidade": "gem.activegem",
    "support gems": "gem.supportgem", "gemas de suporte": "gem.supportgem",
    "meta gems": "gem.metagem", "gemas meta": "gem.metagem",
    "runes": "currency.rune", "runas": "currency.rune",
    "soul cores": "currency.soulcore", "núcleos de alma": "currency.soulcore",
    "omen": "currency.omen", "omens": "currency.omen", "presságios": "currency.omen",
    "relics": "sanctum.relic", "relíquias": "sanctum.relic",
}

# rótulos do jogo em inglês e português
# nomes da 1.0 em português (o site de trade passou a chamar armadura de corpo de "Peitoral", charm de "Patuá"…)
CLASSES.update({
    "peitorais": "armour.chest", "armaduras": "armour.chest", "patuás": "flask.charm", "patuas": "flask.charm",
    "pedras guia": "map.waystone", "pedras-guia": "map.waystone", "tábuas": "map.tablet",
    "diários de bordo": "map.logbook", "aprimoramentos": "currency.socketable", "ídolos": "currency.idol",
    "idols": "currency.idol", "varas de pescar": "weapon.rod",
})
_CATEG_NORM = {}   # nome normalizado -> categoria (preenchido com as categorias oficiais do site de trade)


def _normalizar_classe(t):
    """'Peitorais' -> 'peitoral', 'Pedras Guia' -> 'pedra guia', 'Espadas de Uma Mão' -> 'espada de uma mao'."""
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")
    out = []
    for w in t.split():
        for fim, troca in (("ais", "al"), ("eis", "el"), ("oes", "ao"), ("aes", "ao"), ("ns", "m"),
                           ("ies", "y"), ("ves", "f"), ("res", "r"), ("zes", "z"), ("s", "")):
            if len(w) > 3 and w.endswith(fim):
                w = w[: -len(fim)] + troca
                break
        out.append(w)
    return " ".join(out)


def registrar_categorias(opcoes):
    """opcoes: [(id da categoria, texto)] das categorias do site de trade (qualquer idioma)."""
    for cid, txt in opcoes:
        if cid and txt and "." in cid and cid != "map.barya":   # "Moeda" (barya) confundiria com moedas
            _CATEG_NORM.setdefault(_normalizar_classe(txt), cid)
    for nome, cid in CLASSES.items():
        _CATEG_NORM.setdefault(_normalizar_classe(nome), cid)


def categoria_da_classe(classe):
    c = (classe or "").strip().lower()
    if c in CLASSES:
        return CLASSES[c]
    if not _CATEG_NORM:
        registrar_categorias([])
    return _CATEG_NORM.get(_normalizar_classe(c))


R_CLASSE = re.compile(r"^(?:Item Class|Classe do Item|Classe de Item)\s*:\s*(.+)$", re.I)
R_RARIDADE = re.compile(r"^(?:Rarity|Raridade)\s*:\s*(.+)$", re.I)
R_ILVL = re.compile(r"^(?:Item Level|Nível do Item|Nível de Item)\s*:\s*(\d+)", re.I)
R_NIVEL = re.compile(r"^(?:Level|Nível)\s*:\s*(\d+)", re.I)
R_QUAL = re.compile(r"^(?:Quality|Qualidade)[^:]*:\s*\+?(\d+)%", re.I)
R_PILHA = re.compile(r"^(?:Stack Size|Tamanho da Pilha|Tamanho do Monte)\s*:\s*([\d.,]+)\s*/", re.I)
R_TIER_MAPA = re.compile(r"^(?:Waystone Tier|Tier da Pedra|Grau da Pedra)[^:]*:\s*(\d+)", re.I)
R_CORROMPIDO = re.compile(r"^(?:Corrupted|Corrompido|Corrompida)$", re.I)
# aviso que o jogo põe no topo quando o personagem não pode usar o item (1.0)
R_NAO_USA = re.compile(r"^(?:You cannot use this item|Você não pode usar este item)", re.I)
R_NAO_ID = re.compile(r"^(?:Unidentified|Não Identificado|Não identificado|Não Identificada)$", re.I)
R_CABECALHO = re.compile(r"^\{\s*(.+?)\s*\}$")
R_TIER = re.compile(r"\((?:Tier|Grau|Nível)\s*:\s*(\d+)\)", re.I)
R_RANK = re.compile(r"\((?:Rank|Posição)\s*:\s*(\d+)\)", re.I)
R_NOME_MOD = re.compile(r'"([^"]+)"')
R_SUFIXO_LINHA = re.compile(
    r"\s*\((implicit|implícito|rune|runa|crafted|criado|enchant|encantamento|fractured|fraturado|"
    r"desecrated|profanado|augmented|aumentado|unmet)\)\s*$", re.I)
NUMS = re.compile(r"(\d+(?:\.\d+)?)(?:\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\))?")

TIPO_SUFIXO = {"implicit": "implicit", "implícito": "implicit", "rune": "rune", "runa": "rune",
               "crafted": "crafted", "criado": "crafted", "enchant": "enchant", "encantamento": "enchant",
               "fractured": "fractured", "fraturado": "fractured", "desecrated": "desecrated",
               "profanado": "desecrated"}


@dataclass
class Mod:
    texto: str                 # linha como aparece no item
    tipo: str = "explicit"     # explicit | implicit | rune | enchant | fractured | desecrated | crafted
    afixo: str = ""            # prefixo | sufixo | ""
    tier: int | None = None
    nome: str = ""
    tags: str = ""
    valores: list = field(default_factory=list)
    stat_id: str | None = None
    texto_en: str = ""

    @property
    def valor(self):
        if not self.valores:
            return None
        return sum(self.valores) / len(self.valores)


@dataclass
class Item:
    texto: str
    classe: str = ""
    categoria: str | None = None
    raridade: str = ""
    nome: str = ""
    base: str = ""
    ilvl: int | None = None
    nivel_gema: int | None = None
    qualidade: int | None = None
    pilha: float | None = None
    tier_mapa: int | None = None
    corrompido: bool = False
    identificado: bool = True
    idioma: str = "en"
    avancado: bool = False
    mods: list = field(default_factory=list)

    @property
    def titulo(self):
        return self.nome or self.base

    @property
    def subtitulo(self):
        partes = []
        if self.nome and self.base:
            partes.append(self.base)
        partes.append(NOME_RARIDADE.get(self.raridade, self.raridade.title()))
        if self.ilvl:
            partes.append(f"ilvl {self.ilvl}")
        if self.nivel_gema:
            partes.append(f"nível {self.nivel_gema}")
        if self.qualidade:
            partes.append(f"{self.qualidade}% qual.")
        if self.corrompido:
            partes.append("corrompido")
        if not self.identificado:
            partes.append("não identificado")
        return " · ".join(partes)

    def eh_equipamento(self):
        return bool(self.categoria) and self.categoria.split(".")[0] in ("weapon", "armour", "accessory", "jewel", "flask")


def parece_item(txt):
    if not txt or SEP not in txt:
        return False
    primeira = txt.strip().splitlines()[0]
    return bool(R_CLASSE.match(primeira) or R_RARIDADE.match(primeira))


def ler(txt):
    txt = txt.replace("\r\n", "\n").strip()
    linhas0 = txt.split("\n")
    if not linhas0 or not (R_CLASSE.match(linhas0[0]) or R_RARIDADE.match(linhas0[0])):
        return None
    secoes = [[l.strip() for l in s.strip().split("\n") if l.strip() and not R_NAO_USA.match(l.strip())]
              for s in txt.split(SEP)]
    secoes = [s for s in secoes if s]
    it = Item(texto=txt)
    it.idioma = "pt" if re.match(r"^(Classe|Raridade)", linhas0[0]) else "en"
    it.avancado = "{" in txt and "}" in txt

    cab = secoes[0]
    resto_cab = []
    for l in cab:
        m = R_CLASSE.match(l)
        if m:
            it.classe = m.group(1).strip()
            continue
        m = R_RARIDADE.match(l)
        if m:
            it.raridade = RARIDADES.get(m.group(1).strip().lower(), m.group(1).strip().lower())
            continue
        resto_cab.append(l)
    if len(resto_cab) >= 2:
        it.nome, it.base = resto_cab[0], resto_cab[1]
    elif resto_cab:
        it.base = resto_cab[0]
    it.categoria = categoria_da_classe(it.classe)
    if it.categoria is None:
        cl = it.classe.lower()
        if "gem" in cl:
            it.categoria = "gem"
        elif "currency" in cl or "moeda" in cl or "stackable" in cl or "empilh" in cl:
            it.categoria = "currency"

    # propriedades
    inicio_mods = None
    for i, sec in enumerate(secoes[1:], start=1):
        for l in sec:
            if (m := R_ILVL.match(l)):
                it.ilvl = int(m.group(1))
                inicio_mods = i + 1
            elif (m := R_QUAL.match(l)):
                it.qualidade = int(m.group(1))
            elif (m := R_PILHA.match(l)):
                it.pilha = float(m.group(1).replace(".", "").replace(",", ""))
            elif (m := R_TIER_MAPA.match(l)):
                it.tier_mapa = int(m.group(1))
            elif R_CORROMPIDO.match(l):
                it.corrompido = True
            elif R_NAO_ID.match(l):
                it.identificado = False
    if it.raridade == "gema" or (it.categoria or "").startswith("gem"):
        for l in secoes[1] if len(secoes) > 1 else []:
            if (m := R_NIVEL.match(l)):
                it.nivel_gema = int(m.group(1))
                break

    if inicio_mods is None:
        return it

    # mods
    for sec in secoes[inicio_mods:]:
        ctx = None
        for l in sec:
            m = R_CABECALHO.match(l)
            if m:
                ctx = _ler_cabecalho(m.group(1))
                continue
            if R_CORROMPIDO.match(l) or R_NAO_ID.match(l):
                continue
            if l.startswith("(") and l.endswith(")"):   # textos de ajuda entre parênteses
                continue
            mod = _ler_linha(l, ctx)
            if mod:
                it.mods.append(mod)
    return it


def _ler_cabecalho(h):
    hl = h.lower()
    ctx = {"tipo": "explicit", "afixo": "", "tier": None, "nome": "", "tags": ""}
    if "implicit" in hl or "implícito" in hl:
        ctx["tipo"] = "implicit"
    elif "rune" in hl or "runa" in hl:
        ctx["tipo"] = "rune"
    elif "enchant" in hl or "encant" in hl:
        ctx["tipo"] = "enchant"
    elif "desecrated" in hl or "profanad" in hl:
        ctx["tipo"] = "desecrated"
    if "prefix" in hl:
        ctx["afixo"] = "prefixo"
    elif "suffix" in hl or "sufixo" in hl:
        ctx["afixo"] = "sufixo"
    if "fractured" in hl or "fraturad" in hl:
        ctx["tipo"] = "fractured"
    if (m := R_TIER.search(h)) or (m := R_RANK.search(h)):
        ctx["tier"] = int(m.group(1))
    if (m := R_NOME_MOD.search(h)):
        ctx["nome"] = m.group(1)
    if "—" in h:
        ctx["tags"] = h.split("—", 1)[1].strip()
    elif " - " in h:
        ctx["tags"] = h.rsplit(" - ", 1)[1].strip()
    return ctx


def _ler_linha(l, ctx):
    tipo = ctx["tipo"] if ctx else "explicit"
    m = R_SUFIXO_LINHA.search(l)
    if m:
        marca = m.group(1).lower()
        if marca in TIPO_SUFIXO:
            tipo = TIPO_SUFIXO[marca]
        l = l[: m.start()].rstrip()
    if not l:
        return None
    valores = []
    for m in NUMS.finditer(l):
        v = float(m.group(1))
        if m.start() > 0 and l[m.start() - 1] == "-":
            v = -v
        valores.append(v)
    mod = Mod(texto=l, tipo=tipo, valores=valores)
    if ctx:
        mod.afixo, mod.tier, mod.nome, mod.tags = ctx["afixo"], ctx["tier"], ctx["nome"], ctx["tags"]
    return mod
