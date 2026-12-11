"""Instalador do Exílio (sem programas de terceiros: só Python + Windows).

Instala em %LOCALAPPDATA%\\Programs\\Exilio por padrão, ou na pasta/disco que a pessoa escolher (não pede administrador), cria atalho no Menu Iniciar e,
se a pessoa quiser, na área de trabalho, e registra em "Aplicativos instalados" para desinstalar.
O mesmo .exe, copiado como "Desinstalar Exilio.exe", faz a desinstalação.

Opções para teste: --silencioso --pasta <dir> --atalhos-em <dir> --sem-registro
"""
import ctypes
import os
import shutil
import subprocess
import sys
import time
import winreg

NOME = "Exílio"
EXE = "Exilio.exe"
DESINST = "Desinstalar Exilio.exe"
try:
    from _versao import VERSAO
except ImportError:
    VERSAO = "?"
CHAVE_REG = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Exilio"
SEM_JANELA = 0x08000000

MB_OK, MB_YESNO, MB_YESNOCANCEL = 0x0, 0x4, 0x3
MB_INFO, MB_PERGUNTA, MB_ERRO, MB_AVISO = 0x40, 0x20, 0x10, 0x30
SIM, NAO = 6, 7

ARGS = sys.argv[1:]


def _eu():
    return os.path.abspath(sys.executable) if getattr(sys, "frozen", False) else ""


def _substituiu_o_app():
    """Um Exílio antigo (1.2.1) se atualiza trocando o próprio Exilio.exe por este arquivo e abrindo ele.
    Nesse caso estamos na pasta do app (tem dados/config.json) e devemos atualizar ali mesmo, em silêncio."""
    eu = _eu()
    return bool(eu) and not ARGS and os.path.basename(eu).lower() == "exilio.exe" and \
        os.path.isfile(os.path.join(os.path.dirname(eu), "dados", "config.json"))


ATUALIZAR = "--atualizar" in ARGS or _substituiu_o_app()
SILENCIOSO = "--silencioso" in ARGS or ATUALIZAR


def opcao(nome, padrao=None):
    if nome in ARGS:
        i = ARGS.index(nome)
        if i + 1 < len(ARGS):
            return ARGS[i + 1]
    return padrao


def caixa(texto, estilo=MB_OK | MB_INFO, padrao_silencioso=SIM):
    if SILENCIOSO:
        return padrao_silencioso
    return ctypes.windll.user32.MessageBoxW(None, texto, f"{NOME}: instalação", estilo | 0x00040000)  # sempre no topo


def recurso(nome):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nome)


def pasta_padrao():
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", "Exilio")


def pastas_atalhos():
    """(menu iniciar, área de trabalho) — a área de trabalho pode estar no OneDrive, por isso pergunta ao Windows."""
    alt = opcao("--atalhos-em")
    if alt:
        return os.path.join(alt, "menu"), os.path.join(alt, "desktop")
    menu = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs")
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf)   # CSIDL_DESKTOPDIRECTORY
    return menu, buf.value or os.path.join(os.path.expanduser("~"), "Desktop")


def criar_atalho(lnk, alvo, pasta_trabalho):
    os.makedirs(os.path.dirname(lnk), exist_ok=True)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:EX_LNK);"
          "$s.TargetPath=$env:EX_ALVO;$s.WorkingDirectory=$env:EX_DIR;$s.IconLocation=$env:EX_ALVO+',0';"
          "$s.Description='Assistente de Path of Exile 2';$s.Save()")
    env = dict(os.environ, EX_LNK=lnk, EX_ALVO=alvo, EX_DIR=pasta_trabalho)
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                   creationflags=SEM_JANELA, check=True, timeout=60)


