"""Gera o instalador para mandar para outras pessoas: .venv\\Scripts\\python build_instalador.py

1. gera o Exilio.exe (build.py) numa pasta própria, sem nenhum dado seu;
2. gera o desinstalador (pequeno);
3. gera "Instalar Exilio.exe", que leva os dois dentro.
O resultado fica em instalador_saida\\.
"""
import os
import re
import shutil
import subprocess
import sys

import PyInstaller.__main__

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "instalador_saida")
TMP = os.path.join(AQUI, "build_instalador_tmp")
os.chdir(AQUI)

versao = re.search(r'VERSAO = "([^"]+)"', open("forja/base.py", encoding="utf-8").read()).group(1)
with open("instalador/_versao.py", "w", encoding="utf-8") as f:
    f.write(f'VERSAO = "{versao}"\n')

# 1) o app
subprocess.run([sys.executable, "build.py", "--distpath", os.path.join(TMP, "app"),
                "--workpath", os.path.join(TMP, "work_app")], check=True)
app = os.path.join(TMP, "app", "Exilio.exe")

comum = ["--onefile", "--windowed", "--noconfirm", "--clean", "--icon", os.path.join(AQUI, "icone.ico"),
         "--paths", os.path.join(AQUI, "instalador"), "--workpath", os.path.join(TMP, "work"), "--specpath", TMP,
         "--exclude-module", "tkinter", "--exclude-module", "PySide6"]
# 2) desinstalador
PyInstaller.__main__.run([os.path.join(AQUI, "instalador", "instalador.py"), "--name", "Desinstalar Exilio",
                          "--distpath", os.path.join(TMP, "desinst")] + comum)
desinst = os.path.join(TMP, "desinst", "Desinstalar Exilio.exe")
# 3) instalador com os dois dentro
PyInstaller.__main__.run([os.path.join(AQUI, "instalador", "instalador.py"), "--name", "Instalar Exilio", "--distpath", SAIDA,
                          "--add-data", f"{app};.", "--add-data", f"{desinst};."] + comum)
shutil.copy2(app, os.path.join(SAIDA, "Exilio.exe"))   # o exe sozinho, para a atualização automática
shutil.rmtree(TMP, ignore_errors=True)
for f in ("Instalar Exilio.spec", "Desinstalar Exilio.spec"):
    if os.path.exists(f):
        os.remove(f)
print("pronto:", os.path.join(SAIDA, "Instalar Exilio.exe"), "versão", versao)
