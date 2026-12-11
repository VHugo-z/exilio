"""'É bom para a minha build?' sem IA: decide com o que o app já sabe.

Usa o que a build seguida pede em cada espaço (foco), o item salvo como equipado, a classe (atributos e defesa),
o nível do personagem e o preço de mercado. Devolve markdown; os trechos que vêm da build vão entre ⟦ ⟧ para
o app pintar de dourado, igual à resposta do conselheiro.
"""
import re

from .foco import NOME, RX_ITEM
from .itemparser import ler

# atributos de cada classe base e a defesa que eles dão (força = armadura, destreza = evasão, inteligência = escudo)
ATRIB_CLASSE = {
    "Warrior": ("forca",), "Marauder": ("forca",), "Templar": ("forca", "inteligencia"),
    "Duelist": ("forca", "destreza"), "Mercenary": ("forca", "destreza"), "Ranger": ("destreza",),
    "Huntress": ("destreza",), "Shadow": ("destreza", "inteligencia"), "Monk": ("destreza", "inteligencia"),
    "Sorceress": ("inteligencia",), "Witch": ("inteligencia",), "Druid": ("forca", "inteligencia"),
}
DEFESA_ATRIB = {"forca": "armadura", "destreza": "evasao", "inteligencia": "es"}
NOME_ATRIB = {"forca": "Força", "destreza": "Destreza", "inteligencia": "Inteligência"}
NOME_DEF = {"armadura": "armadura", "evasao": "evasão", "es": "escudo de energia"}
R_DEF = {"armadura": r"^(armadura|armour)\s*:", "evasao": r"^(evas[aã]o|evasion( rating)?)\s*:",
         "es": r"^(escudo de energia|energy shield)\s*:"}
R_REQ = {"forca": r"^(for[cç]a|str(ength)?)\s*:\s*(\d+)", "destreza": r"^(destreza|dex(terity)?)\s*:\s*(\d+)",
         "inteligencia": r"^(intelig[eê]ncia|int(elligence)?)\s*:\s*(\d+)"}
R_REQ_NIVEL = r"^(n[ií]vel|level)\s*:\s*(\d+)"


def _secoes(item):
    return [[l.strip() for l in s.strip().split("\n") if l.strip()] for s in item.texto.replace("\r\n", "\n").split("--------")]


def defesas(item):
    """Tipos de defesa da base do item: {'armadura', 'evasao', 'es'}."""
    out = set()
    for sec in _secoes(item)[1:3]:
        for l in sec:
            for k, rx in R_DEF.items():
                if re.match(rx, l, re.I):
                    out.add(k)
    return out


def requisitos(item):
    """({'forca': 8, ...}, nivel ou None)."""
    attrs, nivel = {}, None
    for sec in _secoes(item):
        if not sec or not re.match(r"(?i)(requisitos|requirements|requer)", sec[0]):
            continue
        for l in sec[1:] + ([sec[0].split(":", 1)[1]] if ":" in sec[0] else []):
            l = l.strip()
            if (m := re.match(R_REQ_NIVEL, l, re.I)):
                nivel = int(m.group(2))
            for k, rx in R_REQ.items():
                if (m := re.match(rx, l, re.I)):
                    attrs[k] = int(m.group(3))
    return attrs, nivel


def _bate(item, g):
    return [m for m in item.mods if RX_ITEM[g].search(f"{m.texto} {m.texto_en or ''}")]


def _valor(mods):
    return sum(abs(m.valor or 0) for m in mods)


def pontos(item, grupos):
    """(quantos grupos da build o item tem, {grupo: soma dos valores})."""
    vals = {g: _valor(_bate(item, g)) for g in grupos if _bate(item, g)}
    return len(vals), vals


def _fmt_ex(ex, taxas):
    from .pricer import fmt_ex
    return fmt_ex(ex, taxas or {})


