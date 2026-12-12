"""Imagens dos itens (a arte que o jogo mostra no inventário).

Fontes:
- anúncios do site de trade oficial: cada anúncio traz a imagem do item (vale também para únicos);
  o app guarda nome -> imagem para usar depois em qualquer tela;
- bases, gemas e moedas pelo nome em inglês: o RePoE diz o arquivo de arte de cada uma, e a imagem vem do
  CDN do poe2db (cdn.poe2db.tw), que guarda essas artes.

Cada imagem é baixada uma vez só e fica em dados/cache/img como PNG.
"""
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage, QPixmap

from .base import PASTA_CACHE, VERSAO, log

PASTA_IMG = os.path.join(PASTA_CACHE, "img")
ARQ_APRENDIDAS = os.path.join(PASTA_CACHE, "icones.json")
CDN_ARTE = "https://cdn.poe2db.tw/image/"
UA = {"User-Agent": f"Exilio/{VERSAO} (assistente pessoal de PoE2)"}

_trava = threading.Lock()
_aprendidas = None      # nome do item (qualquer idioma) -> url da imagem
_artes = None           # nome em inglês -> arquivo de arte (Art/2DItems/...dds)
_mudou = False


def url_da_arte(dds):
    """'Art/2DItems/Armours/Helmets/HelmetInt01.dds' -> url da imagem no CDN do poe2db."""
    if not dds:
        return None
    return CDN_ARTE + dds.replace("\\", "/").rsplit(".", 1)[0] + ".webp"


def _carregar_aprendidas():
    global _aprendidas
    if _aprendidas is None:
        try:
            with open(ARQ_APRENDIDAS, encoding="utf-8") as f:
                _aprendidas = json.load(f)
        except (OSError, ValueError):
            _aprendidas = {}
    return _aprendidas


def _carregar_artes():
    global _artes
    if _artes is None:
        try:
            from . import crafting as C
            d = C._ler() or {}
            _artes = dict(d.get("artes") or {})
            for b in (d.get("bases") or {}).values():
                if b.get("art"):
                    _artes.setdefault(b["nome"], b["art"])
        except Exception as e:
            log("imagens: artes", repr(e))
            _artes = {}
    return _artes


def esquecer_artes():
    """Os dados de crafting mudaram: relê o mapa de artes na próxima consulta."""
    global _artes
    _artes = None


def aprender(item):
    """Guarda a imagem de um item visto num anúncio do site de trade (dict 'item' da API)."""
    global _mudou
    url = (item or {}).get("icon")
    if not url:
        return
    nomes = {item.get("typeLine"), item.get("baseType")}
    if (item.get("rarity") or "").lower() == "unique" and item.get("name"):
        nomes = {item["name"]}      # a arte do único é própria; não serve para a base
    with _trava:
        apr = _carregar_aprendidas()
        for n in nomes:
            if n and apr.get(n) != url:
                apr[n] = url
                _mudou = True


def salvar_aprendidas():
    global _mudou
    with _trava:
        if not _mudou or _aprendidas is None:
            return
        try:
            os.makedirs(PASTA_CACHE, exist_ok=True)
            with open(ARQ_APRENDIDAS + ".tmp", "w", encoding="utf-8") as f:
                json.dump(_aprendidas, f, ensure_ascii=False)
            os.replace(ARQ_APRENDIDAS + ".tmp", ARQ_APRENDIDAS)
            _mudou = False
        except OSError as e:
            log("imagens: salvar", repr(e))


def url_item(base=None, unico=None):
    """Url da imagem de um item: pelo nome do único, pela base (qualquer idioma, se já vista no trade) ou
    pelo nome em inglês da base/gema/moeda."""
    with _trava:
        apr = _carregar_aprendidas()
        if unico and apr.get(unico):
            return apr[unico]
        if base and apr.get(base):
            return apr[base]
    artes = _carregar_artes()
    for n in (unico, base):
        if n and artes.get(n):
            return url_da_arte(artes[n])
    return None


def _arquivo(url):
    return os.path.join(PASTA_IMG, hashlib.md5(url.encode("utf-8")).hexdigest() + ".png")