def app_aberto(pasta):
    """PIDs do Exilio.exe instalado nesta pasta que estão rodando."""
    ps = ("Get-Process -Name Exilio -ErrorAction SilentlyContinue | "
          "Where-Object { $_.Path -and $_.Path.StartsWith($env:EX_DIR, 'OrdinalIgnoreCase') } | "
          "ForEach-Object { $_.Id }")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       env=dict(os.environ, EX_DIR=pasta), capture_output=True, text=True,
                       creationflags=SEM_JANELA, timeout=60)
    return [int(x) for x in r.stdout.split() if x.strip().isdigit()]


def fechar_app(pasta):
    meus = {os.getpid(), os.getppid()}
    if ATUALIZAR:   # o app fecha sozinho logo depois de chamar o instalador: espera um pouco antes de forçar
        for _ in range(30):
            if not [p for p in app_aberto(pasta) if p not in meus]:
                return True
            time.sleep(1)
    pids = [p for p in app_aberto(pasta) if p not in meus]
    if not pids:
        return True
    r = caixa(f"O {NOME} está aberto. Fechar ele para continuar?", MB_YESNO | MB_PERGUNTA)
    if r != SIM:
        return False
    for pid in pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=SEM_JANELA)
    time.sleep(1.5)
    return True


def abrir(exe, pasta):
    """Abre o app separado do instalador (e fora do "job" dele, quando o Windows deixa)."""
    for flags in (0x00000008 | 0x01000000, 0x00000008):
        try:
            subprocess.Popen([exe], cwd=pasta, creationflags=flags, close_fds=True)
            return
        except OSError:
            continue


def pasta_instalada():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_REG) as k:
            p = winreg.QueryValueEx(k, "InstallLocation")[0]
            return p if os.path.isfile(os.path.join(p, EXE)) else None
    except OSError:
        return None


def escolher_pasta(inicial):
    """Janela do Windows para escolher pasta (qualquer disco). Devolve None se cancelar."""
    ps = ("Add-Type -AssemblyName System.Windows.Forms;"
          "$f=New-Object System.Windows.Forms.FolderBrowserDialog;"
          "$f.Description='Escolha onde instalar o Exilio (uma pasta Exilio sera criada dentro dela)';"
          "$f.ShowNewFolderButton=$true;$f.SelectedPath=$env:EX_DIR;"
          "$w=New-Object System.Windows.Forms.Form;$w.TopMost=$true;"
          "if($f.ShowDialog($w) -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8;$f.SelectedPath}")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-STA", "-Command", ps],
                       env=dict(os.environ, EX_DIR=inicial), capture_output=True, creationflags=SEM_JANELA)
    escolhida = r.stdout.decode("utf-8", errors="replace").strip()
    if not escolhida:
        return None
    if os.path.basename(escolhida.rstrip("\\/")).lower() != "exilio":
        escolhida = os.path.join(escolhida, "Exilio")
    return escolhida


def da_para_gravar(pasta):
    try:
        os.makedirs(pasta, exist_ok=True)
        teste = os.path.join(pasta, ".teste_gravacao")
        with open(teste, "w") as f:
            f.write("ok")
        os.remove(teste)
        return True
    except OSError:
        return False


def tamanho_kb(pasta):
    total = 0
    for raiz, _, arqs in os.walk(pasta):
        for a in arqs:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total // 1024