def analisar(item, slot, foco_slot, foco_todos, equipado_txt, classe, nome_classe_pt, nivel_pers, res=None):
    """Markdown com o veredito: vale equipar? vale vender?"""
    grupos = (foco_slot or {}).get("grupos") or []
    attrs_classe = ATRIB_CLASSE.get(classe or "", ())
    defs_build = {g for f in (foco_todos or {}).values() for g in f.get("grupos", []) if g in ("armadura", "evasao", "es")}
    defs_build |= {DEFESA_ATRIB[a] for a in attrs_classe}
    quem = nome_classe_pt or "sua classe"
    linhas, contra, a_favor = [], 0, 0

    # 1. o que a build pede neste espaço
    n, vals = pontos(item, grupos)
    if grupos:
        tem = [NOME[g] for g in grupos if g in vals]
        falta = [NOME[g] for g in grupos if g not in vals]
        linhas.append(f"- **O que a build pede aqui:** tem {n} de {len(grupos)}"
                      + (f" ({', '.join(tem)})" if tem else "") + ". "
                      + (f"Falta: ⟦{', '.join(falta)}⟧." if falta else "⟦tem tudo o que a build pede neste espaço⟧."))
    else:
        linhas.append("- **O que a build pede aqui:** o guia não diz, então comparo só defesas e requisitos.")

    # 2. defesa da base contra a defesa da classe/build
    d_item = defesas(item)
    if d_item and defs_build:
        if d_item & defs_build:
            a_favor += 1
            linhas.append(f"- **Base:** {', '.join(NOME_DEF[d] for d in sorted(d_item))}: "
                          f"⟦combina com {quem}, que vai de {', '.join(NOME_DEF[d] for d in sorted(defs_build))}⟧.")
        else:
            contra += 1
            linhas.append(f"- **Base:** só {', '.join(NOME_DEF[d] for d in sorted(d_item))}, mas "
                          f"⟦{quem} vai de {', '.join(NOME_DEF[d] for d in sorted(defs_build))}⟧.")

    # 3. requisitos
    req, req_nivel = requisitos(item)
    fora = [a for a in req if attrs_classe and a not in attrs_classe and req[a] > 15]
    if req_nivel and nivel_pers and req_nivel > nivel_pers:
        contra += 1
        linhas.append(f"- **Requisito:** pede nível {req_nivel} e você está no {nivel_pers}: ainda não dá para usar.")
    if fora:
        contra += 1
        linhas.append(f"- **Requisito:** pede {', '.join(f'{NOME_ATRIB[a]} {req[a]}' for a in fora)}, "
                      f"e ⟦{quem} não costuma subir {', '.join(NOME_ATRIB[a] for a in fora)}⟧.")

    # 4. comparação com o equipado
    eq = ler(equipado_txt) if equipado_txt else None
    upgrade = None
    if eq:
        ne, vals_eq = pontos(eq, grupos)
        ganha = [NOME[g] for g in grupos if vals.get(g, 0) > vals_eq.get(g, 0)]
        perde = [NOME[g] for g in grupos if vals_eq.get(g, 0) > vals.get(g, 0)]
        if n > ne or (n == ne and len(ganha) > len(perde)):
            upgrade = True
        elif n < ne or len(perde) > len(ganha):
            upgrade = False
        txt = f"- **Contra o seu {eq.nome or eq.base} (equipado):** {n} contra {ne} do que a build pede."
        if ganha:
            txt += f" Melhora: {', '.join(ganha)}."
        if perde:
            txt += f" Piora: {', '.join(perde)}."
        linhas.append(txt)
    elif slot:
        linhas.append(f"- **Equipado:** não tenho o seu item de {slot} salvo. Salve-o (Ctrl+D nele e "
                      "“Salvar como equipado”) para eu comparar.")

    # 5. veredito de equipar
    if req_nivel and nivel_pers and req_nivel > nivel_pers:
        equipar = f"**Guarde para depois:** só dá para usar no nível {req_nivel}."
    elif upgrade is True and contra == 0:
        equipar = "**Vale equipar:** é melhor que o que você usa."
    elif upgrade is True:
        equipar = "**Pode valer equipar:** tem mais do que a build pede, mas veja os pontos contra acima."
    elif upgrade is False:
        equipar = "**Não vale equipar:** o seu item atual é melhor para a build."
    elif eq:
        equipar = "**Parecido com o seu:** troque só se a defesa ou os valores forem maiores."
    elif grupos and n >= max(1, len(grupos) // 2) and contra == 0:
        equipar = "**Bom candidato:** tem boa parte do que a build pede."
    elif grupos and n >= max(1, len(grupos) // 2):
        equipar = "**Serve por enquanto:** tem o que a build pede, mas veja os pontos contra abaixo."
    elif grupos and n == 0:
        equipar = "**Não serve para a build:** não tem nada do que ela pede neste espaço."
    else:
        equipar = "**Talvez:** depende do que você usa hoje neste espaço."

    # 6. veredito de venda
    vender = ""
    if res is not None and getattr(res, "tipico_ex", None) is not None:
        ex = res.tipico_ex
        if ex >= 5 and upgrade is True:
            vender = (f"**Vale ~{_fmt_ex(ex, res.taxas)}** no mercado de jogadores, mas como é upgrade, "
                      "use. Venda quando achar algo melhor.")
        elif ex >= 5:
            vender = f"**Vale vender:** itens parecidos saem por ~{_fmt_ex(ex, res.taxas)} no mercado de jogadores."
        elif ex >= 1:
            vender = f"**Vende barato:** ~{_fmt_ex(ex, res.taxas)}. Só compensa anunciar se não for usar."
        else:
            vender = "**Não vale anunciar:** vale menos de 1 ex. Se não for usar, venda ao vendedor do jogo (NPC)."
    elif res is not None:
        vender = "**Venda:** ninguém vende algo parecido, então o preço é incerto. Se não for usar, anuncie e veja se aparece oferta."
    else:
        vender = "**Venda:** clique em Buscar para eu ver o preço no mercado."

    return (f"{equipar}\n\n{vender}\n\nPor quê:\n\n" + "\n".join(linhas)
            + "\n\n_Análise sem IA, feita com a build seguida, a sua classe, o seu item equipado e o mercado._")


def comparar(a, b, foco_slot, classe, nome_classe_pt):
    """Markdown: qual dos dois é melhor para a build (sem IA)."""
    grupos = (foco_slot or {}).get("grupos") or []
    attrs_classe = ATRIB_CLASSE.get(classe or "", ())
    defs_build = {DEFESA_ATRIB[x] for x in attrs_classe}
    quem = nome_classe_pt or "sua classe"
    na, va = pontos(a, grupos)
    nb, vb = pontos(b, grupos)
    pa = na * 10 + sum(1 for g in grupos if va.get(g, 0) > vb.get(g, 0))
    pb = nb * 10 + sum(1 for g in grupos if vb.get(g, 0) > va.get(g, 0))
    linhas = [f"- **O que a build pede:** A tem {na}, B tem {nb} de {len(grupos)}."] if grupos else []
    for nome, it in (("A", a), ("B", b)):
        d = defesas(it)
        if d and defs_build:
            bom = bool(d & defs_build)
            pa += (nome == "A") * (3 if bom else -3)
            pb += (nome == "B") * (3 if bom else -3)
            linhas.append(f"- **{nome}:** base de {', '.join(NOME_DEF[x] for x in sorted(d))}"
                          + (f", ⟦combina com {quem}⟧." if bom else f", mas ⟦{quem} vai de "
                             f"{', '.join(NOME_DEF[x] for x in sorted(defs_build))}⟧."))
        req, _ = requisitos(it)
        fora = [x for x in req if attrs_classe and x not in attrs_classe and req[x] > 15]
        if fora:
            pa -= (nome == "A") * 3
            pb -= (nome == "B") * 3
            linhas.append(f"- **{nome}:** pede {', '.join(f'{NOME_ATRIB[x]} {req[x]}' for x in fora)}, "
                          f"⟦que {quem} não costuma subir⟧.")
    if pa == pb:
        cab = "**Empate:** os dois têm o mesmo do que a build pede. Fique com o de valores maiores."
    else:
        cab = f"**Melhor: {'A' if pa > pb else 'B'}**"
    return cab + "\n\nPor quê:\n\n" + "\n".join(linhas) + "\n\n_Comparação sem IA, feita com a build seguida e a sua classe._"
