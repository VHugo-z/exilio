"""Acompanha o Client.txt que o próprio jogo grava: nível, área, mortes e pontos de passiva.

Só lê um arquivo de texto do disco, sem tocar no processo do jogo.
"""
import os
import re
import string
import time
from dataclasses import dataclass, field

from .base import PASTA_DADOS, gravar_json, ler_json

R_NIVEL = re.compile(r"\] : (\S+) \(([^)]+)\) (?:is now level|chegou ao nível|agora está no nível|alcançou o nível|subiu para o nível)\s*(\d+)", re.I)
R_GERANDO = re.compile(r'Generating level (\d+) area "([^"]+)"')
R_ENTROU = re.compile(r"\[SCENE\] Set Source \[([^\]]+)\]|\] : (?:You have entered|Você entrou em|Você entrou na|Você entrou no)\s+(.+?)\.?\s*$", re.I)
R_MORTE = re.compile(r"\] : (?:Voc[êe]|You|(\S+)) (?:have been slain|has been slain|foi morto|foi morta|foi abatido|foi abatida)", re.I)
R_ATIVO = re.compile(r"\] : (?!Voc[êe] |You )(\S+) (?:has received|has lost|recebeu|perdeu) ", re.I)
R_RECEBEU = re.compile(r"\] : (?:(?!Voc[êe] |You )(\S+) (?:has received|recebeu)|You have received|Voc[êe] recebeu) (.+?)\s*$", re.I)
# outros jogadores do grupo: o jogo só escreve isso para os outros, nunca para você
R_GRUPO = re.compile(r"\] : (\S+) (?:has joined the area|has left the area|entrou na [áa]rea|saiu da [áa]rea)", re.I)
R_PASSIVA = re.compile(r"Successfully (allocated|unallocated) passive skill id: ([^,\s]+)")

FILTRO = (b"Generating level", b"[SCENE]", b"passive skill", b"] : ")

CAMINHOS = [
    r"Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
    r"Program Files\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
    r"SteamLibrary\steamapps\common\Path of Exile 2\logs\Client.txt",
    r"Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
    r"Games\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
    r"Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
    r"Program Files\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
    r"Grinding Gear Games\Path of Exile 2\logs\Client.txt",
    r"Games\Path of Exile 2\logs\Client.txt",
    r"Epic Games\PathOfExile2\logs\Client.txt",
]
ARQ_MEMORIA = os.path.join(PASTA_DADOS, "personagens.json")


def achar_client_txt():
    achados = []
    for letra in string.ascii_uppercase:
        raiz = f"{letra}:\\"
        if not os.path.exists(raiz):
            continue
        for c in CAMINHOS:
            p = os.path.join(raiz, c)
            if os.path.isfile(p):
                achados.append(p)
    if not achados:
        return ""
    return max(achados, key=os.path.getmtime)


def margem_xp(nivel):
    """Faixa sem penalidade de XP (mesma regra do PoE: 3 + nível/16)."""
    return 3 + nivel // 16


def ato_da_area(area_id):
    m = re.match(r"^(?:C_)?G(\d+)_", area_id or "")
    return int(m.group(1)) if m else None


