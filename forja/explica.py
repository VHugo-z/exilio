"""O "porquê" das passivas em português simples, e se combinam com a build do personagem.

Cada linha de passiva (em inglês, como vem da árvore) cai em um ou mais temas por palavra-chave.
O tema traz uma frase curta dizendo para que serve. A build é resumida pelos temas mais comuns
nas passivas que ela pega; uma linha "combina" quando o tema dela está entre esses.
"""
import re
from collections import Counter

# (tema, regex no texto em inglês, explicação)
TEMAS = [
    ("lacaios", r"\bminion", "Fortalece os seus lacaios (as criaturas que lutam por você)."),
    ("feitiços", r"\bspell", "Melhora as magias que você lança."),
    ("ataques", r"\battack|melee|\bstrike", "Melhora golpes com arma (ataques corpo a corpo ou à distância)."),
    ("projéteis", r"projectile|\barrow|\bbolt", "Melhora projéteis: flechas, virotes e magias que voam."),
    ("crítico", r"critical", "Golpe crítico é o acerto que causa dano extra; isso aumenta a chance ou o tamanho dele."),
    ("fogo", r"\bfire\b|ignite|burning", "Dano de fogo e queimadura (dano contínuo de fogo)."),
    ("gelo", r"\bcold\b|freeze|chill|frozen", "Dano de gelo, congelar e deixar inimigos lentos de frio."),
    ("raio", r"lightning|shock|electrocut", "Dano de raio e eletrificar (o inimigo leva mais dano)."),
    ("caos", r"\bchaos\b|poison|wither", "Dano de caos e veneno, que ignora parte das defesas."),
    ("físico", r"physical|bleed", "Dano físico e sangramento."),
    ("elemental", r"elemental damage|elemental ailment", "Vale para fogo, gelo e raio ao mesmo tempo."),
    ("afecções", r"ailment|\bstun|daze|heavy stun", "Efeitos que atrapalham o inimigo (atordoar, congelar, queimar...) ou te protegem deles."),
    ("vida", r"maximum life|\blife\b", "Mais vida: você aguenta mais dano antes de morrer."),
    ("escudo de energia", r"energy shield", "Escudo de energia: uma barreira que absorve dano antes da vida e se recarrega sozinha."),
    ("armadura", r"\barmour\b", "Armadura reduz o dano de golpes físicos."),
    ("evasão", r"evasion|deflect", "Evasão faz golpes inimigos errarem você."),
    ("bloqueio", r"\bblock", "Bloqueio anula golpes de vez em quando (precisa de escudo, em geral)."),
    ("resistências", r"resistance", "Resistência corta o dano daquele elemento. Na campanha ela cai a cada ato, então é sempre útil."),
    ("mana", r"\bmana\b", "Mana é o que as habilidades gastam; mais mana ou regeneração deixa você usar habilidades sem parar."),
    ("espírito", r"\bspirit\b", "Espírito é a reserva que mantém lacaios e auras ligados o tempo todo."),
    ("velocidade", r"attack speed|cast speed|movement speed|skill speed|action speed", "Fazer as coisas mais rápido: atacar, lançar ou andar."),
    ("área", r"area of effect|\bradius|presence", "Aumenta o tamanho das explosões e efeitos em área: acerta mais inimigos de uma vez."),
    ("duração", r"duration", "Efeitos duram mais tempo antes de acabar."),
    ("recarga", r"cooldown", "Habilidades com tempo de espera voltam mais rápido."),
    ("amuletos e frascos", r"\bflask|\bcharm", "Frascos (poções) e amuletos de cinto: curam ou protegem quando você precisa."),
    ("maldições", r"\bcurse|\bhex|\bmark\b", "Maldições e marcas enfraquecem inimigos."),
    ("totens", r"\btotem|\bballista", "Totens: estruturas que usam habilidades por você."),
    ("auras", r"\baura|\bherald|\bbuff", "Efeitos que ficam ligados e ajudam você (e aliados) o tempo todo."),
    ("atributos", r"strength|dexterity|intelligence|to all attributes|any attribute",
     "Atributos (força, destreza, inteligência) são exigidos para usar equipamentos e gemas melhores."),
    ("recuperação", r"leech|regenerat|recoup|recovery|recover", "Recuperar vida, mana ou escudo enquanto luta."),
    ("lentidão", r"\bslow|hinder|maim", "Deixa os inimigos mais lentos: você ganha tempo para atacar ou fugir."),
    ("acerto", r"accuracy", "Precisão faz seus ataques acertarem em vez de errar."),
    ("carga", r"\bcharges?\b|endurance|frenzy|power charge", "Cargas são bônus temporários que você acumula durante a luta."),
    ("armas", r"\bsword|\baxe|\bmace|\bspear|\bbow|crossbow|\bstaff|quarterstaff|\bwand|\bsceptre|\bdagger|\bclaw|\bflail|\bshield",
     "Só vale quando você usa esse tipo de arma ou escudo."),
    ("fúria", r"\brage\b", "Fúria se acumula ao bater e dá dano extra enquanto dura."),
    ("infusões", r"infusion", "Infusões elementais são orbes que você coleta e que fortalecem a próxima habilidade elemental."),
    ("remanescentes", r"remnant", "Remanescentes são restos que os inimigos deixam; ao pegar, você ganha um efeito."),
    ("combos", r"\bcombo", "Combo se acumula ao acertar golpes seguidos e libera habilidades mais fortes."),
    ("cegueira", r"\bblind", "Inimigos cegos erram mais os ataques em você."),
    ("exposição", r"exposure", "Exposição reduz a resistência do inimigo: ele leva mais dano desse elemento."),
    ("imobilizar", r"immobili|\bpin\b|\bpinned|\bfreeze buildup", "Prende o inimigo no lugar por um tempo."),
    ("esquiva", r"dodge roll", "A rolagem de esquiva (a cambalhota) vai mais longe ou fica melhor."),
    ("estandartes", r"\bbanner", "Estandartes são bandeiras que você finca e que dão bônus na área."),
    ("transformação", r"shapeshift|\bwerewolf|\bbear form|wyvern", "Vale enquanto você está transformado em fera."),
    ("gemas", r"quality of all skills|skill gem|level of all", "Deixa as suas habilidades (gemas) mais fortes."),
    ("equipamento", r"ring slot|\bslot\b", "Libera mais um espaço de equipamento."),
    ("volatilidade", r"volatility", "Volatilidade acumula e explode, causando dano em quem está perto."),
    ("glória", r"\bglory\b", "Glória se acumula lutando e libera habilidades especiais."),
    ("escuridão", r"darkness", "Escuridão é uma camada de proteção extra de algumas ascensões."),
    ("limite", r"\blimit\b|maximum number of|maximum stacks", "Aumenta quantos desses você pode ter ao mesmo tempo."),
    ("dano", r"\bdamage\b", "Mais dano: os inimigos morrem mais rápido."),
]
_RX = [(t, re.compile(rx, re.I), txt) for t, rx, txt in TEMAS]
GENERICOS = {"dano"}   # "damage" aparece em quase tudo; só vale se nada mais específico casar


def temas(linha):
    achados = [t for t, rx, _ in _RX if rx.search(linha)]
    especificos = [t for t in achados if t not in GENERICOS]
    return especificos or achados


def explicacao(linha):
    ts = temas(linha)
    if not ts:
        return ""
    por_tema = {t: txt for t, _, txt in _RX}
    return " ".join(por_tema[t] for t in ts[:2])


def perfil_da_build(arvore, sids, topo=5):
    """Temas mais comuns nas passivas de uma build (ou da árvore do personagem)."""
    c = Counter()
    for s in sids:
        n = arvore.nos.get(s)
        if not n or n.tipo in ("classe", "asc_inicio"):
            continue
        peso = 3 if n.tipo in ("notavel", "keystone") else 1
        for linha in n.stats:
            for t in set(temas(linha)):
                if t not in ("atributos",):
                    c[t] += peso
    return [t for t, q in c.most_common(topo) if q >= 3]


def combina(linha, perfil):
    """Temas da linha que estão entre os da build."""
    return [t for t in temas(linha) if t in perfil]
