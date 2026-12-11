"""Gera forja/recursos/traducao_pt.json (rodar de novo quando a árvore mudar): .venv\\Scripts\\python gerar_traducao.py"""
import json
import os
import sys

from forja.advisor import achar_claude
from forja.arvore import Arvore
from forja.trade import Trade
from forja.traducao import glossario_oficial, modelo, traduzir_com_claude

ARQ = os.path.join("forja", "recursos", "traducao_pt.json")
t = Trade()
oficial = glossario_oficial(t.dados("stats", "en"), t.dados("stats", "pt"))
a = Arvore()
frases = sorted({modelo(l)[0] for n in a.nos.values() for s in n.stats for l in s.split("\n")})
atual = json.load(open(ARQ, encoding="utf-8")) if os.path.isfile(ARQ) else {}
usar = {f: oficial[f] for f in frases if f in oficial}
usar.update({f: atual[f] for f in frases if f in atual and f not in usar})
falta = [f for f in frases if f not in usar]
print(len(frases), "frases;", len(usar), "já traduzidas;", len(falta), "para traduzir", flush=True)
for rodada in range(2):
    if not falta:
        break
    novos = traduzir_com_claude(achar_claude(), falta, oficial, aviso=lambda s: print(s, flush=True))
    usar.update(novos)
    falta = [f for f in falta if f not in usar]
    json.dump(usar, open(ARQ, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("faltando:", len(falta))