@dataclass
class Estado:
    personagem: str = ""
    classe: str = ""
    nivel: int = 0
    area: str = ""
    area_id: str = ""
    nivel_area: int = 0
    mortes_sessao: int = 0
    inicio_sessao: float = field(default_factory=time.time)
    alocados: dict = field(default_factory=dict)     # personagem -> set(ids do jogo)
    classes: dict = field(default_factory=dict)      # personagem -> classe/ascensão
    niveis: dict = field(default_factory=dict)       # personagem -> nível
    areas: dict = field(default_factory=dict)        # personagem -> [área, id da área]
    manuais: dict = field(default_factory=dict)      # personagem -> {"origem": "pob"/"manual", "liga": ...}
    recompensas: dict = field(default_factory=dict)  # personagem -> [[id da área, área, texto]] (bônus permanentes)
    incerto: bool = False      # entrou no jogo e ainda não apareceu nenhuma linha com o nome do personagem
    pendentes: list = field(default_factory=list)    # passivas pegas por um personagem novo ainda sem nome
    outros: set = field(default_factory=set)         # nomes de outros jogadores vistos no grupo

    def de_outro(self, nome):
        """Linha sobre um amigo do grupo (nível, morte, recompensa): não é personagem seu.
        O jogo só escreve "entrou/saiu da área" sobre os outros jogadores, nunca sobre você."""
        return nome in self.outros and nome not in self.manuais

    def nomes(self):
        return sorted(set(self.alocados) | set(self.classes) | set(self.niveis) | set(self.manuais), key=str.lower)

    @property
    def ato(self):
        return ato_da_area(self.area_id)

    @property
    def na_cidade(self):
        a = self.area_id.lower()
        return a.endswith("_town") or "hideout" in a

    def pontos(self, nome=None):
        return self.alocados.get(nome or self.personagem, set())

    def aviso_nivel(self):
        if not self.nivel or not self.nivel_area or self.na_cidade:
            return ""
        dif = self.nivel_area - self.nivel
        m = margem_xp(self.nivel)
        if dif > m:
            return f"Área {dif} níveis acima de você: perigoso e a experiência é reduzida."
        if dif > 1:
            return f"Área {dif} níveis acima de você. Cuidado com os chefes."
        if -dif > m:
            return f"Você está {-dif} níveis acima da área: a experiência está reduzida, vale avançar."
        return "Nível bom para esta área."

    def resumo(self):
        if not self.personagem:
            return "Nenhum personagem detectado ainda no Client.txt."
        partes = [f"{self.personagem} ({self.classe}), nível {self.nivel}"]
        if self.area:
            partes.append(f"em {self.area}" + (f" (área nível {self.nivel_area})" if self.nivel_area else ""))
        if self.ato:
            partes.append(f"ato {self.ato}")
        return ", ".join(partes)


