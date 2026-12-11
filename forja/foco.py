"""O que a build quer em cada espaço de equipamento.

Os itens do guia (Maxroll) vêm com os modificadores em ids internos ("local physical damage +%");
aqui eles viram grupos em português ("Dano físico na arma") e são comparados com o item que você usa."""
import re

from .itemparser import ler

# (id, nome em português, regex no id interno do guia, regex no texto do mod do item: inglês e português)
GRUPOS = [
    # frascos e charms primeiro: os ids deles citam vida, mana e escudo de energia, mas são do frasco
    ("frasco", "frasco (recuperação, duração e cargas)", r"flask", r"flask|frasco|charges|cargas|recover"),
    ("charm", "charm (duração e efeito)", r"charm", r"charm|duration|dura[cç][aã]o"),
    ("dano_fis_arma", "dano físico da arma (dano adicionado e % aumentado)",
     r"local (minimum |maximum )?added physical|local physical damage", r"physical damage|dano f[ií]sico"),
    ("dano_elem_arma", "dano elemental adicionado na arma",
     r"local (minimum |maximum )?added (fire|cold|lightning)", r"adds .* (fire|cold|lightning) damage|adiciona .*(fogo|gelo|frio|raio)"),
    ("dano_caos_arma", "dano de caos na arma", r"local .*added .*chaos", r"chaos damage|dano de caos"),
    ("dano_ataque", "dano adicionado a ataques", r"^attack (minimum |maximum )?added",
     r"to attacks|a ataques|aos ataques"),
    ("dano_geral", "dano aumentado da sua skill", r"damage \+% with|^damage \+%|damaging ailment|withered",
     r"increased .*damage|dano aumentado|de dano"),
    ("vel_ataque", "velocidade de ataque", r"attack speed", r"attack speed|velocidade de ataque"),
    ("vel_conj", "velocidade de conjuração", r"cast speed", r"cast speed|velocidade de conjura"),
    ("critico", "acerto crítico (chance e bônus)", r"critical strike", r"critical|cr[ií]tico"),
    ("nivel_gema", "nível das gemas de habilidade", r"skill gem level", r"level of all|n[ií]vel de todas"),
    ("projeteis", "flechas/projéteis adicionais", r"additional (arrows|projectile)|arrows (fork|always pierce)",
     r"additional (arrow|projectile)|flecha|proj[eé]te"),
    ("veneno_caos", "veneno/dano de caos", r"poison|gain as chaos|convert to chaos|chaos damage can",
     r"poison|veneno|as extra chaos|como caos"),
    ("vida", "vida máxima", r"maximum life", r"maximum life|vida m[aá]xima"),
    ("mana", "mana máxima", r"maximum mana", r"maximum mana|mana m[aá]xima"),
    ("es", "escudo de energia", r"energy shield", r"energy shield|escudo de energia"),
    ("evasao", "evasão", r"evasion", r"evasion|evas[aã]o"),
    ("armadura", "armadura", r"armour", r"armour|armadura"),
    ("resist", "resistências (fogo, frio, raio, caos)", r"resistance|resist all",
     r"resistance|resist[eê]ncia"),
    ("movimento", "velocidade de movimento", r"movement velocity", r"movement speed|velocidade de movimento"),
    ("destreza", "destreza", r"additional dexterity|all attributes", r"dexterity|destreza|all attributes|todos os atributos"),
    ("forca", "força", r"additional strength|all attributes", r"strength|for[cç]a|all attributes|todos os atributos"),
    ("inteligencia", "inteligência", r"additional intelligence|all attributes",
     r"intelligence|intelig[eê]ncia|all attributes|todos os atributos"),
    ("espirito", "espírito", r"spirit", r"spirit|esp[ií]rito"),
    ("lacaios", "lacaios (dano e nível)", r"minion|puppet|undead", r"minion|lacaio"),
    ("bloqueio", "bloqueio", r"block chance", r"block|bloqueio"),
    ("sanguessuga", "roubo de vida/mana", r"leech", r"leech|drenad|roubo"),
    ("raridade", "raridade de itens encontrados", r"item found rarity", r"rarity of items|raridade de itens"),
]
DANO = {"dano_fis_arma", "dano_elem_arma", "dano_caos_arma", "dano_ataque", "dano_geral", "vel_ataque", "vel_conj",
        "critico", "nivel_gema", "projeteis", "veneno_caos", "lacaios"}
