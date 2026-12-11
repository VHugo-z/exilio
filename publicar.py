"""Publica uma versão nova do Exílio na página de downloads do GitHub.

Uso:  .venv\\Scripts\\python publicar.py 1.2.0 "O que mudou nesta versão"

1. grava a versão em forja/base.py;
2. gera o Exilio.exe e o "Instalar Exilio.exe" (build_instalador.py);
3. cria a release v<versão> no GitHub com o Exilio.exe (o instalador) e o SHA-256 dele;
4. envia o código-fonte desta versão para o mesmo repositório (git commit + push).
Quem já tem o Exílio instalado recebe o aviso de versão nova e atualiza com um clique.
Precisa do GitHub CLI logado (gh auth login) uma vez.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
os.chdir(AQUI)


def gh():
    achado = shutil.which("gh")
    if achado:
        return achado
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages")
    for raiz, _, arqs in os.walk(base):
        if "gh.exe" in arqs and "GitHub.cli" in raiz:
            return os.path.join(raiz, "gh.exe")
    sys.exit("GitHub CLI não encontrado. Instale com: winget install GitHub.cli")


def repo():
    m = re.search(r'^REPO = "([^"]+)"', open("forja/atualizador.py", encoding="utf-8").read(), re.M)
    r = m.group(1) if m else ""
    if "/" not in r or r.startswith("COLOQUE"):
        sys.exit("Defina REPO em forja/atualizador.py (dono/repositório).")
    return r


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit(__doc__)
    versao, notas = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "Melhorias e correções.")
    G, R = gh(), repo()
    if subprocess.run([G, "release", "view", f"v{versao}", "-R", R], capture_output=True).returncode == 0:
        sys.exit(f"A versão {versao} já foi publicada. Use um número maior.")

    base = open("forja/base.py", encoding="utf-8").read()
    base = re.sub(r'^VERSAO = "[^"]+"', f'VERSAO = "{versao}"', base, flags=re.M)
    open("forja/base.py", "w", encoding="utf-8").write(base)

    subprocess.run([sys.executable, "build_instalador.py"], check=True)
    exe = os.path.join("instalador_saida", "Exilio.exe")
    inst = os.path.join("instalador_saida", "Instalar Exilio.exe")
    print("Testando se o app abre sem erro (40 s)...")
    teste = os.path.join(tempfile.mkdtemp(prefix="exilio_teste_"), "Exilio.exe")
    shutil.copy2(exe, teste)
    t = subprocess.run([teste, "--autoteste"], capture_output=True, text=True, timeout=180)
    shutil.rmtree(os.path.dirname(teste), ignore_errors=True)
    if t.returncode != 0:
        sys.exit("O app NÃO abriu direito; nada foi publicado.\n" + (t.stdout or "") + (t.stderr or ""))
    # na página de downloads vai um arquivo só, o instalador, com o nome simples "Exilio.exe";
    # a atualização automática também baixa esse arquivo e roda em modo --atualizar
    pub = os.path.join(tempfile.mkdtemp(prefix="exilio_pub_"), "Exilio.exe")
    shutil.copy2(inst, pub)
    sha = hashlib.sha256(open(pub, "rb").read()).hexdigest()

    corpo = (f"{notas}\n\n**Para instalar:** baixe o **Exilio.exe** abaixo e abra. Quem já tem o Exílio recebe o aviso "
             f"dentro do app e atualiza com um clique.\n\n---\nSHA-256 do Exilio.exe: {sha}\n")
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(corpo)
    try:
        subprocess.run([G, "release", "create", f"v{versao}", pub, "-R", R,
                        "--title", f"Exílio {versao}", "--notes-file", f.name], check=True)
    finally:
        os.remove(f.name)
        shutil.rmtree(os.path.dirname(pub), ignore_errors=True)
    print(f"\nPublicado: https://github.com/{R}/releases/tag/v{versao}")
    enviar_codigo(versao, notas)


def enviar_codigo(versao, notas):
    """Mantém o código aberto no GitHub igual ao da versão publicada (o .gitignore deixa de fora dados e builds)."""
    if not os.path.isdir(".git"):
        print("Pasta sem git: código não enviado.")
        return
    subprocess.run(["git", "add", "-A"], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        print("Código já estava igual no GitHub.")
        return
    subprocess.run(["git", "commit", "-q", "-m", f"Versão {versao}\n\n{notas}"], check=True)
    r = subprocess.run(["git", "push", "-q", "origin", "main"])
    print("Código enviado para o GitHub." if r.returncode == 0 else "Não consegui enviar o código (git push).")


if __name__ == "__main__":
    main()
