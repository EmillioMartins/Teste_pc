import re
import subprocess
import threading
import time
from statistics import mean


DESTINO_PADRAO = "8.8.8.8"


def validar_destino(destino):
    destino = destino.strip()
    if not destino:
        raise ValueError("Informe um endereço ou servidor válido.")
    if len(destino) > 253:
        raise ValueError("O destino informado é muito longo.")
    if any(ord(caractere) < 32 for caractere in destino):
        raise ValueError("O destino contém caracteres inválidos.")
    return destino


def executar_ping(destino, quantidade_pacotes=10, timeout_segundos=5,
                  evento_parada=None):
    destino = validar_destino(destino)
    evento_parada = evento_parada or threading.Event()
    inicio = time.monotonic()
    latencias = []
    pacotes_recebidos = 0
    saidas = []

    for indice in range(quantidade_pacotes):
        if evento_parada.is_set():
            break

        comando = ["ping", "-n", "1", "-w", str(timeout_segundos * 1000), destino]
        try:
            resultado = subprocess.run(
                comando,
                capture_output=True,
                text=True,
                timeout=timeout_segundos + 2,
                check=False,
            )
            saida = "\n".join(
                parte.strip()
                for parte in (resultado.stdout, resultado.stderr)
                if parte and parte.strip()
            )
            saidas.append(saida)

            correspondencia = re.search(
                r"(?:tempo|time)[=<]\s*(\d+(?:[.,]\d+)?)\s*ms",
                saida,
                flags=re.IGNORECASE,
            )
            if correspondencia:
                latencia = float(
                    correspondencia.group(1).replace(",", ".")
                )
                latencias.append(latencia)
                pacotes_recebidos += 1

        except subprocess.TimeoutExpired:
            saidas.append("O comando ping excedeu o tempo limite.")
        except (OSError, ValueError) as erro:
            saidas.append(f"Falha ao executar ping: {erro}")

        time.sleep(0.5)

    quantidade_enviada = indice + 1 if "indice" in locals() else 0
    quantidade_perdida = max(
        0,
        quantidade_enviada - pacotes_recebidos,
    )
    percentual_perda = (
        (quantidade_perdida / quantidade_enviada) * 100
        if quantidade_enviada
        else 100
    )

    if latencias:
        diferencas = [
            abs(atual - anterior)
            for anterior, atual in zip(latencias, latencias[1:])
        ]
        jitter = mean(diferencas) if diferencas else 0.0
        media = mean(latencias)
        menor = min(latencias)
        maior = max(latencias)
    else:
        jitter = None
        media = None
        menor = None
        maior = None

    texto_saida = "\n".join(saidas)
    destino_bloqueia_icmp = (
        not latencias
        and (
            "geralmente falha" in texto_saida.lower()
            or "destination host unreachable" in texto_saida.lower()
            or "request timed out" in texto_saida.lower()
        )
    )

    if evento_parada.is_set():
        estado = "TESTE INTERROMPIDO"
        finalizacao = "Interrompido pelo usuário"
    elif not latencias:
        estado = "SEM RESPOSTA"
        finalizacao = "Concluído sem respostas"
    else:
        estado = "CONECTIVIDADE OK"
        finalizacao = "Concluído normalmente"

    return {
        "estado": estado,
        "finalizacao": finalizacao,
        "destino": destino,
        "quantidade_enviada": quantidade_enviada,
        "quantidade_recebida": pacotes_recebidos,
        "percentual_perda": round(percentual_perda, 1),
        "tempo_medio_ms": round(media, 2) if media is not None else None,
        "tempo_menor_ms": round(menor, 2) if menor is not None else None,
        "tempo_maior_ms": round(maior, 2) if maior is not None else None,
        "jitter_ms": round(jitter, 2) if jitter is not None else None,
        "duracao_segundos": round(time.monotonic() - inicio, 2),
        "destino_bloqueia_icmp": destino_bloqueia_icmp,
        "saida": texto_saida,
    }