# ======================================================================= instalar
def instalar():
    pasta = opcao("--pasta") or (os.path.dirname(_eu()) if _substituiu_o_app() else
                                  (pasta_instalada() or pasta_padrao()))
    if ATUALIZAR:
        return atualizar(pasta, os.path.join(pasta, EXE))
    if os.path.isfile(os.path.join(pasta, EXE)):
        texto = (f"O {NOME} já está instalado em:\n{pasta}\n\nAtualizar para a versão {VERSAO}? "
                 "Seus dados e ajustes são mantidos.")
        if caixa(texto, MB_YESNO | MB_PERGUNTA) != SIM:
            return 1
    else:
        while True:
            texto = (f"Instalar o {NOME} {VERSAO}, assistente de Path of Exile 2.\n\n"
                     f"Pasta de instalação:\n{pasta}\n\n"
                     "Sim: instalar nesta pasta.\nNão: escolher outra pasta ou outro disco.\nCancelar: sair.\n\n"
                     "O que ele faz: preço de itens com Ctrl+D dentro do jogo, árvore de passivas, builds do Maxroll, "
                     "gemas por etapa, bônus da campanha e filtros de item.\n\n"
                     "O conselheiro (perguntas sobre a build) precisa do Claude Code instalado e logado neste PC; "
                     "o resto funciona sem ele.")
            r = caixa(texto, MB_YESNOCANCEL | MB_PERGUNTA)
            if r == NAO:
                nova = escolher_pasta(os.path.dirname(pasta) if os.path.basename(pasta).lower() == "exilio" else pasta)
                if nova:
                    pasta = nova
                continue
            if r != SIM:
                return 1
            if da_para_gravar(pasta):
                break
            caixa(f"Não tenho permissão para gravar em:\n{pasta}\n\nEscolha outra pasta "
                  "(pastas como \"Arquivos de Programas\" pedem administrador).", MB_OK | MB_AVISO)
    exe_destino = os.path.join(pasta, EXE)
    ja_tinha = os.path.isfile(exe_destino)
    if ja_tinha and not fechar_app(pasta):
        return 1
    try:
        os.makedirs(pasta, exist_ok=True)
        shutil.copy2(recurso(EXE), exe_destino)
        if os.path.isfile(recurso(DESINST)):
            shutil.copy2(recurso(DESINST), os.path.join(pasta, DESINST))
    except OSError as e:
        caixa(f"Não consegui copiar os arquivos:\n{e}", MB_OK | MB_ERRO)
        return 2

    menu, desktop = pastas_atalhos()
    erros = []
    try:
        criar_atalho(os.path.join(menu, f"{NOME}.lnk"), exe_destino, pasta)
    except Exception as e:
        erros.append(f"Menu Iniciar: {e}")
    lnk_desk = os.path.join(desktop, f"{NOME}.lnk")
    if not ja_tinha or os.path.exists(lnk_desk):
        if caixa("Criar um atalho na área de trabalho?", MB_YESNO | MB_PERGUNTA) == SIM:
            try:
                criar_atalho(lnk_desk, exe_destino, pasta)
            except Exception as e:
                erros.append(f"Área de trabalho: {e}")

    if "--sem-registro" not in ARGS:
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_REG) as k:
                desinst = os.path.join(pasta, DESINST)
                for nome, val in (("DisplayName", NOME), ("DisplayVersion", VERSAO),
                                  ("Publisher", "Exílio"), ("DisplayIcon", exe_destino + ",0"),
                                  ("InstallLocation", pasta),
                                  ("UninstallString", f'"{desinst}" --desinstalar'),
                                  ("QuietUninstallString", f'"{desinst}" --desinstalar --silencioso')):
                    winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, val)
                for nome, val in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", tamanho_kb(pasta))):
                    winreg.SetValueEx(k, nome, 0, winreg.REG_DWORD, val)
        except OSError as e:
            erros.append(f"Registro de desinstalação: {e}")

    fim = f"{NOME} instalado!"
    if erros:
        fim += "\n\nAlguns detalhes não deram certo (o programa funciona mesmo assim):\n" + "\n".join(erros)
    fim += ("\n\nDicas:\n- Abra o Path of Exile 2 e use Ctrl+D em cima de um item para ver o preço.\n"
            "- Ctrl+Shift+F abre a janela do app.\n"
            "- Na primeira vez o Windows pode avisar que o programa não é conhecido: clique em "
            "\"Mais informações\" e \"Executar assim mesmo\".\n\nAbrir o Exílio agora?")
    if caixa(fim, MB_YESNO | MB_INFO, padrao_silencioso=NAO) == SIM:
        abrir(exe_destino, pasta)
    return 0


