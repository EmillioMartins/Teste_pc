import os
import platform
import shutil
import ctypes


MODULOS_REQUISITOS = {
    "CPU": {
        "privilegios": "Não necessários",
        "restricao": "Nenhuma restrição conhecida.",
    },
    "GPU": {
        "privilegios": "Não necessários",
        "restricao": "Depende de driver e backend CUDA, ROCm ou XPU.",
    },
    "Memória RAM": {
        "privilegios": "Não necessários",
        "restricao": "Reservar memória insuficiente impede o teste.",
    },
    "Armazenamento": {
        "privilegios": "Normalmente não necessários",
        "restricao": "Pode exigir acesso de escrita na unidade selecionada.",
    },
    "SMART": {
        "privilegios": "Pode exigir administrador",
        "restricao": "Requer smartctl; acesso físico ao disco pode ser limitado.",
    },
    "Bateria": {
        "privilegios": "Não necessários",
        "restricao": "Somente computadores com bateria devem disponibilizar dados.",
    },
    "Windows": {
        "privilegios": "Pode exigir administrador",
        "restricao": "Em algumas versões, o sfc exige terminal elevado.",
    },
    "Rede": {
        "privilegios": "Não necessários",
        "restricao": "Firewall ou servidor pode bloquear ICMP.",
    },
    "Relatórios": {
        "privilegios": "Não necessários",
        "restricao": "A pasta escolhida precisa permitir escrita.",
    },
}


def executar_como_administrador():
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def obter_versao_windows():
    if os.name != "nt":
        return {
            "nome": platform.platform(),
            "versao": platform.release(),
            "build": platform.version(),
            "compativel": False,
            "motivo": "Diagnóstico completo projetado para Windows.",
        }

    versao = platform.version()
    build = ""
    try:
        import winreg

        chave = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
        )
        nome_produto = winreg.QueryValueEx(
            chave,
            "ProductName",
        )[0]
        build = winreg.QueryValueEx(
            chave,
            "CurrentBuild",
        )[0]
        winreg.CloseKey(chave)
    except (ImportError, OSError):
        nome_produto = "Windows"

    try:
        numero_build = int(build or versao.split(".")[-1])
    except (ValueError, IndexError):
        numero_build = 0

    compativel = numero_build >= 10240
    return {
        "nome": nome_produto,
        "versao": platform.release(),
        "build": str(build or versao),
        "compativel": compativel,
        "motivo": (
            "Versão compatível com os recursos da aplicação."
            if compativel
            else "Versão do Windows não reconhecida como compatível."
        ),
    }


def verificar_ferramentas():
    return {
        "sfc": shutil.which("sfc") is not None,
        "ping": shutil.which("ping") is not None,
        "smartctl": shutil.which("smartctl") is not None,
        "powercfg": shutil.which("powercfg") is not None,
        "nvidia-smi": shutil.which("nvidia-smi") is not None,
        "rocm-smi": shutil.which("rocm-smi") is not None,
    }


def gerar_diagnostico_compatibilidade():
    windows = obter_versao_windows()
    ferramentas = verificar_ferramentas()
    administrador = executar_como_administrador()
    modulos = []

    for nome, requisito in MODULOS_REQUISITOS.items():
        modulos.append({
            "nome": nome,
            "privilegios": requisito["privilegios"],
            "restricao": requisito["restricao"],
        })

    faltantes = []
    if not ferramentas["ping"]:
        faltantes.append("ping")
    if not ferramentas["sfc"]:
        faltantes.append("sfc")
    if not ferramentas["smartctl"]:
        faltantes.append("smartctl")
    if not ferramentas["powercfg"]:
        faltantes.append("powercfg")

    return {
        "windows": windows,
        "administrador": administrador,
        "ferramentas": ferramentas,
        "faltantes": faltantes,
        "modulos": modulos,
    }
