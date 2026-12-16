import threading
import time
from typing import Callable, Optional

import psutil


TAMANHO_PADRAO_BLOCO_MB = 16
RESERVA_SISTEMA_MB = 512
MENSAGEM_CONTROLE_INTERROMPIDO = "Interrompido pelo usuário"


def obter_informacoes_memoria():
    memoria = psutil.virtual_memory()
    disponivel_mb = int(memoria.available / (1024 ** 2))
    total_mb = int(memoria.total / (1024 ** 2))
    limite_seguro_mb = max(
        0,
        min(disponivel_mb - RESERVA_SISTEMA_MB, disponivel_mb // 2),
    )
    return {
        "total_mb": total_mb,
        "disponivel_mb": disponivel_mb,
        "limite_seguro_mb": limite_seguro_mb,
    }


def executar_teste_memoria(
    quantidade_mb: int,
    evento_parada: threading.Event,
    atualizar_progresso: Optional[Callable[[float, str], None]] = None,
):
    inicio = time.monotonic()
    informacoes = obter_informacoes_memoria()
    limite_seguro_mb = informacoes["limite_seguro_mb"]
    erros = []

    if quantidade_mb <= 0:
        raise ValueError("A quantidade de memória deve ser maior que zero.")
    if limite_seguro_mb <= 0:
        raise RuntimeError(
            "Não há memória segura disponível para executar o diagnóstico."
        )
    if quantidade_mb > limite_seguro_mb:
        raise ValueError(
            f"A quantidade solicitada excede o limite seguro de "
            f"{limite_seguro_mb} MB."
        )

    blocos_restantes = quantidade_mb
    quantidade_testada_mb = 0
    divergencias = 0

    try:
        while blocos_restantes > 0:
            if evento_parada.is_set():
                break

            tamanho_bloco_mb = min(
                TAMANHO_PADRAO_BLOCO_MB,
                blocos_restantes,
            )
            tamanho_bloco_bytes = tamanho_bloco_mb * 1024 * 1024

            bloco = bytearray(tamanho_bloco_bytes)
            bloco[:] = bytes(
                [0xA5]
            ) * tamanho_bloco_bytes

            bloco_lido = bytes(bloco)
            if bloco_lido.count(0xA5) != tamanho_bloco_bytes:
                divergencias += 1
                erros.append(
                    f"Divergência encontrada no bloco de {tamanho_bloco_mb} MB."
                )

            bloco[:] = bytes(
                [0x5A]
            ) * tamanho_bloco_bytes
            bloco_lido = bytes(bloco)
            if bloco_lido.count(0x5A) != tamanho_bloco_bytes:
                divergencias += 1
                erros.append(
                    f"Divergência complementar no bloco de "
                    f"{tamanho_bloco_mb} MB."
                )

            quantidade_testada_mb += tamanho_bloco_mb
            blocos_restantes -= tamanho_bloco_mb
            progresso = (
                quantidade_testada_mb / quantidade_mb
            ) * 100

            if atualizar_progresso:
                atualizar_progresso(
                    progresso,
                    f"Testando bloco de {tamanho_bloco_mb} MB...",
                )

            del bloco_lido
            del bloco

        duracao = time.monotonic() - inicio
        finalizacao = (
            MENSAGEM_CONTROLE_INTERROMPIDO
            if evento_parada.is_set()
            else "Concluído normalmente"
        )

        if divergencias:
            estado = "POSSÍVEL FALHA"
        elif evento_parada.is_set():
            estado = "TESTE INTERROMPIDO"
        else:
            estado = "APROVADO"

        return {
            "estado": estado,
            "quantidade_solicitada_mb": quantidade_mb,
            "quantidade_testada_mb": quantidade_testada_mb,
            "erros_encontrados": divergencias,
            "detalhes_erros": erros,
            "duracao_segundos": round(duracao, 2),
            "finalizacao": finalizacao,
            "progresso_percentual": round(
                (quantidade_testada_mb / quantidade_mb) * 100,
                1,
            ),
            "limite_seguro_mb": limite_seguro_mb,
        }
    except MemoryError as erro:
        duracao = time.monotonic() - inicio
        return {
            "estado": "TESTE INTERROMPIDO",
            "quantidade_solicitada_mb": quantidade_mb,
            "quantidade_testada_mb": quantidade_testada_mb,
            "erros_encontrados": 1,
            "detalhes_erros": [
                f"Memória insuficiente para o bloco de teste: {erro}"
            ],
            "duracao_segundos": round(duracao, 2),
            "finalizacao": "Falha por memória insuficiente",
            "progresso_percentual": round(
                (quantidade_testada_mb / quantidade_mb) * 100,
                1,
            ),
            "limite_seguro_mb": limite_seguro_mb,
        }