class _Carregador(QObject):
    pronto = Signal(str)        # url que acabou de baixar
    aprendeu = Signal()         # descobriu a imagem de um item pelo site de trade

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.s = requests.Session()
        self.s.headers.update(UA)
        self.pendentes = set()
        self.falhas = set()
        self.cache = {}         # (url, tam) -> QPixmap
        self.procurados = set() # itens já procurados no site de trade nesta sessão
        self.fila_trade = ThreadPoolExecutor(max_workers=1)

    def caminho(self, url):
        """Arquivo local da imagem, ou None (e pede o download)."""
        if not url:
            return None
        arq = _arquivo(url)
        if os.path.exists(arq):
            return arq
        self._pedir(url)
        return None

    def pixmap(self, url, tam=32):
        if not url:
            return None
        chave = (url, tam)
        if chave in self.cache:
            return self.cache[chave]
        arq = self.caminho(url)
        if not arq:
            return None
        pm = QPixmap(arq)
        if pm.isNull():
            return None
        pm = pm.scaled(tam, tam, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.cache[chave] = pm
        return pm

    def procurar_no_trade(self, trade, liga, idioma, base=None, unico=None):
        """Descobre a imagem de um item que o app ainda não conhece (nome em português, por exemplo) com 1 busca
        no site de trade. Só busca se sobrar folga no limite do site; cada item é procurado uma vez por sessão."""
        chave = (unico or "", base or "")
        if not (base or unico) or chave in self.procurados or len(self.procurados) >= 30:
            return
        self.procurados.add(chave)
        self.fila_trade.submit(self._procurar, trade, liga, idioma, base, unico)

    def _procurar(self, trade, liga, idioma, base, unico):
        try:
            # espera folga no limite do site (as buscas de preço do usuário têm prioridade)
            for _ in range(90):
                if trade.lim.sobra("search") >= 3 and trade.lim.sobra("fetch") >= 3:
                    break
                time.sleep(2)
            else:
                with _trava:
                    self.procurados.discard((unico or "", base or ""))   # tenta de novo outra hora
                return
            q = {"query": {"status": {"option": "any"}, "stats": [{"type": "and", "filters": []}]}}
            if base:
                q["query"]["type"] = base
            if unico:
                q["query"]["name"] = unico
            r = trade.buscar(liga() if callable(liga) else liga, q, idioma)
            ids = r.get("result", [])[:1]
            if not ids:
                return
            for d in trade.detalhes(ids, r["id"], idioma):
                aprender(d.get("item"))
            salvar_aprendidas()
            self.aprendeu.emit()
        except Exception as e:
            log("imagem pelo trade", base, unico, repr(e))

    def _pedir(self, url):
        with _trava:
            if url in self.pendentes or url in self.falhas:
                return
            self.pendentes.add(url)
        self.pool.submit(self._baixar, url)

    def _baixar(self, url):
        ok = False
        try:
            r = self.s.get(url, timeout=20)
            if r.status_code == 200 and r.content:
                img = QImage.fromData(r.content)
                if not img.isNull():
                    os.makedirs(PASTA_IMG, exist_ok=True)
                    arq = _arquivo(url)
                    img.save(arq + ".tmp.png", "PNG")
                    os.replace(arq + ".tmp.png", arq)
                    ok = True
        except Exception as e:
            log("imagem", url[:80], repr(e))
        with _trava:
            self.pendentes.discard(url)
            if not ok:
                self.falhas.add(url)
        if ok:
            self.pronto.emit(url)


_carregador = None


def carregador():
    """O carregador único do app (crie depois do QApplication)."""
    global _carregador
    if _carregador is None:
        _carregador = _Carregador()
    return _carregador


def html_img(url, tam=32):
    """<img> para usar em QTextBrowser (vazio enquanto a imagem não baixou)."""
    arq = carregador().caminho(url) if url else None
    if not arq:
        return ""
    # caminho codificado: pastas com ' ou & (ex.: "MY SFX'S", "Zeff&Jarvis") quebravam o <img>
    from urllib.parse import quote
    src = "file:///" + quote(os.path.abspath(arq).replace(os.sep, "/"), safe="/:")
    return f'<img src="{src}" height="{tam}" style="vertical-align:middle">'
