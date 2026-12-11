"""Nome atual das gemas no jogo, tier e cor (atributo), a partir dos dados do Path of Building (PoE 2).

Guias do Maxroll trazem o código interno da gema (Metadata/Items/Gems/SupportGemScattershot), que às
vezes ficou com o nome antigo quando a GGG renomeou a gema (Scattershot -> Multishot I). Esta tabela
liga código -> nome do jogo. Vem uma cópia junto do app e ela é atualizada uma vez por dia (patch/1.0).
"""
import json
import os
import re
import time

import requests

from .base import PASTA_CACHE, log, recurso

URL = "https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/dev/src/Data/Gems.lua"
ARQ = os.path.join(PASTA_CACHE, "gemas.json")
VALIDADE = 24 * 3600
COR = {"str": "#d0614f", "dex": "#79c26a", "int": "#6f9ee0", "": "#b3a17f"}
NOME_COR = {"str": "vermelha (força)", "dex": "verde (destreza)", "int": "azul (inteligência)", "": "sem cor"}

_tab = None


def derivado(meta_ou_base):
    """'SupportGemScattershotTwo' -> 'Scattershot Two' (o nome que versões antigas do app guardavam)."""
    base = meta_ou_base.rsplit("/", 1)[-1]
    base = re.sub(r"^(SkillGem|SupportGem|Gem)", "", base)
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", base).strip()


def _ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _tabelas():
    global _tab
    if _tab is None:
        dados = _ler(recurso("recursos", "gemas.json"))
        dados.update(_ler(ARQ))
        por_base, por_nome, por_der = {}, {}, {}
        for meta, ent in dados.items():
            base = meta.rsplit("/", 1)[-1]
            limpo = re.sub(r":?\s*\{\d+\}", "", ent["nome"]).strip().lower()
            if limpo != ent["nome"].lower():
                por_nome.setdefault(limpo, ent)
            por_base[base] = ent
            por_nome.setdefault(ent["nome"].lower(), ent)
            por_der.setdefault(derivado(base).lower(), ent)
        _tab = (por_base, por_nome, por_der)
    return _tab


def achar(x):
    """Código interno, nome atual ou nome derivado antigo -> {'nome', 'tier', 'cor'} (ou None)."""
    if not x:
        return None
    por_base, por_nome, por_der = _tabelas()
    if "/" in x:
        return por_base.get(x.rsplit("/", 1)[-1]) or por_der.get(derivado(x).lower())
    k = x.lower()
    return por_nome.get(k) or por_der.get(k) or por_base.get(x)


def ajustar(build):
    """Troca nomes internos pelos nomes do jogo e acrescenta tier e cor em cada gema da build."""
    for p in build.get("perfis", []):
        for et in p.get("gemas", []):
            for grupo in et.get("grupos", []):
                for g in grupo:
                    ent = achar(g.get("meta") or g.get("nome"))
                    if ent:
                        nome = re.sub(r":?\s*\{\d+\}", "", ent["nome"]).strip()   # 'Spectre: {0}' -> 'Spectre'
                        g["nome"], g["tier"], g["cor"] = nome, ent.get("tier"), ent.get("cor", "")
    return build


def parse_lua(texto):
    out = {}
    for b in re.split(r'\n\t\["', texto)[1:]:
        def campo(k):
            m = re.search(r"\n\t\t" + k + r' = "?([^",\n]*)"?,', b)
            return m.group(1) if m else None
        gid, nome = campo("gameId"), campo("name")
        if not gid or not nome:
            continue
        req = max((int(campo("reqStr") or 0), "str"), (int(campo("reqDex") or 0), "dex"), (int(campo("reqInt") or 0), "int"))
        tags = (re.search(r"\n\t\ttags = \{([^}]*)\}", b) or [None, ""])[1]
        # de qual Uncut Gem sai: suporte, espírito (habilidades persistentes, como Heralds e auras) ou habilidade
        uncut = "suporte" if "/SupportGem" in gid else ("espirito" if re.search(r"\bpersistent = true", tags) else "skill")
        out.setdefault(gid, {"nome": nome, "tier": int(campo("Tier") or 0), "cor": req[1] if req[0] else "",
                             "uncut": uncut})
    return out


def atualizar():
    """Baixa a lista nova se a cópia tiver mais de 1 dia. Devolve True se mudou algo."""
    global _tab
    if os.path.isfile(ARQ) and time.time() - os.path.getmtime(ARQ) < VALIDADE \
            and '"uncut"' in open(ARQ, encoding="utf-8").read(4000):
        return False
    try:
        r = requests.get(URL, timeout=30, headers={"User-Agent": "ForjaDoExilio/1.1"})
        r.raise_for_status()
        dados = parse_lua(r.text)
        if len(dados) < 300:
            return False
        os.makedirs(os.path.dirname(ARQ), exist_ok=True)
        with open(ARQ, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
        _tab = None
        return True
    except Exception as e:
        log("gemas: sem atualização", repr(e))
        return False