def atualizar(pasta, exe_destino):
    """Troca o app pela versão que vem aqui dentro, sem perguntas, e abre de novo."""
    fechar_app(pasta)
    eu = _eu()
    try:
        if eu and os.path.normcase(eu) == os.path.normcase(exe_destino):
            # este instalador está no lugar do app: o Windows deixa renomear um .exe em uso
            antigo = exe_destino + ".antigo"
            if os.path.exists(antigo):
                os.remove(antigo)
            os.replace(exe_destino, antigo)
        for _ in range(20):
            try:
                shutil.copy2(recurso(EXE), exe_destino)
                break
            except PermissionError:
                time.sleep(1)
        else:
            shutil.copy2(recurso(EXE), exe_destino)
        if os.path.isfile(recurso(DESINST)) and os.path.isfile(os.path.join(pasta, DESINST)):
            shutil.copy2(recurso(DESINST), os.path.join(pasta, DESINST))
    except OSError as e:
        ctypes.windll.user32.MessageBoxW(None, f"Não consegui atualizar o {NOME}:\n{e}", f"{NOME}", MB_OK | MB_ERRO)
        return 2
    try:   # versão certa em "Aplicativos instalados", se foi instalado ali
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_REG, 0, winreg.KEY_ALL_ACCESS) as k:
            if os.path.normcase(winreg.QueryValueEx(k, "InstallLocation")[0]) == os.path.normcase(pasta):
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, VERSAO)
    except OSError:
        pass
    abrir(exe_destino, pasta)
    return 0


# ======================================================================= desinstalar
def desinstalar():
    if getattr(sys, "frozen", False):
        pasta = os.path.dirname(sys.executable)
    else:
        pasta = opcao("--pasta", pasta_padrao())
    pasta = opcao("--pasta", pasta)
    if caixa(f"Desinstalar o {NOME}?", MB_YESNO | MB_PERGUNTA) != SIM:
        return 1
    if not fechar_app(pasta):
        return 1
    dados = os.path.join(pasta, "dados")
    apagar_dados = False
    if os.path.isdir(dados):
        apagar_dados = caixa("Apagar também os seus dados (builds importadas, personagens, ajustes e histórico "
                             "de preços)?\n\nSim: apaga tudo.\nNão: guarda os dados na pasta, para uma "
                             "instalação futura.", MB_YESNO | MB_PERGUNTA, padrao_silencioso=NAO) == SIM
    menu, desktop = pastas_atalhos()
    for lnk in (os.path.join(menu, f"{NOME}.lnk"), os.path.join(desktop, f"{NOME}.lnk")):
        try:
            os.remove(lnk)
        except OSError:
            pass
    if "--sem-registro" not in ARGS:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHAVE_REG)
        except OSError:
            pass
    try:
        os.remove(os.path.join(pasta, EXE))
    except OSError:
        pass
    if apagar_dados:
        shutil.rmtree(dados, ignore_errors=True)
    caixa(f"{NOME} desinstalado." + ("" if apagar_dados or not os.path.isdir(dados) else
                                      f"\n\nSeus dados ficaram em:\n{dados}"))
    # o desinstalador não consegue apagar a si mesmo enquanto roda: um cmd apaga depois que ele fechar
    eu = os.path.join(pasta, DESINST)
    if getattr(sys, "frozen", False) and os.path.isfile(eu):
        cmd = f'ping 127.0.0.1 -n 3 >nul & del /f /q "{eu}"'
        if apagar_dados or not os.path.isdir(dados):
            cmd += f' & rmdir /s /q "{pasta}"'
        # string (não lista): o cmd não entende as aspas escapadas que o Python gera numa lista;
        # CREATE_BREAKAWAY_FROM_JOB para não morrer junto com o desinstalador
        for flags in (SEM_JANELA | 0x01000000, SEM_JANELA):
            try:
                subprocess.Popen("cmd /c " + cmd, creationflags=flags, cwd=os.environ.get("TEMP", "C:\\"))
                break
            except OSError:
                continue
    return 0


if __name__ == "__main__":
    sys.exit(desinstalar() if "--desinstalar" in ARGS else instalar())
