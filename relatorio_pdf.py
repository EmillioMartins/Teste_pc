import json
import os
import platform
from datetime import datetime

import psutil
import wmi
from relatorio_geral import gerar_consolidado
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)


def coletar_identificacao():
    identificacao = {
        "data": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "sistema": f"{platform.system()} {platform.release()}",
        "arquitetura": platform.machine(),
        "processador": "Não identificado",
        "memoria_ram": "Não identificada",
        "placa_video": "Não identificada",
        "placa_mae": "Não identificada",
        "bios": "Não identificada",
        "discos": [],
    }

    memoria = psutil.virtual_memory()
    identificacao["memoria_ram"] = f"{memoria.total / (1024 ** 3):.2f} GB"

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
        sistema = wmi.WMI()

        placas_mae = list(sistema.Win32_BaseBoard())
        if placas_mae:
            identificacao["placa_mae"] = (
                f"{placas_mae[0].Manufacturer} {placas_mae[0].Product}"
            )

        bios = list(sistema.Win32_BIOS())
        if bios:
            identificacao["bios"] = bios[0].SMBIOSBIOSVersion

        placas_video = list(sistema.Win32_VideoController())
        if placas_video:
            nomes = [
                placa.Name
                for placa in placas_video
                if getattr(placa, "Name", None)
            ]
            identificacao["placa_video"] = ", ".join(nomes)

        for disco in sistema.Win32_DiskDrive():
            identificacao["discos"].append(
                f"{getattr(disco, 'Model', 'Modelo desconhecido')} "
                f"- {getattr(disco, 'Size', 'tamanho desconhecido')} bytes "
                f"- Status: {getattr(disco, 'Status', 'desconhecido')}"
            )
    except Exception:
        pass

    if not identificacao["discos"]:
        for particao in psutil.disk_partitions(all=False):
            try:
                uso = psutil.disk_usage(particao.mountpoint)
                identificacao["discos"].append(
                    f"{particao.device} - "
                    f"{uso.total / (1024 ** 3):.2f} GB"
                )
            except (OSError, PermissionError):
                continue

    return identificacao


