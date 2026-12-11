"""Conselheiro de build: usa o Claude Code instalado (login do próprio usuário, sem chave de API)."""
import json
import os
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal

from .base import PASTA_DADOS, log, recurso

SEM_JANELA = 0x08000000  # CREATE_NO_WINDOW

INSTRUCOES = """Você é o conselheiro de build do "Exílio", um assistente pessoal de Path of Exile 2.
Fale em português do Brasil, direto e prático, como um amigo veterano do jogo.

Regras:
- Responda curto primeiro (veredito em 1–2 linhas) e depois explique o porquê em tópicos curtos.
- Sempre leve em conta a build, o nível, o ato e o equipamento do jogador que aparecem abaixo.
- Ao avaliar um item: diga se é upgrade para ESTA build, quais mods importam, quais são lixo para ela, e se vale mais vender.
- Ao sugerir passivas, gemas ou suportes: explique pelas TAGS da skill (Attack, Spell, Projectile, Area, elemento...).
- O jogo acabou de receber a versão 1.0 (lançada em 11/12/2026). Números, gemas e passivas podem ter mudado em relação ao que você sabe.
  Se não tiver certeza de um nome ou número atual, diga isso claramente em vez de inventar.
  Se a pesquisa na web estiver disponível, use-a para conferir nomes, notas de patch e builds atuais (poe2db, maxroll, poe.ninja, site oficial).
- Prioridades de defesa para quem está upando: resistências elementais no máximo (75%) antes do endgame, vida/ES subindo, velocidade de movimento nas botas.
- DESTAQUE: coloque entre ⟦ e ⟧ cada trecho que vem da build ou da classe do jogador, para ele ver de cara o que
  importa para ELE. Ex.: "⟦a Sombra de adagas vai de evasão⟧", "⟦sua build precisa de Destreza⟧",
  "⟦seus ataques são físicos, então dano físico na arma vale muito⟧". Use só para isso, em frases curtas, e feche sempre.
- Nunca recomende programas que leiam a memória do jogo ou automatizem ações (é proibido pelos termos da GGG).
"""


def achar_claude(cfg_caminho=""):
    cands = []
    if cfg_caminho:
        cands.append(cfg_caminho)
    ad = os.environ.get("APPDATA", "")
    cands.append(os.path.join(ad, "npm", "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe"))
    cands.append(os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe"))
    w = shutil.which("claude.exe") or shutil.which("claude")
    if w and w.lower().endswith(".exe"):
        cands.append(w)
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


def guia_basico():
    try:
        with open(recurso("conhecimento", "guia_basico.md"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def montar_contexto(perfil, estado_log, resumo_build="", equip=None):
    b = perfil.get("build", {})
    linhas = ["# Personagem do jogador"]
    if estado_log and estado_log.personagem:
        linhas.append(f"- Detectado no jogo: {estado_log.resumo()}")
        if estado_log.aviso_nivel():
            linhas.append(f"- Situação de nível: {estado_log.aviso_nivel()}")
    rotulos = [("classe", "Classe/ascensão"), ("skill", "Skill principal"), ("arma", "Arma"),
               ("dano", "Tipo de dano"), ("defesa", "Defesa"), ("liga", "Modo/liga"), ("objetivo", "Objetivo"),
               ("notas", "Notas do jogador")]
    for k, r in rotulos:
        if b.get(k):
            linhas.append(f"- {r}: {b[k]}")
    if resumo_build:
        linhas.append("\n# Build que o jogador está seguindo\n" + resumo_build)
    if equip is None:
        equip = perfil.get("equipamento", {})
    if equip:
        linhas.append("\n# Equipamento atual (texto copiado do jogo)")
        for slot, txt in equip.items():
            linhas.append(f"\n## {slot}\n```\n{txt.strip()}\n```")
    return "\n".join(linhas)


class Conselheiro(QThread):
    pedaco = Signal(str)
    status = Signal(str)
    terminou = Signal(str, str)   # texto completo, erro

    def __init__(self, cfg, pergunta, contexto, historico=None, parent=None):
        super().__init__(parent)
        self.cfg, self.pergunta, self.contexto = cfg, pergunta, contexto
        self.historico = historico or []
        self.proc = None
        self._parar = False

    def parar(self):
        self._parar = True
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass

    def run(self):
        exe = achar_claude(self.cfg.get("claude_exe", ""))
        if not exe:
            self.terminou.emit("", "Não achei o Claude Code instalado. Instale com: npm install -g @anthropic-ai/claude-code "
                                   "e faça login uma vez rodando 'claude' no terminal.")
            return
        sistema = INSTRUCOES + "\n\n# Base de conhecimento (guia do básico)\n\n" + guia_basico() + "\n\n" + self.contexto
        arq_sis = os.path.join(PASTA_DADOS, "_prompt_conselheiro.md")
        with open(arq_sis, "w", encoding="utf-8") as f:
            f.write(sistema)
        conversa = ""
        for q, r in self.historico[-6:]:
            conversa += f"[Jogador]: {q}\n[Você]: {r}\n\n"
        prompt = (f"Conversa até agora:\n{conversa}\n" if conversa else "") + f"[Jogador]: {self.pergunta}"
        web = self.cfg.get("pesquisar_web", True)
        cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               "--model", self.cfg.get("modelo_claude", "sonnet"), "--no-session-persistence",
               "--system-prompt-file", arq_sis, "--setting-sources", "", "--strict-mcp-config"]
        if web:
            cmd += ["--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch,WebFetch"]
        else:
            cmd += ["--tools", ""]
        texto, erro = "", ""
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         cwd=PASTA_DADOS, creationflags=SEM_JANELA)
            self.proc.stdin.write(prompt.encode("utf-8"))
            self.proc.stdin.close()
            for bruto in self.proc.stdout:
                if self._parar:
                    break
                try:
                    ev = json.loads(bruto.decode("utf-8", "replace"))
                except ValueError:
                    continue
                t = ev.get("type")
                if t == "stream_event":
                    e = ev.get("event", {})
                    if e.get("type") == "content_block_delta" and e.get("delta", {}).get("type") == "text_delta":
                        s = e["delta"]["text"]
                        texto += s
                        self.pedaco.emit(s)
                    elif e.get("type") == "content_block_start":
                        cb = e.get("content_block", {})
                        if cb.get("type") in ("server_tool_use", "tool_use"):
                            self.status.emit("Pesquisando na web…")
                            if texto and not texto.endswith("\n"):
                                texto += "\n\n"
                                self.pedaco.emit("\n\n")
                elif t == "result":
                    if ev.get("is_error"):
                        erro = str(ev.get("result") or ev.get("error") or "erro do Claude")
                    elif not texto:
                        texto = ev.get("result", "")
                        self.pedaco.emit(texto)
            self.proc.wait(timeout=10)
            if not texto and not erro:
                err = self.proc.stderr.read().decode("utf-8", "replace")[-600:]
                erro = err.strip() or "O Claude não respondeu."
        except Exception as e:
            erro = f"Falha ao chamar o Claude: {e}"
            log("conselheiro", erro)
        if self._parar:
            erro = erro or "Cancelado."
        self.terminou.emit(texto, erro)
