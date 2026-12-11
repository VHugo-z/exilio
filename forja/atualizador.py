"""Atualização do próprio Exílio pela página de downloads (releases) do GitHub.

O app consulta a versão mais nova; se for maior que a dele, oferece atualizar. A atualização baixa o
Exilio.exe novo, confere o SHA-256 publicado junto, e um pequeno script troca o arquivo depois que o
app fecha e abre a versão nova."""
import hashlib
import os
import html
import re
import subprocess
import sys
import tempfile
import time

import requests

from .base import PASTA_DADOS, VERSAO, ler_json, gravar_json, log

REPO = "VHugo-z/exilio"   # dono/repositório da página de downloads
API = "https://api.github.com/repos/{repo}/releases/latest"
UA = {"User-Agent": f"Exilio/{VERSAO}"}
ARQ = os.path.join(PASTA_DADOS, "atualizacao.json")
PASTA_BAIXAR = os.path.join(PASTA_DADOS, "atualizacao")
CONFERIR_SEG = 6 * 3600
PAGINA_ULTIMA = "https://github.com/{repo}/releases/latest"   # redireciona para .../tag/vX.Y.Z


def versao_publicada():
    """Pergunta leve: só lê para onde a página "latest" redireciona (não usa a API, que tem limite por hora)."""
    # logo depois de publicar, os servidores do GitHub levam alguns minutos para concordar sobre a "latest";
    # por isso pergunta a dois lugares (redirecionamento e lista de versões) e fica com a maior
    achadas = []
    try:
        r = requests.head(PAGINA_ULTIMA.format(repo=REPO), headers=UA, timeout=15, allow_redirects=False)
        achadas += re.findall(r"/tag/v?([\d.]+)", r.headers.get("location", ""))
    except requests.RequestException:
        pass
    try:
        r = requests.get(f"https://github.com/{REPO}/releases.atom", headers=UA, timeout=15)
        achadas += re.findall(r"/releases/tag/v?([\d.]+)", r.text)
    except requests.RequestException:
        pass
    return max(achadas, key=_tupla) if achadas else None


def _tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4]) or (0,)


def ativo():
    return "/" in REPO and not REPO.startswith("COLOQUE") and getattr(sys, "frozen", False)


def _pela_pagina(versao):
    """Plano B quando a API do GitHub recusa (limite de 60 consultas por hora): lê a página da versão."""
    url = f"https://github.com/{REPO}/releases/tag/v{versao}"
    h = requests.get(url, headers=UA, timeout=20)
    h.raise_for_status()
    m = re.search(r"SHA-?256[^\n<]{0,40}?\b([0-9a-fA-F]{64})\b", h.text)
    if not m:
        return None
    corpo = re.search(r'data-test-selector="body-content"[^>]*>(.*?)</div>', h.text, re.S)
    notas = ""
    if corpo:
        notas = re.sub(r"(?is)<hr.*$", "", corpo.group(1))
        notas = re.sub(r"<br\s*/?>|</p>|</li>", "\n", notas)
        notas = html.unescape(re.sub(r"<[^>]+>", "", notas)).strip()
    return {"versao": versao, "notas": notas,
            "url": f"https://github.com/{REPO}/releases/download/v{versao}/Exilio.exe",
            "sha256": m.group(1).lower(), "tamanho": 0}


