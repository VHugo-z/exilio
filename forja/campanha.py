"""Bônus permanentes da campanha por área, e o que cada personagem já pegou (pelo Client.txt).

Fontes: Guides of Exile, Exile Companion, PoE2Dex e LootTier (dez/2026, antes da 1.0).
Onde as fontes discordam, a entrada vem com `incerto`. Os Atos 5 e 6 da 1.0 ainda não têm dados
confiáveis: o app aprende sozinho, guardando toda recompensa que o jogo registra numa área que
não está nesta lista (veja `aprendidas`).
"""
import re
import unicodedata

from .base import PASTA_DADOS, gravar_json, ler_json
import os

ARQ_APRENDIDAS = os.path.join(PASTA_DADOS, "campanha_aprendida.json")

# tipo: pontos, espirito, resist, vida, escolha, ascensao, outro
# ids: códigos de área do jogo (G1_2…) já vistos no log; nomes: em inglês e português
# marca: regex no texto que o jogo escreve ao dar a recompensa (para saber se o personagem já pegou)
E = lambda **k: k
BONUS = [
    # ---------------- Ato 1
    E(ato=1, ids=["G1_2"], nomes=["Clearfell", "Clareira Queda"], fonte="Beira of the Rotten Pack (chefe opcional)",
      recompensa="+10% de resistência a frio", como="Derrube a Beira e use a Head of the Winter Wolf no inventário.",
      tipo="resist", marca=r"Cold Resistance|Resist[êe]ncia a Frio"),
    E(ato=1, ids=["G1_11"], nomes=["Hunting Grounds", "Campos de Caça"], fonte="The Crowbell (chefe opcional)",
      recompensa="+2 pontos de passiva", como="Derrube o Crowbell: ele dropa um Book of Specialisation.",
      tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    E(ato=1, ids=["G1_12"], nomes=["Freythorn"], fonte="The King in the Mists",
      recompensa="+30 de Espírito", como="Ative os 3 altares de ritual e o altar grande para chamar o chefe; use a Gembloom Skull.",
      tipo="espirito", marca=r"Spirit|Esp[íi]rito"),
    E(ato=1, ids=["G1_13_1"], nomes=["Ogham Farmlands", "Fazendas de Ogham"], fonte="Una's Lute (numa cabana)",
      recompensa="+2 pontos de passiva", como="Pegue o alaúde e entregue para a Una no acampamento.",
      tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    E(ato=1, ids=["G1_15"], nomes=["Ogham Manor", "Mansão de Ogham"], fonte="Candlemass, the Living Rite (1º andar)",
      recompensa="+20 de vida máxima", como="Derrube a Candlemass e use a Candlemass' Essence.",
      tipo="vida", marca=r"maximum Life|Vida m[áa]xima"),
    # ---------------- Ato 2
    E(ato=2, ids=["G2_2"], nomes=["Traitor's Passage", "Passagem do Traidor"], fonte="Balbala, the Traitor",
      recompensa="Libera a Trial of the Sekhemas (ascensão)", como="Balbala dropa a Balbala's Barya, a chave da prova.",
      tipo="ascensao", marca=None),
    E(ato=2, ids=["G2_13"], nomes=["Trial of the Sekhemas", "Provação das Sekhemas"], fonte="Trial of the Sekhemas",
      recompensa="2 pontos de ascensão (escolhe a ascensão)", como="A Honra é a sua vida aqui: cura normal não recupera.",
      tipo="ascensao", marca=None),
    E(ato=2, ids=["G2_4_1"], nomes=["Keth"], fonte="Kabala, Constrictor Queen (na arena do fosso)",
      recompensa="+2 pontos de passiva", como="Derrube a Kabala: ela dropa o livro.",
      tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    E(ato=2, ids=["G2_6"], nomes=["Valley of the Titans", "Vale dos Titãs"], fonte="Altar dos relicários",
      recompensa="+1 espaço de amuleto (charm) e um bônus à escolha (cargas ou duração dos amuletos)",
      como="Coloque a Kabala Clan Relic e a Sun Clan Relic no altar. A escolha pode ser trocada depois no altar.",
      tipo="escolha", marca=r"\[Charm\] Slot|espa[çc]o de amuleto",
      incerto="Uma fonte diz que a escolha é cargas ou 15% de recuperação de mana dos frascos."),
    E(ato=2, ids=["G2_8"], nomes=["Deshar"], fonte="The Final Letter (nos corpos caídos)",
      recompensa="+2 pontos de passiva", como="Entregue a carta ao Shambrin. Só aparece depois das três missões do deserto.",
      tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    E(ato=2, ids=["G2_9_2"], nomes=["The Spires of Deshar", "Pináculos de Deshar"], fonte="Santuário das Sisters of Garukhan",
      recompensa="+10% de resistência a raios", como="Santuário dourado numa plataforma lateral.",
      tipo="resist", marca=r"Lightning Resistance|Resist[êe]ncia a Raios"),
    # ---------------- Ato 3
    E(ato=3, ids=["G3_3"], nomes=["Jungle Ruins", "Ruínas da Selva"], fonte="Mighty Silverfist (chefe opcional)",
      recompensa="+2 pontos de passiva", como="Derrube o Silverfist: ele dropa o livro.",
      tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    E(ato=3, ids=["G3_4"], nomes=["The Venom Crypts", "As Criptas Venenosas", "Criptas Venenosas"], fonte="Corpse-snake Venom",
      recompensa="Escolha permanente: +25% de limite de atordoamento, +30% de limite de afecções elementais ou +25% de regeneração de mana",
      como="Leve o veneno para o Servi no Acampamento Zigurate. NÃO dá para trocar depois.",
      tipo="escolha", irreversivel=True,
      marca=r"Stun Threshold|AilmentThreshold|Mana Regeneration|limite de atordoamento|afec[çc][õo]es elementais|regenera[çc][ãa]o de mana"),
    E(ato=3, ids=["G3_5"], nomes=["Chimeral Wetlands", "Pantanal Quimérico"], fonte="Xyclucian, the Chimera",
      recompensa="Libera a Trial of Chaos: mais 2 pontos de ascensão", como="Ele dropa o Chimeral Inscribed Ultimatum; a prova fica no Temple of Chaos.",
      tipo="ascensao", marca=None),
    E(ato=3, ids=["G3_6_1"], nomes=["Jiquani's Machinarium", "Maquinário de Jiquani"], fonte="Blackjaw, the Remnant (atrás de um portão)",
      recompensa="+10% de resistência a fogo", como="O portão pede Small Soul Cores extras. Use o Flame Core.",
      tipo="resist", marca=r"Fire Resistance|Resist[êe]ncia a Fogo"),
    E(ato=3, ids=[], nomes=["The Azak Bog", "Azak Bog", "Pântano de Azak"], fonte="Ignagduk, the Bog Witch (chefe opcional)",
      recompensa="+30 de Espírito", como="Derrube a Ignagduk e use a caveira que ela dropa.",
      tipo="espirito", marca=r"Spirit|Esp[íi]rito"),
    E(ato=3, ids=[], nomes=["Aggorat"], fonte="Sacrificial Heart no altar de sangue",
      recompensa="+2 pontos de passiva", como="O coração dropa de inimigos Vaal em Utzaal/Aggorat; use a Sacrificial Dagger no altar.",
      tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    # ---------------- Ato 4
    E(ato=4, ids=[], nomes=["Isle of Kin", "Ilha dos Parentes"], fonte="The Blind Beast (chefe opcional)",
      recompensa="+2 pontos de passiva", como="Derrube a fera.", tipo="pontos",
      marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva",
      incerto="Só duas das quatro fontes contam este livro. Confira com /passives no jogo."),
    E(ato=4, ids=[], nomes=["Journey's End", "Fim da Jornada"], fonte="Captain Hartlin e Omniphobia",
      recompensa="+2 pontos de passiva", como="O Tujen entrega o Mist-shrouded Tome.", tipo="pontos",
      marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva", incerto="Só duas das quatro fontes listam."),
    E(ato=4, ids=[], nomes=["Whakapanu Island", "Ilha Whakapanu"], fonte="Great White One (no Sharkpit)",
      recompensa="Escolha: Kaom's Lesson (+30% de armadura, evasão e escudo de energia) ou Rakiata's Lesson",
      como="Troque a Shark Fin com a Kaimana. NÃO dá para trocar depois.", tipo="escolha", irreversivel=True,
      marca=r"Kaom|Rakiata"),
    E(ato=4, ids=[], nomes=["Abandoned Prison", "Prisão Abandonada"], fonte="Santuário da Goddess of Justice (capela)",
      recompensa="Escolha: +30% de recuperação de vida ou de mana dos frascos", como="Abra a capela com a Chapel Key.",
      tipo="escolha", marca=r"Recovery from Flasks|recupera[çc][ãa]o .* frascos",
      incerto="As fontes discordam se dá para trocar depois."),
    E(ato=4, ids=[], nomes=["Eye of Hinekora", "Olho de Hinekora"], fonte="Santuário do Silent Hall",
      recompensa="+5% de mana máxima", como="Sala escondida depois das provas.", tipo="outro",
      marca=r"maximum Mana|Mana m[áa]xima"),
    E(ato=4, ids=[], nomes=["Halls of the Dead", "Salões dos Mortos"], fonte="Provas de Tawhoa, Tasalio e Ngamahu",
      recompensa="Três tatuagens: em cada uma, +5 de atributo ou +5% de resistência",
      como="Uma escolha por tatuagem. NÃO dá para trocar depois.", tipo="escolha", irreversivel=True,
      marca=r"Tattoo|tatuagem"),
    E(ato=4, ids=[], nomes=["Halls of the Dead", "Salões dos Mortos"], fonte="Yama, the White",
      recompensa="+2 pontos de passiva", como="Leve a Silver Coin para a Navali.", tipo="pontos",
      marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva"),
    # ---------------- Interlúdios (antes da 1.0; podem mudar)
    E(ato=5, ids=[], nomes=["Wolvenhold"], fonte="Oswin, the Dread Warden", recompensa="+2 pontos de passiva",
      como="Ele dropa o Warden's Ledger.", tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva",
      incerto="Interlúdio do acesso antecipado: pode ter mudado na 1.0."),
    E(ato=5, ids=[], nomes=["The Khari Crossing", "Khari Crossing"], fonte="Akthi e Anundr",
      recompensa="+2 pontos de passiva", como="Fale com a Risu depois dos dois chefes.", tipo="pontos",
      marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva", incerto="Interlúdio do acesso antecipado."),
    E(ato=5, ids=[], nomes=["The Khari Crossing", "Khari Crossing"], fonte="Molten Shrine (Skullmaw Stairway)",
      recompensa="+5% de vida máxima", como="Use o santuário.", tipo="vida", marca=r"maximum Life|Vida m[áa]xima",
      incerto="Interlúdio do acesso antecipado."),
    E(ato=5, ids=[], nomes=["Qimah"], fonte="Seven Pillars",
      recompensa="Uma bênção à escolha (atributos, resistências, recarga, velocidade de movimento, presença, defesas ou +5% de experiência)",
      como="Pode trocar depois.", tipo="escolha", marca=None, incerto="Interlúdio do acesso antecipado."),
    E(ato=5, ids=[], nomes=["Kriar Village", "Vila de Kriar"], fonte="Lythara, the Wayward Spear",
      recompensa="+40 de Espírito", como="Use a Gemcrust Skull.", tipo="espirito", marca=r"Spirit|Esp[íi]rito",
      incerto="Interlúdio do acesso antecipado: na 1.0 os +40 podem estar no Ato 5."),
    E(ato=5, ids=[], nomes=["Howling Caves"], fonte="The Abominable Yeti", recompensa="+2 pontos de passiva",
      como="Leve as Icy Tusks para a Hilda.", tipo="pontos", marca=r"Passive Skill Point|pontos? de (?:habilidade )?passiva",
      incerto="Interlúdio do acesso antecipado."),
]

ASCENSOES = {"Disciple of Varashta", "Stormweaver", "Chronomancer", "Infernalist", "Blood Mage", "Lich", "Abyssal Lich",
             "Titan", "Warbringer", "Smith of Kitava", "Invoker", "Acolyte of Chayula", "Deadeye", "Pathfinder",
             "Amazon", "Ritualist", "Tactician", "Gemling Legionnaire", "Witchhunter", "Shaman", "Oracle", "Martial Artist"}

NOME_ATO = {1: "Ato 1", 2: "Ato 2", 3: "Ato 3", 4: "Ato 4", 5: "Interlúdios / Ato 5 (1.0)", 6: "Ato 6 (1.0)"}

# penalidade de resistência elemental por ato (antes da 1.0)
PENALIDADE = {1: 0, 2: -10, 3: -20, 4: -30, 5: -40, 6: -50}
TOTAIS = "A campanha inteira dá 24 pontos de passiva por livros/missões e 100 de Espírito."


def chave(b):
    """Identificador estável de um bônus (para marcar à mão)."""
    return f"{b['ato']}|{b['nomes'][0]}|{b['recompensa']}"


def _norm(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def _casa(b, area, area_id):
    if area_id and area_id in b["ids"]:
        return True
    a = _norm(area)
    a2 = re.sub(r"^(the|o|a|as|os) ", "", a)
    for n in b["nomes"]:
        n = _norm(n)
        if a and (a == n or a2 == re.sub(r"^(the|o|a|as|os) ", "", n)):
            return True
    return False


def ato_de(area_id):
    m = re.match(r"^(?:C_)?G(\d+)_", area_id or "")
    return int(m.group(1)) if m else None


def da_area(area, area_id):
    return [b for b in BONUS if _casa(b, area, area_id)]


def feitos(recebidos):
    """recebidos: [(id da área, nome da área, texto)] em ordem. Devolve {índice em BONUS: texto}.
    Cada recompensa recebida vai para a entrada da mesma área; se não houver, para a primeira
    entrada ainda não feita do mesmo ato (livros costumam ser usados na cidade)."""
    feito = {}
    for aid, anome, txt in recebidos:
        cands = [i for i, b in enumerate(BONUS) if b.get("marca") and i not in feito and re.search(b["marca"], txt, re.I)]
        if not cands:
            continue
        if "Weapon Set" in txt or "conjunto de armas" in txt.lower():
            continue
        ato = ato_de(aid)
        mesma = [i for i in cands if _casa(BONUS[i], anome, aid)]
        do_ato = [i for i in cands if ato and BONUS[i]["ato"] == ato]
        escolha = (mesma or do_ato or cands)[0]
        feito[escolha] = txt
    return feito


def limpar_texto(txt):
    """'Fulano has received +10% to [Resistances|Cold Resistance].' -> '+10% to Cold Resistance'"""
    t = re.sub(r"^\S+ (has received|recebeu) |^You have received |^Voc[êe] recebeu ", "", txt.strip(), flags=re.I)
    t = re.sub(r"\[([^\]|]+)\|([^\]]+)\]", r"\2", t)
    t = re.sub(r"\[([^\]]+)\]", r"\1", t)
    return t.rstrip(".")


# ---------- recompensas aprendidas (áreas novas da 1.0) ----------
def aprendidas():
    return ler_json(ARQ_APRENDIDAS, {})


def aprender(recebidos):
    """Guarda recompensas recebidas em áreas que a lista acima não conhece. Devolve True se mudou."""
    dados = aprendidas()
    mudou = False
    for aid, anome, txt in recebidos:
        if not anome or da_area(anome, aid) or ato_de(aid) is None:
            continue
        if anome.lower().endswith(("encampment", "caravan")) or "_town" in (aid or ""):
            continue   # livros usados na cidade não dizem onde foram achados
        t = limpar_texto(txt)
        if "Weapon Set" in t:
            continue
        chave = aid or anome
        ent = dados.setdefault(chave, {"area": anome, "ato": ato_de(aid), "recompensas": []})
        if t not in ent["recompensas"]:
            ent["recompensas"].append(t)
            mudou = True
    if mudou:
        gravar_json(ARQ_APRENDIDAS, dados)
    return mudou