class LeitorLog:
    def __init__(self, caminho):
        self.caminho = caminho
        self.pos = 0
        self.estado = Estado()
        self.eventos = []
        self._ultimo_salvo = 0

    def iniciar(self):
        if not self.caminho or not os.path.isfile(self.caminho):
            return False
        tam = os.path.getsize(self.caminho)
        mem = ler_json(ARQ_MEMORIA, {})
        e = self.estado
        inicio = 0
        precisa_outros = precisa_recompensas = False
        if mem.get("caminho") == self.caminho and 0 < mem.get("pos", 0) <= tam:
            inicio = mem["pos"]
            e.alocados = {k: set(v) for k, v in mem.get("alocados", {}).items()}
            e.classes = mem.get("classes", {})
            e.niveis = mem.get("niveis", {})
            e.areas = mem.get("areas", {})
            e.manuais = mem.get("manuais", {})
            e.recompensas = mem.get("recompensas", {})
            e.incerto = mem.get("incerto", False)
            e.pendentes = mem.get("pendentes", [])
            # v2: personagem novo com o mesmo nome de um antigo não herda os bônus do antigo
            precisa_recompensas = mem.get("recompensas_v", 0) < 2
            e.outros = set(mem.get("outros", []))
            precisa_outros = "outros" not in mem
            e.personagem = mem.get("atual", "")
            e.classe = e.classes.get(e.personagem, "")
            e.nivel = e.niveis.get(e.personagem, 0)
            e.area, e.area_id, e.nivel_area = mem.get("area", ""), mem.get("area_id", ""), mem.get("nivel_area", 0)
        self.pos = inicio
        for d in (e.alocados, e.classes, e.niveis, e.areas, e.recompensas):
            for falso in ("Você", "Voce", "You"):    # "Você foi morto" virava um personagem chamado "Você"
                d.pop(falso, None)
        if e.personagem in ("Você", "Voce", "You"):
            e.personagem, e.classe, e.nivel = "", "", 0
        for nome in list(e.outros):     # versões até 1.4.6 deixavam um amigo virar "personagem seu"
            self._tirar_outro(nome)
        if inicio and precisa_outros:
            self._outros_antigos(inicio)
        if inicio and precisa_recompensas:
            e.recompensas = {}
            self._recompensas_antigas(inicio)
        self._ler_ate_o_fim(historico=True)
        e.mortes_sessao = 0
        e.inicio_sessao = time.time()
        self.eventos.clear()
        self.salvar()
        return True

    def _outros_antigos(self, ate):
        """Versões anteriores contavam os amigos do grupo como personagens seus: acha e tira eles (uma vez)."""
        e = self.estado
        with open(self.caminho, "rb") as f:
            for b in f.read(ate).split(b"\n"):
                if b"] : " in b and (m := R_GRUPO.search(b.decode("utf-8", "replace"))):
                    e.outros.add(m.group(1))
        for nome in list(e.outros):
            self._tirar_outro(nome)

    def _tirar_outro(self, nome):
        """Um amigo do grupo tinha sido tomado por personagem seu (subiu de nível perto de você antes
        de aparecer entrando na área): tira ele, e as passivas que você pegou nesse meio-tempo voltam para você."""
        e = self.estado
        if not e.de_outro(nome):
            return
        ids = e.alocados.get(nome) or set()
        if nome == e.personagem:
            e.personagem, e.classe, e.nivel, e.incerto = "", "", 0, True
        if ids:
            if e.personagem:
                e.alocados.setdefault(e.personagem, set()).update(ids)
            else:
                e.pendentes.extend(["allocated", i] for i in sorted(ids) if ["allocated", i] not in e.pendentes)
        for d in (e.alocados, e.classes, e.niveis, e.areas, e.recompensas):
            d.pop(nome, None)

    def _recompensas_antigas(self, ate):
        """Versão anterior não guardava recompensas: relê o log só para elas (uma vez)."""
        quem = aid = area = ""
        niveis = {}
        with open(self.caminho, "rb") as f:
            for b in f.read(ate).split(b"\n"):
                if b"] : " not in b and b"Generating" not in b and b"[SCENE]" not in b:
                    continue
                l = b.decode("utf-8", "replace")
                if (m := R_GERANDO.search(l)):
                    aid = m.group(2)
                elif (m := R_ENTROU.search(l)):
                    n = (m.group(1) or m.group(2) or "").strip()
                    if n and not n.startswith("("):
                        area = n
                elif (m := R_GRUPO.search(l)):
                    continue
                elif (m := R_NIVEL.search(l)) and self.estado.de_outro(m.group(1)):
                    continue
                elif m:
                    quem, nv = m.group(1), int(m.group(3))
                    if nv <= 2 and niveis.get(quem, 0) > nv:
                        self.estado.recompensas.pop(quem, None)   # personagem novo com o mesmo nome
                    niveis[quem] = nv
                elif (m := R_MORTE.search(l)):
                    quem = m.group(1) or quem
                if (m := R_RECEBEU.search(l)):
                    if m.group(1) and self.estado.de_outro(m.group(1)):
                        continue
                    quem = m.group(1) or quem
                    if quem:
                        self.estado.recompensas.setdefault(quem, []).append([aid, area, m.group(2)])

    def _ler_ate_o_fim(self, historico=False):
        with open(self.caminho, "rb") as f:
            f.seek(self.pos)
            resto = b""
            while True:
                bloco = f.read(4 * 1024 * 1024)
                if not bloco:
                    break
                dados = resto + bloco
                corte = dados.rfind(b"\n")
                if corte < 0:
                    resto = dados
                    continue
                resto = dados[corte + 1:]
                for linha in dados[:corte + 1].split(b"\n"):
                    if any(p in linha for p in FILTRO):
                        self._linha(linha.decode("utf-8", "replace"), historico)
            self.pos = f.tell() - len(resto)

    def ler_novas(self):
        if not self.caminho or not os.path.isfile(self.caminho):
            return []
        tam = os.path.getsize(self.caminho)
        if tam < self.pos:
            self.pos = 0
        if tam > self.pos:
            self._ler_ate_o_fim()
            if time.time() - self._ultimo_salvo > 20:
                self.salvar()
        ev, self.eventos = self.eventos, []
        return ev

    def salvar(self):
        e = self.estado
        gravar_json(ARQ_MEMORIA, {
            "caminho": self.caminho, "pos": self.pos, "atual": e.personagem,
            "alocados": {k: sorted(v) for k, v in e.alocados.items()}, "classes": e.classes, "niveis": e.niveis,
            "areas": e.areas, "manuais": e.manuais, "recompensas": e.recompensas, "recompensas_v": 2, "outros": sorted(e.outros),
            "incerto": e.incerto, "pendentes": e.pendentes,
            "area": e.area, "area_id": e.area_id, "nivel_area": e.nivel_area})
        self._ultimo_salvo = time.time()

    def marcar(self, id_jogo, pego, nome=None):
        """Correção manual feita pelo usuário na árvore."""
        nome = nome or self.estado.personagem
        if not nome:
            return
        s = self.estado.alocados.setdefault(nome, set())
        (s.add if pego else s.discard)(id_jogo)
        self.salvar()

    def definir_personagem(self, nome, classe="", nivel=0, ids=None, origem="manual"):
        """Adiciona/atualiza um personagem que o log não conhece (ou troca a árvore dele por uma importada)."""
        e = self.estado
        e.outros.discard(nome)
        if classe:
            e.classes[nome] = classe
        if nivel:
            e.niveis[nome] = int(nivel)
        if ids is not None:
            e.alocados[nome] = set(ids)
        e.manuais.setdefault(nome, {})["origem"] = origem
        if nome == e.personagem:
            e.classe, e.nivel = e.classes.get(nome, ""), e.niveis.get(nome, 0)
        self.salvar()

    def resetar_arvore(self, nome):
        self.estado.alocados[nome] = set()
        self.salvar()

    def remover_personagem(self, nome):
        e = self.estado
        for d in (e.alocados, e.classes, e.niveis, e.areas, e.manuais, e.recompensas):
            d.pop(nome, None)
        self.salvar()

    def _trocar(self, nome):
        e = self.estado
        e.incerto = False
        if nome != e.personagem:
            e.personagem = nome
            e.classe = e.classes.get(nome, "")
            e.nivel = e.niveis.get(nome, 0)
        if nome and e.pendentes:
            s = e.alocados.setdefault(nome, set())
            for acao, pid in e.pendentes:
                (s.add if acao == "allocated" else s.discard)(pid)
            e.pendentes = []

    def escolher_em_jogo(self, nome):
        """O usuário diz com qual personagem está jogando ("" = personagem novo, ainda sem nome)."""
        e = self.estado
        if not nome:
            e.personagem, e.classe, e.nivel, e.incerto = "", "", 0, False
        else:
            e.outros.discard(nome)
            self._trocar(nome)
        self.salvar()

    def _linha(self, l, historico=False):
        e = self.estado
        if "Generating level" in l:
            if (m := R_GERANDO.search(l)):
                e.nivel_area, e.area_id = int(m.group(1)), m.group(2)
            return
        if "[SCENE]" in l or "entered" in l or "entrou" in l:
            if (m := R_ENTROU.search(l)):
                nome = (m.group(1) or m.group(2) or "").strip()
                if nome == "(unknown)":
                    # tela de login / seleção de personagem: o jogo não diz quem entrou
                    e.incerto = True
                    if not historico:
                        self.eventos.append(("login", None))
                    return
                if nome and not nome.startswith("("):
                    e.area = nome
                    if e.personagem:
                        e.areas[e.personagem] = [nome, e.area_id]
                    self.eventos.append(("area", e.area))
                return
        if "passive skill" in l:
            if (m := R_PASSIVA.search(l)) and not e.personagem:
                e.pendentes.append([m.group(1), m.group(2)])
                return
            if m and e.personagem:
                s = e.alocados.setdefault(e.personagem, set())
                if m.group(1) == "allocated":
                    s.add(m.group(2))
                else:
                    s.discard(m.group(2))
                if not historico:
                    self.eventos.append(("passiva", m.group(2)))
            return
        if (m := R_GRUPO.search(l)):
            e.outros.add(m.group(1))
            self._tirar_outro(m.group(1))     # se já tinha virado "personagem seu", tira
            return
        for rx in (R_NIVEL, R_MORTE, R_ATIVO, R_RECEBEU):
            if (m := rx.search(l)) and m.group(1) and e.de_outro(m.group(1)):
                return
        if (m := R_NIVEL.search(l)):
            nome, cls, nv = m.group(1), m.group(2), int(m.group(3))
            if nv <= 2 and e.niveis.get(nome, 0) > nv:
                e.alocados[nome] = set()   # personagem novo com o mesmo nome
                e.recompensas.pop(nome, None)
            self._trocar(nome)
            e.classe, e.nivel = cls, nv
            e.classes[nome], e.niveis[nome] = cls, nv
            if not historico:
                self.eventos.append(("nivel", nv))
            return
        if (m := R_MORTE.search(l)):
            if m.group(1):
                self._trocar(m.group(1))
            e.mortes_sessao += 1
            if not historico:
                self.eventos.append(("morte", m.group(1)))
            return
        if (m := R_RECEBEU.search(l)):
            if m.group(1):
                self._trocar(m.group(1))
            if e.personagem:
                e.recompensas.setdefault(e.personagem, []).append([e.area_id, e.area, m.group(2)])
                if not historico:
                    self.eventos.append(("recompensa", m.group(2)))
            return
        if (m := R_ATIVO.search(l)):
            self._trocar(m.group(1))
