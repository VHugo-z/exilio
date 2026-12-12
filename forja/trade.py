"""Cliente da API pública de trade do Path of Exile 2 (a mesma que o site usa).

Respeita os limites de requisição que o servidor informa nos cabeçalhos
X-Rate-Limit-*. Os dados estáticos (stats, itens, moedas) ficam em cache por 12 h.
"""
import json
import os
import re
import statistics
import threading
import time

import requests

from .base import PASTA_CACHE, VERSAO, log

HOSTS = {"en": "https://www.pathofexile.com", "pt": "https://br.pathofexile.com"}
SITE_TRADE = "https://www.pathofexile.com/trade2/search/poe2/{liga}/{id}"
UA = f"ForjaDoExilio/{VERSAO} (assistente pessoal de PoE2)"


class LimiteAtingido(Exception):
    def __init__(self, segundos):
        super().__init__(f"Limite de buscas do site atingido. Espere {segundos} s.")
        self.segundos = segundos


class _Limitador:
    """Guarda os horários das requisições de cada tipo e espera quando chegaria no limite."""

    def __init__(self):
        self.regras = {}      # tipo -> [(hits, periodo)]
        self.hist = {}        # tipo -> [timestamps]
        self.bloqueado = {}   # tipo -> horário em que libera
        self.trava = threading.Lock()
        self.ouvintes = []    # funções chamadas com os segundos de espera (para a tela mostrar a contagem)

    def antes(self, tipo):
        with self.trava:
            agora = time.time()
            lib = self.bloqueado.get(tipo, 0)
            if lib > agora:
                raise LimiteAtingido(int(lib - agora) + 1)
            espera = 0.0
            h = [t for t in self.hist.get(tipo, []) if agora - t < 3600]
            for hits, periodo in self.regras.get(tipo, []):
                dentro = [t for t in h if agora - t < periodo]
                if len(dentro) >= max(1, hits - 1):  # deixa uma de folga
                    espera = max(espera, periodo - (agora - min(dentro)) + 0.2)
            if espera > 25:
                raise LimiteAtingido(int(espera) + 1)
        if espera > 0:
            for f in list(self.ouvintes):
                try:
                    f(espera)
                except Exception:
                    pass
            time.sleep(espera)
        with self.trava:
            self.hist.setdefault(tipo, []).append(time.time())

    def sobra(self, tipo):
        """Quantas requisições ainda cabem agora na janela mais apertada (com a folga de 1)."""
        with self.trava:
            agora = time.time()
            if self.bloqueado.get(tipo, 0) > agora:
                return 0
            h = self.hist.get(tipo, [])
            livres = [hits - 1 - sum(1 for t in h if agora - t < periodo) for hits, periodo in self.regras.get(tipo, [])]
            return min(livres) if livres else 99

    def depois(self, tipo, resp):
        regras_txt = resp.headers.get("X-Rate-Limit-Ip", "")
        estado_txt = resp.headers.get("X-Rate-Limit-Ip-State", "")
        with self.trava:
            if regras_txt:
                regras = []
                for parte in regras_txt.split(","):
                    try:
                        hits, periodo, _ = (int(x) for x in parte.split(":"))
                        regras.append((hits, periodo))
                    except ValueError:
                        pass
                self.regras[tipo] = regras
            for parte in estado_txt.split(","):
                try:
                    _, _, castigo = (int(x) for x in parte.split(":"))
                except ValueError:
                    continue
                if castigo > 0:
                    self.bloqueado[tipo] = time.time() + castigo
            if resp.status_code == 429:
                seg = int(resp.headers.get("Retry-After", "60") or 60)
                self.bloqueado[tipo] = max(self.bloqueado.get(tipo, 0), time.time() + seg)


def _marcacao(txt):
    """'[Resistances|Lightning Resistance]' -> 'Lightning Resistance'."""
    return re.sub(r"\[(?:[^|\]]*\|)?([^\]]*)\]", r"\1", txt)


NUM = re.compile(r"(\d+(?:\.\d+)?)(\([^)]*\))?")


def normalizar(txt):
    txt = _marcacao(txt).strip().lower()
    txt = NUM.sub("#", txt)
    txt = re.sub(r"[+-]#", "#", txt)
    return re.sub(r"\s+", " ", txt)


