"""Estado compartilhado do app: configuração, mercado, log do jogo, árvore, builds e tradução."""
from . import builds as B
import os

from .base import ARQ_PERFIL, PASTA_DADOS, Config, gravar_json, ler_json

ARQ_RASCUNHO = os.path.join(PASTA_DADOS, "rascunhos.json")
from .clientlog import ato_da_area
from .ganhos import somar
from .pricer import Avaliador
from .trade import Trade

# nomes que o cliente em português escreve no log -> nomes da árvore oficial
ASC_PT = {
    "discípula de varashta": "Disciple of Varashta", "discipulo de varashta": "Disciple of Varashta",
    "discípulo de varashta": "Disciple of Varashta", "tempestuosa": "Stormweaver", "tecelã das tempestades": "Stormweaver",
    "cronomante": "Chronomancer", "infernalista": "Infernalist", "lich": "Lich", "abismal": "Abyssal Lich",
    "conjuradora de sangue": "Blood Mage", "maga de sangue": "Blood Mage", "mago de sangue": "Blood Mage",
    "titã": "Titan", "chefe de guerra": "Warbringer", "portador da guerra": "Warbringer", "ferreiro de kitava": "Smith of Kitava",
    "invocador": "Invoker", "acólito de chayula": "Acolyte of Chayula", "marechal de guerra": "Martial Artist",
    "atirador de elite": "Deadeye", "olho mortal": "Deadeye", "patrulheiro": "Pathfinder", "desbravador": "Pathfinder",
    "amazona": "Amazon", "ritualista": "Ritualist", "estrategista": "Tactician", "tático": "Tactician",
    "legionário da gema": "Gemling Legionnaire", "legionário de gemas": "Gemling Legionnaire", "caçador de bruxas": "Witchhunter",
    "xamã": "Shaman", "oráculo": "Oracle",
    # novas da 1.0 (os nomes em português do jogo podem variar; o inglês sempre funciona)
    "assassino": "Assassin", "assassina": "Assassin", "infiltrador": "Infiltrator", "infiltradora": "Infiltrator",
    "cavaleiro": "Knight", "mestre de armas": "Master at Arms", "caminhante espiritual": "Spirit Walker",
    "andarilho espiritual": "Spirit Walker",
}
CLASSE_PT = {
    "feiticeira": "Sorceress", "bruxa": "Witch", "guerreiro": "Warrior", "monge": "Monk", "mercenário": "Mercenary",
    "caçadora": "Huntress", "patrulheira": "Ranger", "druida": "Druid", "duelista": "Duelist", "sombra": "Shadow",
    "templário": "Templar", "saqueador": "Marauder",
}


