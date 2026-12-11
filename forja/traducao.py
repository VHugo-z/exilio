"""Descrições das passivas em português.

1. Usa a tradução oficial do jogo (textos do site de trade em inglês e em português, ligados pelo mesmo id).
2. O que o site não tem foi traduzido com o Claude usando a oficial como glossário (recursos/traducao_pt.json).
3. Se a árvore ganhar frases novas (patch), elas podem ser traduzidas e guardadas em dados/cache/traducao_pt.json.
Os nomes das passivas ficam em inglês, como pedido.
"""
import json
import os
import re
import subprocess

from .base import PASTA_CACHE, PASTA_DADOS, log, recurso

R_NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")
ARQ_CACHE = os.path.join(PASTA_CACHE, "traducao_pt.json")
SEM_JANELA = 0x08000000


def modelo(linha):
    """'+10% to Fire Resistance' -> ('{0}% to Fire Resistance', ['+10'])"""
    nums = []

    def troca(m):
        nums.append(m.group(0))
        return "{%d}" % (len(nums) - 1)
    return R_NUM.sub(troca, linha.strip()), nums


def _ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def glossario_oficial(stats_en, stats_pt):
    """Pares inglês -> português do próprio jogo (só frases com até 1 número, para não trocar a ordem)."""
    def mapa(d):
        m = {}
        for g in d or []:
            for e in g.get("entries", []):
                m[e["id"]] = e["text"]
        return m
    me, mp = mapa(stats_en), mapa(stats_pt)
    out = {}
    for k, t in me.items():
        if k not in mp:
            continue
        a, na = modelo(t.replace("#", "1"))
        b, nb = modelo(mp[k].replace("#", "1"))
        if len(na) == len(nb) <= 1:
            out.setdefault(a, b)
    return out


class Tradutor:
    def __init__(self, trade=None):
        self.mapa = {}
        self.glossario = {}
        self.mapa.update(_ler(recurso("recursos", "traducao_pt.json")))
        self.mapa.update(_ler(ARQ_CACHE))
        if trade:
            try:
                g = glossario_oficial(trade.dados("stats", "en"), trade.dados("stats", "pt"))
                self.glossario = g
                for k, v in g.items():
                    self.mapa.setdefault(k, v)
            except Exception as e:
                log("tradução: sem glossário oficial", e)

    def linha(self, txt):
        partes = []
        for l in txt.split("\n"):
            m, nums = modelo(l)
            pt = self.mapa.get(m)
            if pt is None:
                partes.append(l)
                continue
            try:
                partes.append(pt.format(*nums))
            except (IndexError, KeyError, ValueError):
                partes.append(l)
        return "\n".join(partes)

    def faltando(self, linhas):
        return sorted({m for t in linhas for l in t.split("\n") if l.strip() and (m := modelo(l)[0]).strip()}
                      - set(self.mapa))

    def guardar(self, novos):
        cache = _ler(ARQ_CACHE)
        cache.update(novos)
        self.mapa.update(novos)
        os.makedirs(os.path.dirname(ARQ_CACHE), exist_ok=True)
        with open(ARQ_CACHE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=0)


PROMPT = """Traduza para o português do Brasil as frases abaixo, que são descrições de passivas do Path of Exile 2.
Regras:
- Use EXATAMENTE os termos do cliente oficial em português; o glossário abaixo mostra como o jogo traduz.
- Mantenha os marcadores {0}, {1}... exatamente como estão (eles viram números). Não acrescente sinais + ou -.
- Responda SÓ com um objeto JSON: {"frase em inglês": "tradução", ...}, com todas as frases.

Glossário oficial (inglês => português):
GLOSSARIO

Frases:
FRASES
"""


def traduzir_com_claude(exe, frases, glossario, modelo_ia="sonnet", lote=120, aviso=None):
    """Traduz em lotes usando o Claude Code (login do usuário). Devolve {inglês: português}."""
    gl = "\n".join(f"{k} => {v}" for k, v in list(glossario.items())[:260])
    out = {}
    for i in range(0, len(frases), lote):
        parte = frases[i:i + lote]
        if aviso:
            aviso(f"Traduzindo passivas {i + 1}-{i + len(parte)} de {len(frases)}…")
        prompt = PROMPT.replace("GLOSSARIO", gl).replace("FRASES", "\n".join(parte))
        cmd = [exe, "-p", "--output-format", "text", "--model", modelo_ia, "--no-session-persistence",
               "--setting-sources", "", "--strict-mcp-config", "--tools", ""]
        try:
            r = subprocess.run(cmd, input=prompt.encode("utf-8"), capture_output=True, timeout=600,
                               cwd=PASTA_DADOS, creationflags=SEM_JANELA)
            txt = r.stdout.decode("utf-8", "replace")
            ini, fim = txt.find("{"), txt.rfind("}")
            dados = json.loads(txt[ini:fim + 1])
            for k, v in dados.items():
                if k in parte and isinstance(v, str) and sorted(re.findall(r"\{\d+\}", k)) == sorted(re.findall(r"\{\d+\}", v)):
                    out[k] = v
        except Exception as e:
            log("tradução lote", i, repr(e))
    return out


# ---------------------------------------------------------------- notas dos guias de build
ARQ_NOTAS = os.path.join(PASTA_CACHE, "notas_pt.json")
PROMPT_NOTAS = """Traduza para o português do Brasil as notas abaixo, escritas pelo autor de um guia de build do Path of Exile 2.
Regras:
- Mantenha EM INGLÊS os nomes próprios do jogo: habilidades, gemas, suportes, passivas, notáveis, ascensões, itens únicos,
  bases de item e moedas (ex.: Viper Strike, Brutality, Deadeye, Chaos Orb). O jogador usa esses nomes para buscar.
- Mantenha números, listas, quebras de linha e a ordem do texto. Não resuma, não acrescente nada, não comente.
- Responda SÓ com o texto traduzido.

Notas:
"""


def _chave_notas(texto):
    import hashlib
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def notas_traduzidas(texto):
    """Tradução já guardada das notas, ou None."""
    return _ler(ARQ_NOTAS).get(_chave_notas(texto))


def traduzir_notas(exe, texto, modelo_ia="sonnet"):
    """Traduz as notas do autor com o Claude Code (login do usuário) e guarda. Devolve o texto em português."""
    pronta = notas_traduzidas(texto)
    if pronta:
        return pronta
    cmd = [exe, "-p", "--output-format", "text", "--model", modelo_ia, "--no-session-persistence",
           "--setting-sources", "", "--strict-mcp-config", "--tools", ""]
    r = subprocess.run(cmd, input=(PROMPT_NOTAS + texto).encode("utf-8"), capture_output=True, timeout=600,
                       cwd=PASTA_DADOS, creationflags=SEM_JANELA)
    pt = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode != 0 or not pt:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[:200] or "o Claude não respondeu")
    cache = _ler(ARQ_NOTAS)
    cache[_chave_notas(texto)] = pt
    os.makedirs(os.path.dirname(ARQ_NOTAS), exist_ok=True)
    with open(ARQ_NOTAS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    os.replace(ARQ_NOTAS + ".tmp", ARQ_NOTAS)
    return pt
