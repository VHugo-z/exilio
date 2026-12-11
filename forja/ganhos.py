"""Soma os modificadores das passivas: 'pegando este caminho você ganha…' e 'sua árvore dá no total…'."""
from .traducao import modelo


def _num(t):
    try:
        return float(t)
    except ValueError:
        return None


def somar(linhas):
    """Agrupa linhas iguais (tirando os números) e soma os valores.

    Devolve {modelo: {"vals": [soma por posição], "mais": bool, "qtd": n}} na ordem em que aparecem.
    """
    out = {}
    for t in linhas:
        for l in t.split("\n"):
            m, nums = modelo(l)
            if not m:
                continue
            vals = [_num(n) for n in nums]
            g = out.get(m)
            if g is None or any(v is None for v in vals) or len(g["vals"]) != len(vals):
                if g is None:
                    out[m] = {"vals": vals, "mais": any(n.startswith("+") for n in nums), "qtd": 1}
                else:
                    g["qtd"] += 1
                continue
            # só soma a 1ª posição em frases com mais de um número quando as outras são iguais (ex.: "a cada X")
            if len(vals) > 1 and vals[1:] != g["vals"][1:]:
                g["qtd"] += 1
                continue
            g["vals"][0] += vals[0]
            g["qtd"] += 1
    return out


def _fmt(v, mais):
    if v is None:
        return "?"
    s = f"{v:.2f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))
    return ("+" + s) if (mais and v > 0) else s


def linha(m, g):
    """Volta a frase em inglês com os números somados."""
    try:
        return m.format(*[_fmt(v, g["mais"]) for v in g["vals"]])
    except (IndexError, KeyError, ValueError):
        return m


def comparar(ganho, atual):
    """Para cada frase do ganho: (texto_ganho, texto_total_atual ou None, texto_total_novo)."""
    res = []
    for m, g in ganho.items():
        a = atual.get(m)
        novo = None
        if a and len(a["vals"]) == len(g["vals"]) and a["vals"][1:] == g["vals"][1:] and None not in a["vals"] + g["vals"]:
            novo = dict(a, vals=[a["vals"][0] + g["vals"][0]] + a["vals"][1:])
        res.append((linha(m, g), linha(m, a) if a else None, linha(m, novo) if novo else None))
    return res
