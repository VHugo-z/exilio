"""Transforma um item lido em busca de preço no site de trade."""
import copy
import json
import statistics
import time
from dataclasses import dataclass, field

from .base import log
from .trade import LimiteAtingido, normalizar

TROCAS = [  # quando o texto não bate, tenta a forma "positiva" do mod
    ("reduced", "increased"), ("less", "more"), ("reduzido", "aumentado"), ("reduzida", "aumentada"),
    ("menos", "mais"),
]

RES_ELEMENTAL = {"#% to fire resistance": 1, "#% to cold resistance": 1, "#% to lightning resistance": 1,
                 "#% to all elemental resistances": 3, "#% to fire and cold resistances": 2,
                 "#% to fire and lightning resistances": 2, "#% to cold and lightning resistances": 2}
RES_CAOS = {"#% to chaos resistance": 1}
VIDA = {"# to maximum life": 1}


@dataclass
class Filtro:
    rotulo: str
    stat_id: str
    minimo: float | None
    ativo: bool = True
    tier: int | None = None
    afixo: str = ""
    tipo: str = "explicit"
    pseudo: bool = False


@dataclass
class Resultado:
    total: int = 0
    precos: list = field(default_factory=list)   # [(qtd, moeda, em_ex, vendedor)]
    tipico_ex: float | None = None
    minimo_ex: float | None = None
    url: str = ""
    nota: str = ""
    taxas: dict = field(default_factory=dict)
    modo: str = "busca"   # busca | cambio
    icone: str = ""       # imagem do item (do primeiro anúncio)


