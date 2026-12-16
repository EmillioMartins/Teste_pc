import os
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import psutil


LIMITE_ATENCAO_DESGASTE = 20.0
LIMITE_CRITICO_DESGASTE = 40.0


def identificar_estado_carregamento(status):
    estados = {
        1: "Descarregando",
        2: "Conectada à energia (estado desconhecido)",
        3: "Carregamento lento",
        4: "Estado crítico",
        5: "Carregando",
        6: "Carregamento concluído",
        7: "Energia externa sem carga",
        8: "Carregamento lento",
        9: "Carregamento lento",
        10: "Carregamento lento",
        11: "Parada para evitar sobrecarga",
    }
    return estados.get(status, "Estado não informado")


def ler_bateria_psutil():
    resultado = {
        "nivel_percentual": None,
        "conectada": None,
        "tempo_restante_segundos": None,
    }
    try:
        bateria = psutil.sensors_battery()
        if bateria is not None:
            resultado["nivel_percentual"] = (
                float(bateria.percent)
                if bateria.percent is not None
                else None
            )
            resultado["conectada"] = bateria.power_plugged
            resultado["tempo_restante_segundos"] = (
                int(bateria.secsleft)
                if bateria.secsleft not in (None, -1)
                else None
            )
    except (AttributeError, OSError):
        pass
    return resultado


def ler_bateria_wmi():
    resultado = {
        "modelo": "Não identificado",
        "fabricante": "Não identificado",
        "tensao_mv": None,
        "nivel_percentual": None,
        "estado": "Não identificado",
        "propriedades": [],
        "presente": False,
    }

    if os.name != "nt":
        return resultado

    try:
        import wmi

        sistema = wmi.WMI()
        baterias = list(sistema.Win32_Battery())
        if not baterias:
            return resultado

        resultado["presente"] = True
        bateria = baterias[0]
        resultado["modelo"] = getattr(bateria, "Name", None) or "Não identificado"
        resultado["fabricante"] = (
            getattr(bateria, "Manufacturer", None)
            or "Não identificado"
        )
        resultado["tensao_mv"] = (
            int(bateria.DesignVoltage)
            if getattr(bateria, "DesignVoltage", None)
            else None
        )
        resultado["nivel_percentual"] = (
            int(bateria.EstimatedChargeRemaining)
            if getattr(bateria, "EstimatedChargeRemaining", None) is not None
            else None
        )

        status = getattr(bateria, "BatteryStatus", None)
        resultado["estado"] = (
            identificar_estado_carregamento(status)
            if status is not None
            else "Não identificado"
        )

        for atributo, rotulo in (
            ("Chemistry", "Química"),
            ("Caption", "Descrição"),
            ("DeviceID", "Identificador"),
        ):
            valor = getattr(bateria, atributo, None)
            if valor:
                resultado["propriedades"].append(f"{rotulo}: {valor}")
    except Exception:
        pass

    return resultado


def extrair_numero_mwh(texto):
    correspondencia = re.search(
        r"([0-9][0-9.,]*)",
        texto.replace(",", "").replace(".", ""),
    )
    if not correspondencia:
        return None
    try:
        return int(correspondencia.group(1))
    except ValueError:
        return None


