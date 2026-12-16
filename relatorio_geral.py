import json
import os
import platform
from datetime import datetime

import psutil


MODULOS_SUPORTADOS = {
    "cpu": "CPU",
    "gpu": "GPU",
    "ambos": "CPU e GPU",
    "ram": "Memória RAM",
    "armazenamento": "HD e SSD",
    "smart": "SMART dos discos",
    "bateria": "Bateria",
    "windows": "Integridade do Windows",
    "rede": "Rede",
}

ESTADOS_REPROVADOS = {
    "POSSÍVEL FALHA",
    "REPROVADO",
    "TESTE INTERROMPIDO",
    "INTERROMPIDO",
    "ERRO NA EXECUÇÃO",
    "FALHA",
    "ARQUIVOS CORROMPIDOS",
    "ALERTA TÉRMICO",
}

ESTADOS_ATENCAO = {
    "ATENÇÃO",
    "ALERTA",
    "SEM RESPOSTA",
    "CRÍTICA",
    "CRÍTICO",
    "TIMEOUT",
    "PRIVILEGIOS NECESSARIOS",
}


def carregar_historico(caminho_historico):
    if not os.path.exists(caminho_historico):
        return []
    try:
        with open(caminho_historico, "r", encoding="utf-8") as arquivo:
            registros = json.load(arquivo)
        return registros if isinstance(registros, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def identificar_tipo_registro(registro):
    tipo = str(registro.get("tipo", "")).strip().lower()
    if tipo in MODULOS_SUPORTADOS:
        return tipo
    return "não identificado"


def normalizar_estado(registro):
    resultado = str(registro.get("resultado", "")).strip().upper()

    if not resultado:
        resultado = str(registro.get("estado", "")).strip().upper()

    if resultado in ESTADOS_REPROVADOS:
        return "REPROVADO"
    if resultado in ESTADOS_ATENCAO:
        return "ATENÇÃO"
    if resultado in {
        "NÃO SUPORTADO",
        "TESTE NÃO SUPORTADO",
        "NAO SUPORTADO",
    }:
        return "NÃO SUPORTADO"
    if resultado in {
        "NÃO EXECUTADO",
        "NAO EXECUTADO",
    }:
        return "NÃO EXECUTADO"
    if resultado in {
        "APROVADO",
        "ESTÁVEL (APROVADO)",
        "CONCLUÍDO",
        "CONECTIVIDADE OK",
        "INTEGRIDADE OK",
        "VERIFICADO",
        "BOA",
        "OK",
    }:
        return "APROVADO"
    if resultado:
        return "ATENÇÃO"
    return "NÃO EXECUTADO"


def selecionar_ultimo_registro_por_tipo(registros):
    registros_por_tipo = {}
    for registro in registros:
        tipo = identificar_tipo_registro(registro)
        if tipo == "não identificado":
            continue
        registros_por_tipo[tipo] = registro
    return registros_por_tipo


def coletar_identificacao_equipamento():
    identificacao = {
        "nome_computador": platform.node() or "Não identificado",
        "sistema_operacional": (
            f"{platform.system()} {platform.release()} "
            f"(Build {platform.version()})"
        ),
        "arquitetura": platform.machine(),
        "processador": "Não identificado",
        "fabricante": "Não identificado",
        "modelo": "Não identificado",
        "placa_mae": "Não identificada",
        "memoria_ram": "Não identificada",
        "placa_video": "Não identificada",
        "discos": [],
        "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
    }

    memoria = psutil.virtual_memory()
    identificacao["memoria_ram"] = (
        f"{memoria.total / (1024 ** 3):.2f} GB"
    )

    try:
        import cpuinfo

        dados_cpu = cpuinfo.get_cpu_info()
        identificacao["processador"] = dados_cpu.get(
            "brand_raw",
            "Não identificado",
        )
    except Exception:
        pass

    try:
        import wmi

        sistema = wmi.WMI()

        computadores = list(sistema.Win32_ComputerSystem())
        if computadores:
            identificacao["fabricante"] = (
                getattr(computadores[0], "Manufacturer", None)
                or "Não identificado"
            )
            identificacao["modelo"] = (
                getattr(computadores[0], "Model", None)
                or "Não identificado"
            )

        placas_mae = list(sistema.Win32_BaseBoard())
        if placas_mae:
            identificacao["placa_mae"] = (
                f"{getattr(placas_mae[0], 'Manufacturer', 'Não identificado')} "
                f"{getattr(placas_mae[0], 'Product', '')}".strip()
            )

        placas_video = list(sistema.Win32_VideoController())
        nomes_gpus = [
            getattr(placa, "Name", None)
            for placa in placas_video
            if getattr(placa, "Name", None)
        ]
        if nomes_gpus:
            identificacao["placa_video"] = ", ".join(nomes_gpus)

        for disco in sistema.Win32_DiskDrive():
            identificacao["discos"].append(
                {
                    "modelo": getattr(disco, "Model", "Não identificado"),
                    "tamanho": getattr(disco, "Size", None),
                    "status": getattr(disco, "Status", "Desconhecido"),
                }
            )
    except Exception:
        pass

    if not identificacao["discos"]:
        for particao in psutil.disk_partitions(all=False):
            try:
                uso = psutil.disk_usage(particao.mountpoint)
                identificacao["discos"].append(
                    {
                        "modelo": particao.device,
                        "tamanho": uso.total,
                        "status": "Espaço identificado",
                    }
                )
            except (OSError, PermissionError):
                continue

    return identificacao


def gerar_consolidado(caminho_historico):
    registros = carregar_historico(caminho_historico)
    ultimos = selecionar_ultimo_registro_por_tipo(registros)

    situacoes = {}
    modulos_obrigatorios = (
        "cpu",
        "gpu",
        "ram",
        "armazenamento",
        "bateria",
        "windows",
        "rede",
    )

    for tipo, nome in MODULOS_SUPORTADOS.items():
        if tipo in ("ambos", "cpu", "gpu"):
            continue
        if tipo not in situacoes:
            situacoes[tipo] = "NÃO EXECUTADO"

    if "ambos" in ultimos:
        situacoes["cpu"] = normalizar_estado(ultimos["ambos"])
        situacoes["gpu"] = normalizar_estado(ultimos["ambos"])
    else:
        if "cpu" in ultimos:
            situacoes["cpu"] = normalizar_estado(ultimos["cpu"])
        if "gpu" in ultimos:
            situacoes["gpu"] = normalizar_estado(ultimos["gpu"])

    for tipo in ("ram", "armazenamento", "bateria", "windows", "rede"):
        if tipo in ultimos:
            situacoes[tipo] = normalizar_estado(ultimos[tipo])

    if "smart" in ultimos:
        situacoes["smart"] = normalizar_estado(ultimos["smart"])
    else:
        situacoes["smart"] = "NÃO EXECUTADO"

    problemas = []
    for tipo, estado in situacoes.items():
        if estado in {"ATENÇÃO", "REPROVADO", "INTERROMPIDO",
                      "ERRO NA EXECUÇÃO", "NÃO SUPORTADO"}:
            registro = ultimos.get(tipo)
            if tipo in ("cpu", "gpu") and "ambos" in ultimos:
                registro = ultimos["ambos"]
            motivo = (
                registro.get("motivo")
                or registro.get("resultado")
                or estado
                if registro
                else estado
            )
            problemas.append(f"{MODULOS_SUPORTADOS.get(tipo, tipo)}: {motivo}")

    contagem_executados = sum(
        1
        for estado in situacoes.values()
        if estado not in {"NÃO EXECUTADO", "NÃO SUPORTADO"}
    )
    contagem_aprovados = sum(
        1 for estado in situacoes.values() if estado == "APROVADO"
    )
    contagem_alertas = sum(
        1 for estado in situacoes.values() if estado == "ATENÇÃO"
    )
    contagem_reprovados = sum(
        1 for estado in situacoes.values() if estado == "REPROVADO"
    )
    contagem_nao_executados = sum(
        1 for estado in situacoes.values() if estado == "NÃO EXECUTADO"
    )

    if contagem_reprovados:
        resultado_geral = "REPROVADO"
    elif contagem_alertas:
        resultado_geral = "ATENÇÃO"
    elif contagem_nao_executados == len(situacoes):
        resultado_geral = "NÃO EXECUTADO"
    elif contagem_aprovados and contagem_nao_executados == 0:
        resultado_geral = "APROVADO"
    else:
        resultado_geral = "ATENÇÃO"

    return {
        "identificacao": coletar_identificacao_equipamento(),
        "situacoes": situacoes,
        "registros": ultimos,
        "problemas": problemas,
        "resultado_geral": resultado_geral,
        "contagem": {
            "executados": contagem_executados,
            "aprovados": contagem_aprovados,
            "alertas": contagem_alertas,
            "reprovados": contagem_reprovados,
            "nao_executados": contagem_nao_executados,
        },
    }
