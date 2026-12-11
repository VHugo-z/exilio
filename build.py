"""Gera o executável: .venv\\Scripts\\python build.py"""
import os
import sys

import PyInstaller.__main__

# o logo oficial do jogo não vai no repositório público; sem ele o app usa o ícone desenhado
extra = ["--add-data", "forja/recursos/logo.png;forja/recursos"] if os.path.exists("forja/recursos/logo.png") else []

PyInstaller.__main__.run([
    "main.py",
    "--name", "Exilio",
    "--onefile",
    "--windowed",
    "--noconfirm",
    "--clean",
    "--icon", "icone.ico",
    "--add-data", "forja/conhecimento/guia_basico.md;forja/conhecimento",
    "--add-data", "forja/recursos/traducao_pt.json;forja/recursos",
    "--add-data", "forja/recursos/gemas.json;forja/recursos",
    "--exclude-module", "tkinter",
    "--exclude-module", "PySide6.QtQml",
    "--exclude-module", "PySide6.QtQuick",
    "--exclude-module", "PySide6.QtPdf",
] + extra + sys.argv[1:])   # ex.: --distpath dist_novo