class IndiceStats:
    """Liga o texto de um mod no item ao id usado pelo site de trade."""

    def __init__(self, dados):
        self.por_texto = {}   # texto normalizado -> {tipo: [ids]}
        self.texto_id = {}    # id -> texto original
        for grupo in dados:
            for e in grupo.get("entries", []):
                sid, texto, tipo = e["id"], e["text"], e.get("type", grupo.get("id"))
                self.texto_id[sid] = texto
                for linha_txt in [texto] + ([texto.split("\n")[0]] if "\n" in texto else []):
                    chave = normalizar(linha_txt)
                    local = False
                    if chave.endswith(" (local)"):
                        chave, local = chave[:-8], True
                    self.por_texto.setdefault(chave, {}).setdefault(tipo, []).append((sid, local))

    def achar(self, chave, tipo, prefere_local):
        tipos = self.por_texto.get(chave)
        if not tipos:
            return None
        ordem = [tipo, "explicit", "implicit", "fractured", "desecrated", "rune", "enchant", "crafted"]
        for t in ordem:
            cands = tipos.get(t)
            if not cands:
                continue
            cands = sorted(cands, key=lambda c: c[1] != prefere_local)
            return cands[0][0]
        return None


class Trade:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "application/json"})
        self.lim = _Limitador()
        self._dados = {}
        self._stats = {}
        self._taxas = None
        self._taxas_quando = 0
        self._ninja = {}
        self.trava = threading.Lock()

    # ---------- básico ----------
    def _req(self, tipo, metodo, url, **kw):
        self.lim.antes(tipo)
        try:
            r = self.s.request(metodo, url, timeout=15, **kw)
        except requests.RequestException as e:
            raise RuntimeError(f"Sem conexão com o site de trade ({e.__class__.__name__}).")
        self.lim.depois(tipo, r)
        if r.status_code == 429:
            raise LimiteAtingido(int(r.headers.get("Retry-After", "60") or 60))
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message", r.text[:200])
            except ValueError:
                msg = r.text[:200]
            raise RuntimeError(f"O site de trade respondeu {r.status_code}: {msg}")
        return r.json()

    def dados(self, nome, idioma="en"):
        """nome: stats | items | static | leagues | filters"""
        chave = (nome, idioma)
        with self.trava:
            if chave in self._dados:
                return self._dados[chave]
        arq = os.path.join(PASTA_CACHE, f"{nome}_{idioma}.json")
        validade = 600 if nome == "leagues" else 12 * 3600
        d = None
        if os.path.exists(arq) and time.time() - os.path.getmtime(arq) < validade:
            try:
                with open(arq, encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = None
        if d is None:
            try:
                d = self._req("data", "GET", f"{HOSTS[idioma]}/api/trade2/data/{nome}")["result"]
                with open(arq, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False)
            except Exception as e:
                if os.path.exists(arq):  # cache velho é melhor que nada
                    log("dados: usando cache antigo de", nome, idioma, e)
                    with open(arq, encoding="utf-8") as f:
                        d = json.load(f)
                else:
                    raise
        with self.trava:
            self._dados[chave] = d
        return d

    def stats(self, idioma):
        if idioma not in self._stats:
            self._stats[idioma] = IndiceStats(self.dados("stats", idioma))
        return self._stats[idioma]

    def ligas(self):
        return [l for l in self.dados("leagues") if l.get("realm", "poe2") == "poe2"]

    def liga_padrao(self):
        """A liga de trade mais nova que não é Standard nem Hardcore puro."""
        ls = [l["id"] for l in self.ligas()]
        temporarias = [l for l in ls if l not in ("Standard", "Hardcore") and "HC" not in l
                       and "Hardcore" not in l and "SSF" not in l and "Solo" not in l]
        return temporarias[0] if temporarias else (ls[0] if ls else "Standard")

    # ---------- busca de itens ----------
    def buscar(self, liga, consulta, idioma="en"):
        url = f"{HOSTS[idioma]}/api/trade2/search/poe2/{requests.utils.quote(liga)}"
        log("busca", idioma, json.dumps(consulta, ensure_ascii=False)[:600])
        return self._req("search", "POST", url, json=consulta)

    def detalhes(self, ids, query_id, idioma="en"):
        saida = []
        for i in range(0, len(ids), 10):
            lote = ",".join(ids[i:i + 10])
            url = f"{HOSTS[idioma]}/api/trade2/fetch/{lote}?query={query_id}"
            saida += [r for r in self._req("fetch", "GET", url).get("result", []) if r]
        return saida

    def url_site(self, liga, query_id, idioma="en"):
        return HOSTS[idioma] + "/trade2/search/poe2/{}/{}".format(requests.utils.quote(liga), query_id)

    # ---------- câmbio ----------
    def cambio(self, liga, tenho, quero, status="online"):
        """Ofertas de quem vende `quero` pedindo `tenho`. Retorna lista de (tenho_por_1_quero, estoque)."""
        url = f"{HOSTS['en']}/api/trade2/exchange/poe2/{requests.utils.quote(liga)}"
        consulta = {"query": {"status": {"option": status}, "have": [tenho], "want": [quero]},
                    "sort": {"have": "asc"}, "engine": "new"}
        d = self._req("exchange", "POST", url, json=consulta)
        ofertas = []
        for v in (d.get("result") or {}).values():
            for o in v.get("listing", {}).get("offers", []):
                ex, it = o.get("exchange", {}), o.get("item", {})
                if ex.get("amount") and it.get("amount"):
                    ofertas.append((ex["amount"] / it["amount"], it.get("stock", 0)))
        return ofertas, d.get("id")

    @staticmethod
    def preco_tipico(ofertas, n=10):
        """Mediana das ofertas mais baratas, ignorando quem tem estoque mínimo (iscas)."""
        boas = [p for p, est in ofertas if est >= 2] or [p for p, _ in ofertas]
        boas = sorted(boas)[:n]
        return statistics.median(boas) if boas else None

    # ---------- poe.ninja (cotações por volume real de trocas) ----------
    TIPOS_NINJA = ("Currency", "Fragments", "Runes", "Essences", "Omens", "SoulCores", "Idols", "Abyss",
                   "UncutGems", "LineageSupportGems", "Expedition", "Ritual", "Delirium", "Breach")

    def ninja(self, liga, tipos=("Currency",)):
        """{id: valor_em_divine}, mais '_div_ex' (exalted por divine) e '_chaos_por_div'."""
        cache = self._ninja.get(liga)
        if not cache or time.time() - cache["_quando"] > 900:
            cache = {"_quando": time.time(), "_tipos": set()}
            self._ninja[liga] = cache
        for tipo in tipos:
            if tipo in cache["_tipos"]:
                continue
            url = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
            try:
                r = self.s.get(url, params={"league": liga, "type": tipo}, timeout=12)
                if r.status_code != 200:
                    cache["_tipos"].add(tipo)
                    continue
                d = r.json()
            except (requests.RequestException, ValueError) as e:
                log("ninja", tipo, e)
                continue
            cache["_tipos"].add(tipo)
            rates = (d.get("core") or {}).get("rates") or {}
            if rates.get("exalted"):
                cache["_div_ex"] = float(rates["exalted"])
            if rates.get("chaos"):
                cache["_chaos_por_div"] = float(rates["chaos"])
            for ln in d.get("lines", []):
                if ln.get("id") and ln.get("primaryValue") is not None:
                    cache[ln["id"]] = float(ln["primaryValue"])
        return cache

    def valor_ninja_ex(self, liga, sid):
        """Valor de uma moeda/fragmento em Exalted pelo poe.ninja, ou None."""
        c = self.ninja(liga)
        if sid not in c:
            c = self.ninja(liga, self.TIPOS_NINJA)
        if sid in c and c.get("_div_ex"):
            return c[sid] * c["_div_ex"]
        return None

    def taxas(self, liga):
        """Quantos Exalted vale cada moeda principal. Atualiza a cada 15 min."""
        if self._taxas and time.time() - self._taxas_quando < 900 and self._taxas.get("_liga") == liga:
            return self._taxas
        t = {"exalted": 1.0, "_liga": liga}
        c = self.ninja(liga)
        if c.get("_div_ex"):
            t["divine"] = c["_div_ex"]
            if c.get("_chaos_por_div"):
                t["chaos"] = c["_div_ex"] / c["_chaos_por_div"]
            for k in ("annul", "mirror", "regal", "alch", "vaal"):
                if k in c:
                    t[k] = c[k] * c["_div_ex"]
            t["_fonte"] = "poe.ninja"
        else:   # sem poe.ninja: usa o câmbio do próprio site
            for moeda in ("divine", "chaos"):
                try:
                    ofertas, _ = self.cambio(liga, "exalted", moeda)
                    p = self.preco_tipico(ofertas)
                    if p:
                        t[moeda] = p
                except LimiteAtingido:
                    break
                except Exception as e:
                    log("taxa", moeda, e)
            t["_fonte"] = "site de trade"
        self._taxas, self._taxas_quando = t, time.time()
        return t