class Avaliador:
    def __init__(self, trade, config):
        self.trade = trade
        self.cfg = config
        self.recentes = {}   # busca -> (horário, Resultado, estado final dos filtros)

    CACHE_SEG = 15 * 60

    def liga(self):
        return self.cfg.get("liga") or self.trade.liga_padrao()

    # ---------- montar filtros ----------
    def ligar_stats(self, item):
        idx = self.trade.stats(item.idioma)
        idx_en = self.trade.stats("en") if item.idioma != "en" else idx
        local = (item.categoria or "").split(".")[0] in ("weapon", "armour")
        for mod in item.mods:
            chave = normalizar(mod.texto)
            sid = idx.achar(chave, mod.tipo, local)
            if not sid:
                for a, b in TROCAS:
                    if a in chave:
                        sid = idx.achar(chave.replace(a, b), mod.tipo, local)
                        if sid:
                            mod.valores = [-v for v in mod.valores]
                            break
            mod.stat_id = sid
            if sid:
                mod.texto_en = idx_en.texto_id.get(sid, mod.texto)

    def filtros_padrao(self, item):
        self.ligar_stats(item)
        pct = self.cfg.get("porcentagem_minima", 90) / 100
        filtros, res_el, res_caos, vida = [], 0.0, 0.0, 0.0
        tem_res = False
        for mod in item.mods:
            if not mod.stat_id:
                continue
            chave_en = normalizar(mod.texto_en or "")
            v = mod.valor
            if mod.tipo not in ("implicit", "rune", "enchant") and v is not None:
                if chave_en in RES_ELEMENTAL:
                    res_el += v * RES_ELEMENTAL[chave_en]
                    tem_res = True
                elif chave_en in RES_CAOS:
                    res_caos += v
                elif chave_en in VIDA:
                    vida += v
            if mod.tipo in ("implicit", "rune", "enchant"):
                ativo = False
            elif chave_en in RES_ELEMENTAL:
                ativo = False   # vai pelo total de resistência
            elif mod.tier is not None:
                ativo = mod.tier <= 4
            else:
                ativo = True
            minimo = None
            if v is not None:
                minimo = round(v * pct, 1) if abs(v) < 10 else int(v * pct)
            filtros.append(Filtro(mod.texto, mod.stat_id, minimo, ativo, mod.tier, mod.afixo, mod.tipo))
        if tem_res:
            filtros.insert(0, Filtro("Total de resistência elemental", "pseudo.pseudo_total_elemental_resistance",
                                     int(res_el * pct), True, pseudo=True))
        if res_caos:
            filtros.insert(0, Filtro("Total de resistência a caos", "pseudo.pseudo_total_chaos_resistance",
                                     int(res_caos * pct), True, pseudo=True))
            for f in filtros:
                if normalizar(self._en(f.stat_id)) in RES_CAOS:
                    f.ativo = False
        return filtros

    def _en(self, sid):
        return self.trade.stats("en").texto_id.get(sid, "")

    # ---------- consulta ----------
    def _consulta(self, item, filtros, status):
        q = {"status": {"option": status}, "stats": [{"type": "and", "filters": []}], "filters": {}}
        tf = {}
        if item.raridade == "unico":
            if item.nome:
                q["name"] = item.nome
            q["type"] = item.base
        elif item.categoria and item.categoria.startswith("gem"):
            q["type"] = item.base
        elif item.categoria and item.eh_equipamento() and any(f.ativo for f in filtros):
            tf["category"] = {"option": item.categoria}
            tf["rarity"] = {"option": "nonunique"}
        else:
            q["type"] = self._base_real(item)
            if item.categoria:
                tf["category"] = {"option": item.categoria}
            if item.ilvl and item.raridade in ("normal", "magico"):
                tf["ilvl"] = {"min": item.ilvl}
        if not item.identificado and item.raridade != "unico":
            q.setdefault("filters", {})["misc_filters"] = {"filters": {"identified": {"option": "false"}}}
        if item.nivel_gema:
            q["filters"].setdefault("misc_filters", {"filters": {}})["filters"]["gem_level"] = {"min": item.nivel_gema}
        if item.tier_mapa:
            q["filters"]["map_filters"] = {"filters": {"map_tier": {"min": item.tier_mapa, "max": item.tier_mapa}}}
        if item.corrompido and item.raridade == "unico":
            q["filters"].setdefault("misc_filters", {"filters": {}})["filters"]["corrupted"] = {"option": "true"}
        if tf:
            q["filters"]["type_filters"] = {"filters": tf}
        q["filters"]["trade_filters"] = {"filters": {"collapse": {"option": "true"}}}
        for f in filtros:
            if f.ativo:
                val = {} if f.minimo is None else {"min": f.minimo}
                q["stats"][0]["filters"].append({"id": f.stat_id, "value": val, "disabled": False})
        return {"query": q, "sort": {"price": "asc"}}

    def _base_real(self, item):
        """Itens mágicos trazem prefixo e sufixo no nome; acha a base verdadeira."""
        if item.raridade != "magico":
            return item.base
        try:
            tipos = [e["type"] for g in self.trade.dados("items", item.idioma) for e in g["entries"]]
        except Exception:
            return item.base
        cands = [t for t in tipos if t in item.base]
        return max(cands, key=len) if cands else item.base

    # ---------- avaliar ----------
    def avaliar(self, item, filtros, status=None, afrouxar=True, forcar=False):
        status = status or self.cfg.get("status_mercado", "securable")
        liga = self.liga()
        taxas = self._taxas_seguro(liga)
        if self._eh_cambio(item):
            return self._avaliar_moeda(item, liga, taxas)
        consulta = self._consulta(item, filtros, status)
        chave = json.dumps([liga, item.idioma, consulta], sort_keys=True, ensure_ascii=False)
        agora = time.time()
        self.recentes = {k: v for k, v in self.recentes.items() if agora - v[0] < self.CACHE_SEG}
        if not forcar and chave in self.recentes:
            quando, res, estado = self.recentes[chave]
            for f, (ativo, minimo) in zip(filtros, estado):
                f.ativo, f.minimo = ativo, minimo
            res = copy.deepcopy(res)
            minutos = int((agora - quando) // 60)
            res.nota = " ".join(x for x in (res.nota, f"Busca de {'agora há pouco' if minutos < 1 else f'{minutos} min atrás'}, "
                                            "guardada (não gastou busca). Clique em Buscar para atualizar.") if x)
            return res
        nota = ""
        r = self.trade.buscar(liga, consulta, item.idioma)
        # sem resultado: UMA nova tentativa (afrouxa os mínimos e tira o filtro mais fraco de uma vez),
        # e só se ainda couber no limite de buscas do site
        ativos = [f for f in filtros if f.ativo]
        if afrouxar and r.get("total", 0) == 0 and len(ativos) > 1:
            if self.trade.lim.sobra("search") >= 1:
                for f in ativos:
                    if f.minimo:
                        f.minimo = round(f.minimo * 0.85, 1) if abs(f.minimo) < 10 else int(f.minimo * 0.85)
                comuns = [f for f in ativos if not f.pseudo]
                pior = max(comuns, key=lambda f: (f.tier or 0)) if len(comuns) > 1 else None
                if pior:
                    pior.ativo = False
                nota = "Nada com os valores exatos; afrouxei os mínimos" + (f" e tirei “{pior.rotulo}”." if pior else ".")
                r = self.trade.buscar(liga, self._consulta(item, filtros, status), item.idioma)
            else:
                nota = "Nada com os valores exatos. Não tentei afrouxar para poupar o limite de buscas do site."
        res = Resultado(total=r.get("total", 0), url=self.trade.url_site(liga, r["id"], item.idioma), nota=nota,
                        taxas=taxas)
        ids = r.get("result", [])[:10]
        if ids:
            from . import imagens as IMG
            for d in self.trade.detalhes(ids, r["id"], item.idioma):
                it = d.get("item") or {}
                IMG.aprender(it)
                if not res.icone and it.get("icon") and (item.raridade != "unico" or it.get("name") == item.nome):
                    res.icone = it["icon"]
                p = (d.get("listing") or {}).get("price") or {}
                if not p.get("amount"):
                    continue
                em_ex = self._para_ex(p["amount"], p.get("currency", ""), taxas)
                vend = ((d.get("listing") or {}).get("account") or {}).get("name", "")
                res.precos.append((p["amount"], p.get("currency", ""), em_ex, vend))
            IMG.salvar_aprendidas()
        exs = [p[2] for p in res.precos if p[2] is not None]
        if exs:
            res.minimo_ex = min(exs)
            res.tipico_ex = statistics.median(sorted(exs)[:5])
        self.recentes[chave] = (time.time(), copy.deepcopy(res), [(f.ativo, f.minimo) for f in filtros])
        return res

    def _eh_cambio(self, item):
        return item.raridade == "moeda" or (item.categoria or "").startswith("currency") or (
            item.pilha is not None and item.raridade not in ("unico", "raro", "magico"))

    def _avaliar_moeda(self, item, liga, taxas):
        sid = self._id_estatico(item)
        res = Resultado(modo="cambio", taxas=taxas)
        if not sid:
            res.nota = "Não achei esse item na lista de moedas do site."
            return res
        if sid == "exalted":
            div = taxas.get("divine")
            res.tipico_ex = 1.0
            res.nota = f"1 Divine ≈ {div:.0f} Exalted" if div else ""
            return res
        p = self.trade.valor_ninja_ex(liga, sid)
        qid = None
        ofertas = []
        if p is not None:
            res.nota = "Cotação do poe.ninja (volume real de trocas)."
        else:
            ofertas, qid = self.trade.cambio(liga, "exalted", sid)
            p = self.trade.preco_tipico(ofertas)
        if p is None and taxas.get("divine"):
            ofertas, qid = self.trade.cambio(liga, "divine", sid)
            p0 = self.trade.preco_tipico(ofertas)
            p = p0 * taxas["divine"] if p0 else None
        res.tipico_ex = p
        res.total = len(ofertas)
        res.minimo_ex = None
        if item.pilha and p:
            res.nota = (res.nota + " " if res.nota else "") + f"Pilha de {int(item.pilha)} ≈ {fmt_ex(p * item.pilha, taxas)}"
        res.url = (f"https://www.pathofexile.com/trade2/exchange/poe2/{liga}/{qid}" if qid
                   else f"https://poe.ninja/poe2/economy/{liga.lower().replace(' ', '')}/currency")
        return res

    def _id_estatico(self, item):
        for idioma in (item.idioma, "en"):
            try:
                for g in self.trade.dados("static", idioma):
                    for e in g.get("entries", []):
                        if e.get("text", "").lower() == item.base.lower():
                            return e["id"]
            except Exception as e:
                log("static", e)
        return None

    def _taxas_seguro(self, liga):
        try:
            return self.trade.taxas(liga)
        except LimiteAtingido:
            return self.trade._taxas or {"exalted": 1.0}
        except Exception as e:
            log("taxas", e)
            return {"exalted": 1.0}

    @staticmethod
    def _para_ex(qtd, moeda, taxas):
        t = taxas.get(moeda)
        return qtd * t if t else None


def fmt_ex(ex, taxas):
    if ex is None:
        return "?"
    div = taxas.get("divine")
    if div and ex >= div * 0.8:
        return f"{ex / div:.1f} div  ({ex:.0f} ex)"
    if ex < 1:
        return f"{ex:.2f} ex"
    return f"{ex:.0f} ex" if ex >= 10 else f"{ex:.1f} ex"


def veredito(r):
    """(título, cor, porquê) em português simples para o resultado da busca de preço."""
    if r.tipico_ex is None:
        return ("Sem comparação", "#7f735f",
                "Ninguém está vendendo algo parecido. Ou é muito raro, ou os filtros estão apertados demais: "
                "desmarque um mod e busque de novo.")
    ex = r.tipico_ex
    div = r.taxas.get("divine") or 0
    if r.modo == "cambio":
        return ("Moeda", "#ead9a8", "É uma moeda do jogo: o valor é o câmbio de agora, e ela sempre vende.")
    caro = div * 0.5 if div else 60
    if ex < 1:
        t, c, p = ("Vale pouco", "#9a8c74",
                   f"Itens parecidos são vendidos por menos de 1 ex. Não compensa anunciar: venda para o vendedor do acampamento.")
    elif ex < 5:
        t, c, p = ("Dá para vender barato", "#b3a17f",
                   f"O preço comum de itens parecidos é {fmt_ex(ex, r.taxas)}. Vende, mas rende pouco.")
    elif ex < caro:
        t, c, p = ("Vale a pena vender", "#8fc46f",
                   f"Itens parecidos estão saindo por volta de {fmt_ex(ex, r.taxas)}. Anuncie perto desse valor.")
    else:
        t, c, p = ("Item valioso", "#f0c860",
                   f"Itens parecidos custam {fmt_ex(ex, r.taxas)}. Confira no site antes de vender e não aceite a primeira oferta baixa.")
    extras = []
    if r.total and r.total < 5:
        extras.append(f"Só {r.total} anúncio(s) parecido(s): o preço é incerto.")
    elif r.total >= 50 and ex < 5:
        extras.append(f"Tem {r.total} parecidos à venda, a concorrência é grande.")
    if r.minimo_ex and ex and r.minimo_ex < ex * 0.5:
        extras.append(f"Alguém vende bem mais barato ({fmt_ex(r.minimo_ex, r.taxas)}): para vender rápido, anuncie perto disso.")
    return t, c, " ".join([p] + extras)


def fmt_preco(qtd, moeda):
    nomes = {"exalted": "ex", "divine": "div", "chaos": "c", "annul": "annul", "mirror": "mirror"}
    q = f"{qtd:g}"
    return f"{q} {nomes.get(moeda, moeda)}"