def executar_battery_report(timeout=60):
    if os.name != "nt":
        return {
            "disponivel": False,
            "erro": "powercfg está disponível somente no Windows.",
            "texto": "",
            "caminho": None,
        }

    pasta_temporaria = tempfile.gettempdir()
    caminho = os.path.join(
        pasta_temporaria,
        f"diagnostico_bateria_{os.getpid()}.xml",
    )

    try:
        resultado = subprocess.run(
            [
                "powercfg",
                "/batteryreport",
                "/output",
                caminho,
                "/XML",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if not os.path.exists(caminho):
            texto = "\n".join(
                parte.strip()
                for parte in (resultado.stdout, resultado.stderr)
                if parte and parte.strip()
            )
            return {
                "disponivel": False,
                "erro": texto or "powercfg não criou o relatório da bateria.",
                "texto": texto,
                "caminho": None,
            }

        return {
            "disponivel": True,
            "erro": None,
            "texto": "",
            "caminho": caminho,
        }
    except subprocess.TimeoutExpired:
        return {
            "disponivel": False,
            "erro": f"O powercfg excedeu o limite de {timeout} segundos.",
            "texto": "",
            "caminho": None,
        }
    except (FileNotFoundError, OSError) as erro:
        return {
            "disponivel": False,
            "erro": f"Não foi possível executar o powercfg: {erro}",
            "texto": "",
            "caminho": None,
        }


def ler_valores_report(caminho_report):
    dados = {
        "capacidade_original_mwh": None,
        "capacidade_atual_mwh": None,
        "ciclos": None,
        "modelo": None,
        "fabricante": None,
        "texto": "",
    }
    if not caminho_report or not os.path.exists(caminho_report):
        return dados

    try:
        conteudo = Path(caminho_report).read_text(
            encoding="utf-8",
            errors="replace",
        )
        dados["texto"] = conteudo

        try:
            raiz = ET.fromstring(conteudo)
        except ET.ParseError:
            raiz = None

        if raiz is not None:
            for elemento in raiz.iter():
                nome = elemento.tag.rsplit("}", 1)[-1].lower()
                texto = (elemento.text or "").strip()
                if not texto:
                    continue
                if nome in ("designcapacity", "designedcapacity"):
                    dados["capacidade_original_mwh"] = extrair_numero_mwh(texto)
                elif nome in ("fullchargecapacity", "fullcharge"):
                    dados["capacidade_atual_mwh"] = extrair_numero_mwh(texto)
                elif nome in ("cyclecount", "chargecycles"):
                    correspondencia = re.search(r"\d+", texto)
                    if correspondencia:
                        dados["ciclos"] = int(correspondencia.group(0))
                elif nome in ("model", "devicemodel"):
                    dados["modelo"] = texto
                elif nome in ("manufacturer", "deviceid"):
                    dados["fabricante"] = texto

        texto_lower = conteudo.lower()
        padroes = (
            ("capacidade_original_mwh", r"design\s*capacity.{0,120}?([0-9][0-9., ]+)"),
            ("capacidade_atual_mwh", r"full\s*charge\s*capacity.{0,120}?([0-9][0-9., ]+)"),
        )
        for chave, padrao in padroes:
            correspondencia = re.search(padrao, texto_lower, re.DOTALL)
            if correspondencia and dados[chave] is None:
                dados[chave] = extrair_numero_mwh(correspondencia.group(1))

        if dados["ciclos"] is None:
            correspondencia = re.search(
                r"cycle\s*count.{0,80}?(\d+)",
                texto_lower,
                re.DOTALL,
            )
            if correspondencia:
                dados["ciclos"] = int(correspondencia.group(1))
    except (OSError, UnicodeDecodeError):
        pass

    return dados


def calcular_saude(
    capacidade_original_mwh,
    capacidade_atual_mwh,
    limite_atencao=LIMITE_ATENCAO_DESGASTE,
    limite_critico=LIMITE_CRITICO_DESGASTE,
):
    if (
        not capacidade_original_mwh
        or capacidade_original_mwh <= 0
        or capacidade_atual_mwh is None
        or capacidade_atual_mwh < 0
    ):
        return {
            "estado": "NÃO IDENTIFICADA",
            "saude_percentual": None,
            "desgaste_percentual": None,
            "motivo": "Capacidades original ou atual indisponíveis.",
        }

    saude = max(
        0.0,
        min(100.0, capacidade_atual_mwh / capacidade_original_mwh * 100),
    )
    desgaste = max(
        0.0,
        min(100.0, 100.0 - saude),
    )

    if desgaste >= limite_critico:
        estado = "CRÍTICA"
        motivo = f"Desgaste estimado de {desgaste:.1f}%."
    elif desgaste >= limite_atencao:
        estado = "ATENÇÃO"
        motivo = f"Desgaste estimado de {desgaste:.1f}%."
    else:
        estado = "BOA"
        motivo = f"Capacidade preservada em {saude:.1f}%."

    return {
        "estado": estado,
        "saude_percentual": round(saude, 1),
        "desgaste_percentual": round(desgaste, 1),
        "motivo": motivo,
    }


def diagnosticar_bateria(
    limite_atencao=LIMITE_ATENCAO_DESGASTE,
    limite_critico=LIMITE_CRITICO_DESGASTE,
):
    inicio = time.monotonic()
    wmi = ler_bateria_wmi()
    psutil_dados = ler_bateria_psutil()

    nivel_percentual = (
        wmi["nivel_percentual"]
        if wmi["nivel_percentual"] is not None
        else psutil_dados["nivel_percentual"]
    )

    report = executar_battery_report()
    report_dados = (
        ler_valores_report(report["caminho"])
        if report["disponivel"]
        else {
            "capacidade_original_mwh": None,
            "capacidade_atual_mwh": None,
            "ciclos": None,
            "modelo": None,
            "fabricante": None,
            "texto": "",
        }
    )

    modelo = (
        report_dados["modelo"]
        if report_dados["modelo"]
        else wmi["modelo"]
    )
    fabricante = (
        report_dados["fabricante"]
        if report_dados["fabricante"]
        else wmi["fabricante"]
    )

    classificacao = calcular_saude(
        report_dados["capacidade_original_mwh"],
        report_dados["capacidade_atual_mwh"],
        limite_atencao,
        limite_critico,
    )

    caminho_report = report["caminho"]
    erro = report["erro"]

    return {
        "estado": classificacao["estado"],
        "presente": wmi["presente"] or psutil_dados["nivel_percentual"] is not None,
        "fabricante": fabricante,
        "modelo": modelo,
        "capacidade_original_mwh": report_dados["capacidade_original_mwh"],
        "capacidade_atual_mwh": report_dados["capacidade_atual_mwh"],
        "nivel_percentual": nivel_percentual,
        "tensao_mv": wmi["tensao_mv"],
        "estado_carregamento": wmi["estado"],
        "conectada": psutil_dados["conectada"],
        "tempo_restante_segundos": psutil_dados["tempo_restante_segundos"],
        "ciclos": report_dados["ciclos"],
        "saude_percentual": classificacao["saude_percentual"],
        "desgaste_percentual": classificacao["desgaste_percentual"],
        "motivo": classificacao["motivo"],
        "propriedades": wmi["propriedades"],
        "caminho_battery_report": caminho_report,
        "erro": erro,
        "duracao_segundos": round(time.monotonic() - inicio, 2),
    }
