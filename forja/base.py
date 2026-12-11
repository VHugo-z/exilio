"""Caminhos, configuração e log do app."""
import json
import os
import sys
import threading
import time

APP_NOME = "Exílio"
VERSAO = "1.2.10"

if getattr(sys, "frozen", False):
    PASTA_APP = os.path.dirname(sys.executable)
    PASTA_RECURSOS = getattr(sys, "_MEIPASS", PASTA_APP)
else:
    PASTA_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    PASTA_RECURSOS = PASTA_APP

PASTA_DADOS = os.path.join(PASTA_APP, "dados")
PASTA_CACHE = os.path.join(PASTA_DADOS, "cache")
os.makedirs(PASTA_CACHE, exist_ok=True)

ARQ_CONFIG = os.path.join(PASTA_DADOS, "config.json")
ARQ_PERFIL = os.path.join(PASTA_DADOS, "perfil.json")
ARQ_HISTORICO = os.path.join(PASTA_DADOS, "historico_precos.json")
ARQ_LOG = os.path.join(PASTA_DADOS, "log.txt")


def recurso(*partes):
    return os.path.join(PASTA_RECURSOS, "forja", *partes)


CONFIG_PADRAO = {
    "liga": "",                    # vazio = escolher automaticamente a liga de trade mais nova
    "idioma_cliente": "auto",      # auto | en | pt
    "atalho_preco": "ctrl+d",
    "atalho_janela": "ctrl+shift+f",
    "so_com_jogo_em_foco": True,
    "status_mercado": "securable", # securable = compra instantânea | online | any
    "porcentagem_minima": 90,      # mínimo de cada mod na busca, em % do valor do item
    "client_txt": "",              # vazio = detectar
    "modelo_claude": "sonnet",
    "pesquisar_web": True,
    "claude_exe": "",              # vazio = detectar
    "restaurar_clipboard": True,
    "overlay_largura": 460,
}


class Config(dict):
    def __init__(self):
        super().__init__(CONFIG_PADRAO)
        try:
            with open(ARQ_CONFIG, encoding="utf-8") as f:
                self.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.salvar()

    def salvar(self):
        tmp = ARQ_CONFIG + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self, f, ensure_ascii=False, indent=2)
        os.replace(tmp, ARQ_CONFIG)


def ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def gravar_json(caminho, dados):
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)


_trava_log = threading.Lock()


def log(*partes):
    linha = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(p) for p in partes)
    with _trava_log:
        try:
            if os.path.exists(ARQ_LOG) and os.path.getsize(ARQ_LOG) > 2_000_000:
                os.replace(ARQ_LOG, ARQ_LOG + ".old")
            with open(ARQ_LOG, "a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except OSError:
            pass