class Contexto:
    def __init__(self):
        self.cfg = Config()
        self.trade = Trade()
        self.avaliador = Avaliador(self.trade, self.cfg)
        self.perfil = ler_json(ARQ_PERFIL, {"build": {}, "equipamento": {}})
        self.perfil.setdefault("build", {})
        self.perfil.setdefault("equipamento", {})
        self.perfil.setdefault("seguindo", {})
        # versão antiga: uma única build seguida vira a favorita
        antiga = self.perfil.pop("build_ativa", None)
        if antiga and not self.perfil.get("favorita"):
            self.perfil["favorita"] = antiga
        self.rascunhos = ler_json(ARQ_RASCUNHO, {})   # nome -> [sid] (árvore planejada, separada da real)
        self.leitor = None
        self.arvore = None
        self.trad = None
        self.catalogo = {"guias": []}
        self.personagem_sel = ""
        self._builds = None

    def salvar_perfil(self):
        gravar_json(ARQ_PERFIL, self.perfil)

    def estado_log(self):
        return self.leitor.estado if self.leitor else None

    # ---------- personagens ----------
    def nomes(self):
        e = self.estado_log()
        return e.nomes() if e else []

    def personagem(self):
        e = self.estado_log()
        if self.personagem_sel and self.personagem_sel in self.nomes():
            return self.personagem_sel
        return e.personagem if e else ""

    def personagem_em_jogo(self):
        """O personagem que está no jogo agora (o de "Estou jogando com"); sem log, o escolhido no app."""
        e = self.estado_log()
        return (e.personagem if e else "") or self.personagem()

    # ---------- equipamento salvo (um conjunto por personagem) ----------
    def _equip_todos(self):
        por = self.perfil.setdefault("equipamento_por", {})
        antigo = self.perfil.get("equipamento")
        if antigo and self.estado_log():
            # versão antiga guardava um equipamento só: fica com quem está no jogo agora
            dono = self.personagem_em_jogo()
            if dono:
                atual = por.setdefault(dono, {})
                for slot, txt in antigo.items():
                    atual.setdefault(slot, txt)
                self.perfil["equipamento"] = {}
                self.salvar_perfil()
        return por

    def foco_equip(self, nome=None):
        """{slot: {...}} com o que a build seguida pede em cada espaço (vazio sem build)."""
        from .foco import foco_por_slot
        ba = self.build_ativa(nome)
        return foco_por_slot(ba[1]) if ba else {}

    def equipamento(self, nome=None):
        return dict(self._equip_todos().get(self.personagem() if nome is None else nome, {}))

    def salvar_equip(self, slot, texto, nome=None):
        nome = self.personagem_em_jogo() if nome is None else nome
        self._equip_todos().setdefault(nome, {})[slot] = texto
        self.salvar_perfil()
        return nome

    def remover_equip(self, slot, nome=None):
        por = self._equip_todos()
        nome = self.personagem() if nome is None else nome
        if nome in por:
            por[nome].pop(slot, None)
            if not por[nome]:
                por.pop(nome)
        self.salvar_perfil()

    def info_personagem(self, nome):
        e = self.estado_log()
        if not e:
            return {}
        ar = list(e.areas.get(nome) or []) + ["", ""]
        area, area_id = ar[0], ar[1]
        if nome == e.personagem and e.area:
            area, area_id = e.area, e.area_id
        asc_id, cls = self.asc_e_classe(nome)
        nome_asc = self.arvore.ascensoes.get(asc_id, ("", ""))[1] if (self.arvore and asc_id) else ""
        return {"nome": nome, "classe": nome_asc or cls or e.classes.get(nome, ""), "nivel": e.niveis.get(nome, 0),
                "area": area, "ato": ato_da_area(area_id) if area_id else None, "pontos": len(e.pontos(nome)),
                "em_jogo": nome == e.personagem, "origem": (e.manuais.get(nome) or {}).get("origem", "log")}

    # ---------- árvore ----------
    def pegos_sids(self, nome=None):
        e = self.estado_log()
        if not e or not self.arvore:
            return set()
        return {s for s in (self.arvore.sid_de(x) for x in e.pontos(nome or self.personagem())) if s}

    # ---------- rascunho (modo planejamento) ----------
    def rascunho(self, nome=None):
        nome = nome or self.personagem()
        r = self.rascunhos.get(nome)
        if r is None:
            return None
        return {s for s in r if not self.arvore or s in self.arvore.nos}

    def definir_rascunho(self, nome, sids):
        self.rascunhos[nome or self.personagem()] = sorted(sids)
        gravar_json(ARQ_RASCUNHO, self.rascunhos)

    def marcar_rascunho(self, nome, sid, pego):
        r = self.rascunho(nome) or set()
        (r.add if pego else r.discard)(sid)
        self.definir_rascunho(nome, r)

    def marcar_passiva(self, nome, sid, pego):
        if self.leitor and self.arvore:
            self.leitor.marcar(self.arvore.nos[sid].id or sid, pego, nome or self.personagem())

    def asc_e_classe(self, nome=None):
        """Descobre a ascensão: pelos pontos de ascensão pegos, pelo nome no log ou pela build seguida."""
        a = self.arvore
        if not a:
            return None, None
        nome = nome or self.personagem()
        for s in self.pegos_sids(nome):
            if a.nos[s].asc:
                return a.nos[s].asc, a.classe_da_asc(a.nos[s].asc)
        e = self.estado_log()
        txt = (e.classes.get(nome, "") if e else "") or ""
        aid = a.asc_por_nome(ASC_PT.get(txt.lower(), txt))
        if aid:
            return aid, a.classe_da_asc(aid)
        cls = a.classe_por_nome(CLASSE_PT.get(txt.lower(), txt))
        b = self.build_ativa(nome, _sem_asc=True)
        if b and b[0].get("asc_id") in a.ascensoes and (not cls or a.classe_da_asc(b[0]["asc_id"]) == cls):
            return b[0]["asc_id"], a.classe_da_asc(b[0]["asc_id"])
        return None, cls

    def texto_pt(self, linha):
        return self.trad.linha(linha) if self.trad else linha

    def totais(self, sids):
        return somar([l for s in sids if s in self.arvore.nos for l in self.arvore.nos[s].stats])

    # ---------- builds: favorita e seguida por personagem ----------
    def builds(self):
        if self._builds is None:
            self._builds = {b["id"]: b for b in B.listar()}
        return self._builds

    def esquecer_build_cache(self):
        self._builds = None

    def escolha_build(self, nome=None):
        """(entrada, 'seguindo'|'favorita') — o personagem segue a dele; sem nenhuma, vale a favorita."""
        nome = nome or self.personagem()
        s = self.perfil["seguindo"].get(nome)
        if s and s.get("id") in self.builds():
            return s, "seguindo"
        f = self.perfil.get("favorita")
        if f and f.get("id") in self.builds():
            return f, "favorita"
        return None, None

    def build_ativa(self, nome=None, _sem_asc=False):
        ent, _ = self.escolha_build(nome)
        if not ent:
            return None
        b = self.builds()[ent["id"]]
        if not b["perfis"]:
            return None
        p = b["perfis"][min(ent.get("perfil", 0), len(b["perfis"]) - 1)]
        if not p["arvores"]:
            return None
        return b, p, p["arvores"][min(ent.get("arvore", 0), len(p["arvores"]) - 1)]

    def seguir(self, bid, perfil=0, arvore=0, nome=None):
        nome = nome or self.personagem()
        if nome:
            self.perfil["seguindo"][nome] = {"id": bid, "perfil": perfil, "arvore": arvore}
        self.salvar_perfil()

    def parar_de_seguir(self, nome=None):
        self.perfil["seguindo"].pop(nome or self.personagem(), None)
        self.salvar_perfil()

    def favoritar(self, bid, perfil=0, arvore=0):
        f = self.perfil.get("favorita")
        self.perfil["favorita"] = None if (f and f.get("id") == bid) else {"id": bid, "perfil": perfil, "arvore": arvore}
        self.salvar_perfil()

    def atualizar_indices(self, bid, perfil, arvore):
        """Fase/árvore escolhida na aba Builds vale para quem usa essa build."""
        mudou = False
        for ent in [self.perfil.get("favorita"), self.perfil["seguindo"].get(self.personagem())]:
            if ent and ent.get("id") == bid and (ent.get("perfil"), ent.get("arvore")) != (perfil, arvore):
                ent["perfil"], ent["arvore"] = perfil, arvore
                mudou = True
        if mudou:
            self.salvar_perfil()
        return mudou

    def apagar_build(self, bid):
        B.apagar(bid)
        if (self.perfil.get("favorita") or {}).get("id") == bid:
            self.perfil["favorita"] = None
        for k in [k for k, v in self.perfil["seguindo"].items() if v.get("id") == bid]:
            del self.perfil["seguindo"][k]
        self.salvar_perfil()
        self.esquecer_build_cache()

    def resumo_build(self, nome=None):
        nome = nome or self.personagem()
        ba = self.build_ativa(nome)
        linhas = []
        if ba:
            b, p, plano = ba
            _, tipo = self.escolha_build(nome)
            linhas.append(f"{b['nome']} ({b['fonte']}) · fase: {p['nome']} · árvore: {plano['nome']}"
                          + (" · é a build FAVORITA do jogador (use como referência principal)" if tipo == "favorita" else ""))
            if self.arvore:
                a = self.arvore
                pr = B.progresso(a, plano, self.pegos_sids(nome))
                linhas.append(f"Progresso da árvore: {len(pr['feitos'])} de {len(pr['alvo'])} pontos do plano.")
                if pr["proximos"]:
                    linhas.append("Próximos pontos do plano: " + ", ".join(a.nos[s].nome for s, _ in pr["proximos"][:12]))
                if pr["remover"]:
                    linhas.append("Pontos para tirar no respec: " + ", ".join(a.nos[s].nome for s in pr["remover"][:10]))
                nots = [a.nos[s].nome for s in pr["alvo"] if a.nos[s].tipo in ("notavel", "keystone")]
                if nots:
                    linhas.append("Notáveis/keystones da build: " + ", ".join(nots[:40]))
            for et in p["gemas"][:8]:
                gs = ["+".join(g["nome"] for g in grupo) for grupo in et["grupos"]]
                linhas.append(f"Gemas ({et['etapa']}): " + "; ".join(gs))
            if p["itens"]:
                linhas.append("Itens da build: " + "; ".join(f"{i['slot']}: {i['titulo']}" for i in p["itens"][:20]))
            if p.get("stats"):
                linhas.append("Metas (PoB): " + ", ".join(f"{k} {v}" for k, v in list(p["stats"].items())[:25]))
        fav = self.perfil.get("favorita")
        if fav and fav.get("id") in self.builds() and (not ba or ba[0]["id"] != fav["id"]):
            linhas.append(f"Build favorita do jogador (sempre considerar nas recomendações): {self.builds()[fav['id']]['nome']}")
        if self.arvore:
            pegos = self.pegos_sids(nome)
            nots = sorted({self.arvore.nos[s].nome for s in pegos if self.arvore.nos[s].tipo in ("notavel", "keystone")})
            if nots:
                linhas.append(f"Notáveis/keystones que {nome} já pegou: " + ", ".join(nots))
        return "\n".join(linhas)
