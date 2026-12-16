import hashlib
import json
import os
import platform
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path


CONFIG_PADRAO = {
    "limite_tempo_sfc_segundos": 600,
    "limite_temperatura_cpu_celsius": 90,
    "limite_temperatura_gpu_celsius": 90,
    "limite_desgaste_bateria_atencao": 20,
    "limite_desgaste_bateria_critico": 40,
    "tamanho_benchmark_disco_mb": 128,
}


def diretorio_base():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def obter_diretorios():
    base = diretorio_base()
    diretórios = {
        "base": base,
        "config": base / "config",
        "relatorios": base / "relatorios",
        "historico": base / "historico",
        "logs": base / "logs",
    }
    for caminho in diretórios.values():
        if caminho == base:
            continue
        try:
            caminho.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return diretórios


def diretorio_fallback():
    caminho = Path(
        os.environ.get(
            "LOCALAPPDATA",
            str(Path.home() / "AppData" / "Local"),
        )
    ) / "DiagnosticoHardware"
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho


def carregar_configuracoes():
    diretorios = obter_diretorios()
    caminho = diretorios["config"] / "configuracoes.json"
    configuracoes = CONFIG_PADRAO.copy()

    try:
        with open(caminho, "r", encoding="utf-8") as arquivo:
            configuracoes_arquivo = json.load(arquivo)
        if isinstance(configuracoes_arquivo, dict):
            configuracoes.update(configuracoes_arquivo)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass

    try:
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(configuracoes, arquivo, ensure_ascii=False, indent=2)
    except OSError:
        pass

    return configuracoes


def identificar_equipamento():
    componentes = []

    try:
        import wmi

        sistema = wmi.WMI()
        for computador in sistema.Win32_ComputerSystem():
            componentes.extend([
                getattr(computador, "Manufacturer", "") or "",
                getattr(computador, "Model", "") or "",
                getattr(computador, "UUID", "") or "",
            ])

        for placa in sistema.Win32_BaseBoard():
            componentes.extend([
                getattr(placa, "Manufacturer", "") or "",
                getattr(placa, "Product", "") or "",
                getattr(placa, "SerialNumber", "") or "",
            ])

        for processador in sistema.Win32_Processor():
            componentes.extend([
                getattr(processador, "ProcessorId", "") or "",
                getattr(processador, "Name", "") or "",
            ])

        for disco in sistema.Win32_DiskDrive():
            componentes.extend([
                getattr(disco, "PNPDeviceID", "") or "",
                getattr(disco, "SerialNumber", "") or "",
                getattr(disco, "Model", "") or "",
            ])
    except Exception:
        pass

    componentes = [
        componente.strip()
        for componente in componentes
        if componente and componente.strip()
    ]

    if not componentes:
        componentes = [
            platform.system(),
            platform.machine(),
            platform.node(),
        ]

    identificador = "|".join(componentes)
    residuo = hashlib.sha256(
        identificador.encode("utf-8", errors="replace")
    ).hexdigest()
    return residuo[:16].upper()


def caminho_historico_equipamento():
    identificador = identificar_equipamento()
    diretorios = obter_diretorios()
    caminho = diretorios["historico"] / f"{identificador}.json"
    return caminho


def caminho_historico_seguro():
    try:
        caminho = caminho_historico_equipamento()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if caminho.parent.exists():
            return caminho
    except OSError:
        pass

    fallback = diretorio_fallback()
    historico = fallback / "historico"
    historico.mkdir(parents=True, exist_ok=True)
    return historico / f"{identificar_equipamento()}.json"


def caminho_relatorio_seguro():
    try:
        diretorios = obter_diretorios()
        diretorios["relatorios"].mkdir(parents=True, exist_ok=True)
        return diretorios["relatorios"]
    except OSError:
        fallback = diretorio_fallback()
        relatorios = fallback / "relatorios"
        relatorios.mkdir(parents=True, exist_ok=True)
        return relatorios


def registrar_log(mensagem, nome="aplicacao"):
    try:
        diretorios = obter_diretorios()
        pasta = diretorios["logs"]
        pasta.mkdir(parents=True, exist_ok=True)
        caminho = pasta / f"{nome}.log"
    except OSError:
        pasta = diretorio_fallback() / "logs"
        pasta.mkdir(parents=True, exist_ok=True)
        caminho = pasta / f"{nome}.log"

    linha = (
        f"{datetime.now().isoformat(timespec='seconds')} "
        f"{mensagem}\n"
    )
    try:
        with open(caminho, "a", encoding="utf-8") as arquivo:
            arquivo.write(linha)
    except OSError:
        pass


def espaco_disponivel_mb(caminho):
    try:
        uso = shutil.disk_usage(str(caminho))
        return int(uso.free / (1024 ** 2))
    except (OSError, ValueError):
        return 0


def verificar_espaco_para_relatorio(caminho, mb_minimos=10):
    return espaco_disponivel_mb(caminho) >= mb_minimos


def salvar_json_atomico(caminho, dados):
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".tmp")
    try:
        with open(temporario, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, destino)
        return True
    except (OSError, TypeError, ValueError) as erro:
        try:
            temporario.unlink(missing_ok=True)
        except OSError:
            pass
        registrar_log(f"Falha ao salvar JSON: {erro}")
        return False


def migrar_historico_legado(caminho_legado, caminho_novo):
    legado = Path(caminho_legado)
    destino = Path(caminho_novo)
    if not legado.exists():
        return False
    if destino.exists():
        return False

    try:
        with open(legado, "r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, list):
            return False
        destino.parent.mkdir(parents=True, exist_ok=True)
        if salvar_json_atomico(destino, dados):
            return True
    except (OSError, json.JSONDecodeError):
        registrar_log("Falha ao migrar histórico legado")
    return False