def carregar_historico(caminho_historico):
    if not os.path.exists(caminho_historico):
        return []
    try:
        with open(caminho_historico, "r", encoding="utf-8") as arquivo:
            registros = json.load(arquivo)
        return registros if isinstance(registros, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def calcular_classificacao(registros):
    if not registros:
        return "REPROVADO", "Nenhum módulo foi executado."

    estados = []
    falhas = []
    tipos_executados = {
        registro.get("tipo")
        for registro in registros
        if registro.get("tipo")
    }

    componentes_executados = set(tipos_executados)
    if "ambos" in componentes_executados:
        componentes_executados.update({"cpu", "gpu"})

    tipos_obrigatorios = {
        "cpu",
        "gpu",
        "ram",
        "armazenamento",
        "windows",
        "rede",
    }

    tipos_nao_executados = tipos_obrigatorios - componentes_executados

    for registro in registros:
        resultado = str(registro.get("resultado", "")).upper()
        estados.append(resultado)
        if resultado in {
            "POSSÍVEL FALHA",
            "TESTE INTERROMPIDO",
            "ALERTA TÉRMICO",
            "REPROVADO",
        }:
            falhas.append(
                f"{registro.get('tipo', 'Módulo')}: "
                f"{registro.get('motivo') or resultado}"
            )

    if falhas:
        return "REPROVADO", "Falhas ou interrupções identificadas nos testes."
    if tipos_nao_executados:
        return "ATENÇÃO", (
            "Testes obrigatórios não executados: "
            + ", ".join(sorted(tipos_nao_executados))
            + "."
        )

    if any("ALERTA" in estado for estado in estados):
        return "ATENÇÃO", "Foi detectada uma condição que requer avaliação."
    if "ATENÇÃO" in estados:
        return "ATENÇÃO", "Limitação ou condição que requer avaliação foi registrada."
    return "APROVADO", "Os módulos registrados não apresentaram falhas."


def gerar_pdf(caminho_pdf, caminho_historico, cabecalho="Laudo Técnico"):
    identificacao = coletar_identificacao()
    registros = carregar_historico(caminho_historico)
    classificacao, justificativa = calcular_classificacao(registros)

    estilos = getSampleStyleSheet()
    estilos.add(ParagraphStyle(
        name="TituloTecnico",
        parent=estilos["Title"],
        alignment=TA_CENTER,
        fontName="Helvetica-Bold",
        fontSize=18,
        textColor=colors.HexColor("#1F4E78"),
        spaceAfter=12,
    ))
    estilos.add(ParagraphStyle(
        name="SecaoTecnica",
        parent=estilos["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=colors.HexColor("#1F4E78"),
        spaceBefore=10,
        spaceAfter=6,
    ))

    pasta = os.path.dirname(os.path.abspath(caminho_pdf))
    os.makedirs(pasta, exist_ok=True)

    documento = SimpleDocTemplate(
        caminho_pdf,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=cabecalho,
    )

    conteudo = []
    conteudo.append(Paragraph(cabecalho, estilos["TituloTecnico"]))
    conteudo.append(
        Paragraph(
            f"Gerado em {identificacao['data']}",
            estilos["Normal"],
        )
    )
    conteudo.append(Spacer(1, 5 * mm))

    dados_equipamento = [
        ["Item", "Identificação"],
        ["Sistema", identificacao["sistema"]],
        ["Arquitetura", identificacao["arquitetura"]],
        ["Processador", identificacao["processador"]],
        ["Memória RAM", identificacao["memoria_ram"]],
        ["Placa de vídeo", identificacao["placa_video"]],
        ["Placa-mãe", identificacao["placa_mae"]],
        ["BIOS", identificacao["bios"]],
    ]
    tabela = Table(dados_equipamento, colWidths=[38 * mm, 138 * mm])
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#EAF2F8")]),
    ]))
    conteudo.append(Paragraph(
        "Identificação do equipamento",
        estilos["SecaoTecnica"],
    ))
    conteudo.append(tabela)

    conteudo.append(Paragraph("Discos identificados", estilos["SecaoTecnica"]))
    if identificacao["discos"]:
        for disco in identificacao["discos"]:
            conteudo.append(Paragraph(f"- {disco}", estilos["Normal"]))
    else:
        conteudo.append(Paragraph(
            "- Nenhum disco identificado.",
            estilos["Normal"],
        ))

    conteudo.append(PageBreak())
    conteudo.append(Paragraph("Resultados dos testes", estilos["SecaoTecnica"]))

    if not registros:
        conteudo.append(Paragraph(
            "Nenhum teste executado foi encontrado no histórico.",
            estilos["Normal"],
        ))

    for registro in reversed(registros[-50:]):
        tipo = str(registro.get("tipo", "não informado")).upper()
        resultado = str(registro.get("resultado", "não informado"))
        data_hora = str(registro.get("data_hora", "não informada"))
        finalizacao = str(registro.get("finalizacao", "não informada"))
        motivo = str(registro.get("motivo", "") or "Nenhum")

        conteudo.append(Paragraph(
            f"<b>{tipo}</b> - {data_hora}",
            estilos["Heading3"],
        ))

        detalhes = [
            ["Campo", "Valor"],
            ["Resultado", resultado],
            ["Finalização", finalizacao],
            ["Duração", f"{registro.get('tempo_total_segundos', 'não informada')} s"],
            ["Erro ou observação", motivo],
        ]

        if tipo == "RAM":
            detalhes.append([
                "Quantidade testada",
                f"{registro.get('quantidade_testada_mb', 'não informada')} MB",
            ])
            detalhes.append([
                "Erros encontrados",
                str(registro.get("erros_encontrados", "não informado")),
            ])
        elif tipo == "ARMAZENAMENTO":
            detalhes.append([
                "Gravação",
                f"{registro.get('gravacao_mb_por_segundo', 'não disponível')} MB/s",
            ])
            detalhes.append([
                "Leitura",
                f"{registro.get('leitura_mb_por_segundo', 'não disponível')} MB/s",
            ])
        elif tipo == "REDE":
            detalhes.append([
                "Perda",
                f"{registro.get('percentual_perda', 'não informada')}%",
            ])
            detalhes.append([
                "Latência média",
                f"{registro.get('tempo_medio_ms', 'não disponível')} ms",
            ])
            detalhes.append([
                "Jitter",
                f"{registro.get('jitter_ms', 'não disponível')} ms",
            ])

        for campo in (
            "pico_cpu_percentual",
            "pico_gpu_percentual",
            "temperatura_maxima_celsius",
        ):
            if campo in registro:
                rotulos = {
                    "pico_cpu_percentual": "Pico da CPU",
                    "pico_gpu_percentual": "Pico da GPU",
                    "temperatura_maxima_celsius": "Temperatura máxima",
                }
                valor = registro[campo]
                if campo == "temperatura_maxima_celsius":
                    valor = f"{valor} °C" if valor is not None else "não disponível"
                elif campo.startswith("pico"):
                    valor = f"{valor}%" if valor is not None else "não disponível"
                detalhes.append([rotulos[campo], str(valor)])

        tabela_resultado = Table(detalhes, colWidths=[45 * mm, 131 * mm])
        tabela_resultado.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B9BD5")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        conteudo.append(tabela_resultado)
        conteudo.append(Spacer(1, 4 * mm))

    conteudo.append(PageBreak())
    conteudo.append(Paragraph("Classificação geral", estilos["SecaoTecnica"]))

    cor = {
        "APROVADO": colors.green,
        "ATENÇÃO": colors.orange,
        "REPROVADO": colors.red,
    }[classificacao]

    tabela_classificacao = Table(
        [["Resultado", classificacao], ["Justificativa", justificativa]],
        colWidths=[45 * mm, 131 * mm],
    )
    tabela_classificacao.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), cor),
        ("TEXTCOLOR", (0, 0), (0, 0), colors.white),
        ("FONTNAME", (0, 0), (0, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (0, 1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    conteudo.append(tabela_classificacao)

    conteudo.append(Spacer(1, 8 * mm))
    conteudo.append(Paragraph(
        "Observação: este laudo consolida os resultados disponíveis no sistema "
        "e não substitui ferramentas especializadas de bancada.",
        estilos["Normal"],
    ))

    documento.build(conteudo)
    return caminho_pdf


def gerar_laudo_completo(caminho_pdf, caminho_historico,
                         cabecalho="Laudo Técnico Completo"):
    consolidado = gerar_consolidado(caminho_historico)
    identificacao = consolidado["identificacao"]
    registros = consolidado["registros"]
    situacoes = consolidado["situacoes"]
    contagem = consolidado["contagem"]
    problemas = consolidado["problemas"]

    estilos = getSampleStyleSheet()
    estilos.add(ParagraphStyle(
        name="TituloCompleto",
        parent=estilos["Title"],
        alignment=TA_CENTER,
        fontName="Helvetica-Bold",
        fontSize=18,
        textColor=colors.HexColor("#1F4E78"),
        spaceAfter=10,
    ))
    estilos.add(ParagraphStyle(
        name="SecaoCompleta",
        parent=estilos["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=colors.HexColor("#1F4E78"),
        spaceBefore=8,
        spaceAfter=5,
    ))

    pasta = os.path.dirname(os.path.abspath(caminho_pdf))
    os.makedirs(pasta, exist_ok=True)

    documento = SimpleDocTemplate(
        caminho_pdf,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=cabecalho,
    )
    conteudo = [
        Paragraph(cabecalho, estilos["TituloCompleto"]),
        Paragraph(
            f"Data do diagnóstico: {identificacao['data_hora']}",
            estilos["Normal"],
        ),
        Spacer(1, 5 * mm),
        Paragraph("Identificação do equipamento", estilos["SecaoCompleta"]),
    ]

    dados = [
        ["Campo", "Identificação"],
        ["Nome do computador", identificacao["nome_computador"]],
        ["Fabricante", identificacao["fabricante"]],
        ["Modelo", identificacao["modelo"]],
        ["Processador", identificacao["processador"]],
        ["Placa-mãe", identificacao["placa_mae"]],
        ["Memória RAM", identificacao["memoria_ram"]],
        ["Placa de vídeo", identificacao["placa_video"]],
        ["Sistema operacional", identificacao["sistema_operacional"]],
        ["Arquitetura", identificacao["arquitetura"]],
    ]
    tabela = Table(dados, colWidths=[45 * mm, 131 * mm])
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#EAF2F8")]),
    ]))
    conteudo.append(tabela)

    conteudo.append(Paragraph("Discos identificados", estilos["SecaoCompleta"]))
    if identificacao["discos"]:
        linhas_discos = []
        for disco in identificacao["discos"]:
            tamanho = disco.get("tamanho")
            if isinstance(tamanho, (int, float)):
                tamanho_texto = f"{float(tamanho) / (1024 ** 3):.2f} GB"
            else:
                tamanho_texto = str(tamanho or "não informado")
            linhas_discos.append(
                f"{disco['modelo']} - {tamanho_texto} "
                f"- {disco['status']}"
            )
        for linha in linhas_discos:
            conteudo.append(Paragraph(f"- {linha}", estilos["Normal"]))
    else:
        conteudo.append(Paragraph(
            "- Nenhum disco identificado.",
            estilos["Normal"],
        ))

    conteudo.append(PageBreak())
    conteudo.append(Paragraph("Situação dos testes", estilos["SecaoCompleta"]))

    nomes_modulos = {
        "cpu": "CPU",
        "gpu": "GPU",
        "ram": "Memória RAM",
        "armazenamento": "HD/SSD",
        "smart": "SMART dos discos",
        "bateria": "Bateria",
        "windows": "Diagnóstico do Windows",
        "rede": "Rede",
    }
    dados_situacao = [["Módulo", "Situação"]]
    for tipo, nome in nomes_modulos.items():
        dados_situacao.append([nome, situacoes.get(tipo, "NÃO EXECUTADO")])

    tabela_situacao = Table(dados_situacao, colWidths=[70 * mm, 106 * mm])
    tabela_situacao.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    conteudo.append(tabela_situacao)

    conteudo.append(Paragraph("Resumo geral", estilos["SecaoCompleta"]))
    dados_resumo = [
        ["Indicador", "Quantidade"],
        ["Testes executados", str(contagem["executados"])],
        ["Aprovados", str(contagem["aprovados"])],
        ["Com alertas", str(contagem["alertas"])],
        ["Reprovados", str(contagem["reprovados"])],
        ["Não executados", str(contagem["nao_executados"])],
        ["Resultado geral", consolidado["resultado_geral"]],
    ]
    tabela_resumo = Table(dados_resumo, colWidths=[70 * mm, 106 * mm])
    tabela_resumo.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B9BD5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    conteudo.append(tabela_resumo)

    conteudo.append(Paragraph("Principais problemas", estilos["SecaoCompleta"]))
    if problemas:
        for problema in problemas:
            conteudo.append(Paragraph(f"- {problema}", estilos["Normal"]))
    else:
        conteudo.append(Paragraph(
            "- Nenhum problema identificado nos registros disponíveis.",
            estilos["Normal"],
        ))

    conteudo.append(PageBreak())
    conteudo.append(Paragraph("Detalhes dos testes", estilos["SecaoCompleta"]))

    if not registros:
        conteudo.append(Paragraph(
            "Nenhum teste executado foi encontrado no histórico.",
            estilos["Normal"],
        ))

    for tipo, registro in registros.items():
        nome = (
            "CPU e GPU"
            if tipo == "ambos"
            else nomes_modulos.get(tipo, tipo.upper())
        )
        conteudo.append(Paragraph(f"<b>{nome}</b>", estilos["Heading3"]))

        dados_resultado = [
            ["Campo", "Valor"],
            ["Situação", situacoes.get(tipo, "NÃO EXECUTADO")],
            ["Resultado registrado",
             str(registro.get("resultado", "não informado"))],
            ["Data e hora",
             str(registro.get("data_hora", "não informada"))],
            ["Duração",
             f"{registro.get('tempo_total_segundos', 'não informada')} s"],
        ]

        campos_especificos = (
            ("pico_cpu_percentual", "Pico da CPU", "%"),
            ("pico_gpu_percentual", "Pico da GPU", "%"),
            ("temperatura_maxima_celsius", "Temperatura máxima", " °C"),
            ("quantidade_testada_mb", "Quantidade testada", " MB"),
            ("erros_encontrados", "Erros encontrados", ""),
            ("gravacao_mb_por_segundo", "Gravação", " MB/s"),
            ("leitura_mb_por_segundo", "Leitura", " MB/s"),
            ("saude_percentual", "Saúde da bateria", "%"),
            ("desgaste_percentual", "Desgaste da bateria", "%"),
            ("capacidade_original_mwh", "Capacidade original", " mWh"),
            ("capacidade_atual_mwh", "Capacidade atual", " mWh"),
            ("tempo_medio_ms", "Latência média", " ms"),
            ("tempo_menor_ms", "Latência mínima", " ms"),
            ("tempo_maior_ms", "Latência máxima", " ms"),
            ("jitter_ms", "Jitter", " ms"),
            ("percentual_perda", "Perda de pacotes", "%"),
        )
        for chave, rotulo, unidade in campos_especificos:
            if chave in registro:
                valor = registro[chave]
                texto_valor = (
                    "não disponível"
                    if valor is None
                    else f"{valor}{unidade}"
                )
                dados_resultado.append([rotulo, texto_valor])

        if registro.get("motivo"):
            dados_resultado.append([
                "Observação",
                str(registro["motivo"]),
            ])

        tabela_resultado = Table(
            dados_resultado,
            colWidths=[45 * mm, 131 * mm],
        )
        tabela_resultado.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B9BD5")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        conteudo.append(tabela_resultado)
        conteudo.append(Spacer(1, 4 * mm))

    conteudo.append(Spacer(1, 6 * mm))
    conteudo.append(Paragraph(
        "Observações técnicas: este laudo contém apenas dados reais registrados "
        "pelos módulos executados. Testes não realizados não são apresentados "
        "como aprovados. Este documento não substitui ferramentas especializadas "
        "de bancada.",
        estilos["Normal"],
    ))

    documento.build(conteudo)
    return caminho_pdf