def conferir(forcar=False):
    """Devolve {'versao','notas','url','sha256','tamanho'} se há versão nova, senão None."""
    if not ativo():
        return None
    e = ler_json(ARQ, {})
    try:
        pub = versao_publicada()
    except requests.RequestException:
        pub = None
    if pub and _tupla(pub) <= _tupla(VERSAO):
        return None          # nada novo: nem chega a consultar a API
    guardada = e.get("ultima", {})
    if pub and _tupla(guardada.get("versao")) == _tupla(pub) and guardada.get("sha256"):
        forcar = False       # a consulta guardada já é desta versão: não gasta a API
    elif pub and _tupla(guardada.get("versao")) < _tupla(pub):
        forcar = True        # saiu uma versão depois da consulta guardada
    # só reaproveita a consulta anterior se ela já apontava versão nova (senão pergunta de novo ao GitHub)
    if not forcar and (pub or time.time() - e.get("conferido", 0) < CONFERIR_SEG) and "ultima" in e \
            and _tupla(e["ultima"].get("versao")) > _tupla(VERSAO):
        rel = e["ultima"]
    elif pub:
        try:
            rel = _pela_api()
        except requests.RequestException:
            rel = _pela_pagina(pub)      # API no limite: a página da versão tem o mesmo SHA-256
        if not rel:
            return None
        e.update(conferido=time.time(), ultima=rel)
        gravar_json(ARQ, e)
    else:
        rel = _pela_api()
        if not rel:
            return None
        e.update(conferido=time.time(), ultima=rel)
        gravar_json(ARQ, e)
    if _tupla(rel["versao"]) > _tupla(VERSAO) and rel.get("sha256"):
        return rel
    return None


def _pela_api():
    r = requests.get(API.format(repo=REPO), headers=UA, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    j = r.json()
    exe = next((a for a in j.get("assets", []) if a["name"].lower() == "exilio.exe"), None)
    if not exe:
        return None
    corpo = j.get("body") or ""
    sha = (exe.get("digest") or "").replace("sha256:", "")
    m = re.search(r"SHA-?256[^\n<]{0,40}?\b([0-9a-fA-F]{64})\b", corpo)
    if m:
        sha = m.group(1)
    notas = re.sub(r"(?is)\n*-{3,}.*$", "", corpo).strip()
    return {"versao": j.get("tag_name", "").lstrip("vV"), "notas": notas, "url": exe["browser_download_url"],
            "sha256": sha.lower(), "tamanho": exe.get("size", 0)}


def baixar(rel, progresso=None):
    """Baixa e confere. Devolve o caminho do exe novo."""
    os.makedirs(PASTA_BAIXAR, exist_ok=True)
    destino = os.path.join(PASTA_BAIXAR, f"Instalar-Exilio-{rel['versao']}.exe")
    h = hashlib.sha256()
    feito = 0
    with requests.get(rel["url"], headers=UA, timeout=60, stream=True) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or rel.get("tamanho") or 0)
        with open(destino + ".part", "wb") as f:
            for bloco in r.iter_content(1 << 16):
                f.write(bloco)
                h.update(bloco)
                feito += len(bloco)
                if progresso and total:
                    progresso(int(feito * 100 / total))
    if h.hexdigest().lower() != rel["sha256"]:
        os.remove(destino + ".part")
        raise ValueError("O arquivo baixado não confere com o publicado (SHA-256). Atualização cancelada.")
    os.replace(destino + ".part", destino)
    return destino


def instalar_e_reabrir(instalador):
    """Roda o instalador em modo atualização (sem perguntas) para a pasta deste app.
    Ele espera o app fechar, troca o arquivo e abre a versão nova. Quem chama deve sair do app logo depois."""
    pasta = os.path.dirname(os.path.normpath(sys.executable))
    args = [instalador, "--atualizar", "--pasta", pasta]
    for flags in (0x00000008 | 0x01000000, 0x00000008):   # separado e fora do "job" do app, se der
        try:
            subprocess.Popen(args, creationflags=flags, close_fds=True, cwd=tempfile.gettempdir())
            break
        except OSError:
            continue


def limpar_sobras():
    """Apaga o exe antigo renomeado e instaladores já usados."""
    try:
        antigo = os.path.normpath(sys.executable) + ".antigo"
        if getattr(sys, "frozen", False) and os.path.exists(antigo):
            os.remove(antigo)
    except OSError:
        pass
    if os.path.isdir(PASTA_BAIXAR):
        for f in os.listdir(PASTA_BAIXAR):
            try:
                os.remove(os.path.join(PASTA_BAIXAR, f))
            except OSError:
                pass