DEFESA = {"vida", "mana", "es", "evasao", "armadura", "resist", "bloqueio", "movimento"}
ARMAS = {"Arma principal", "Arma secundária / Escudo"}


def _grupos_do_guia(texto_item):
    """Grupos (em ordem) dos modificadores que o item do guia tem."""
    achados = []
    for linha in texto_item.split("\n")[3:]:
        chave = linha.rsplit(":", 1)[0].lower()
        if "implicit" in chave or "dummy" in chave or "passive hash" in chave:
            continue   # vem da base do item, não é algo a procurar
        for gid, _, rx, _ in GRUPOS:
            if re.search(rx, chave) and gid not in achados:
                achados.append(gid)
                break
    return achados


def _juntar(nomes):
    nomes = list(nomes)
    if len(nomes) <= 1:
        return "".join(nomes)
    return ", ".join(nomes[:-1]) + " e " + nomes[-1]


NOME = {g[0]: g[1] for g in GRUPOS}
RX_ITEM = {g[0]: re.compile(g[3], re.I) for g in GRUPOS}


def foco_por_slot(perfil_build):
    """{slot: {'grupos': [...], 'unico': nome|None, 'frase': texto}} para os itens do perfil da build."""
    res = {}
    for it in (perfil_build or {}).get("itens", []):
        slot = it.get("slot")
        if not slot or slot in res:
            continue
        grupos = _grupos_do_guia(it.get("texto", ""))
        unico = it.get("titulo") if it.get("raridade") == "unique" and it.get("titulo") else None
        res[slot] = {"grupos": grupos, "unico": unico, "frase": frase(slot, grupos, unico)}
    return res


def frase(slot, grupos, unico=None):
    dano = [NOME[g] for g in grupos if g in DANO]
    defesa = [NOME[g] for g in grupos if g in DEFESA]
    outros = [NOME[g] for g in grupos if g not in DANO and g not in DEFESA]
    partes = []
    if unico:
        partes.append(f"A build usa o único {unico} aqui.")
    if slot in ARMAS and dano:
        partes.append(f"Foque em conseguir mais dano nesta arma: {_juntar(dano)}.")
        if defesa or outros:
            partes.append(f"Se der, também: {_juntar(defesa + outros)}.")
    elif dano and not defesa:
        partes.append(f"Foque em dano: {_juntar(dano)}.")
        if outros:
            partes.append(f"Também ajuda: {_juntar(outros)}.")
    elif defesa or dano or outros:
        prior = defesa + outros
        partes.append(f"Foque em {_juntar(prior)}." if prior else "")
        if dano:
            partes.append(f"Dano que também ajuda aqui: {_juntar(dano)}.")
    return " ".join(p for p in partes if p) or "O guia não diz quais modificadores procurar neste espaço."


def comparar(texto_item, grupos):
    """(tem, falta) — quais grupos desejados o item salvo já tem."""
    it = ler(texto_item) if texto_item else None
    if not it:
        return [], list(grupos)
    linhas = " | ".join(f"{m.texto} {m.texto_en}" for m in it.mods)
    tem = [g for g in grupos if RX_ITEM[g].search(linhas)]
    return tem, [g for g in grupos if g not in tem]


def resumo_comparacao(texto_item, grupos):
    tem, falta = comparar(texto_item, grupos)
    t = []
    if tem:
        t.append("Seu item já tem: " + _juntar(NOME[g] for g in tem) + ".")
    if falta:
        t.append("Falta: " + _juntar(NOME[g] for g in falta) + ".")
    return " ".join(t)


def html_comparacao(texto_item, grupos, verde="#8fc46f", falta_cor="#e0a050", quem="Seu item"):
    tem, falta = comparar(texto_item, grupos)
    t = []
    if tem:
        t.append(f"<span style='color:{verde}'>{quem} já tem: {_juntar(NOME[g] for g in tem)}.</span>")
    if falta:
        t.append(f"<span style='color:{falta_cor}'>Falta: {_juntar(NOME[g] for g in falta)}.</span>")
    return " ".join(t)
