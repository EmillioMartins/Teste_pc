import os
import tempfile
import threading
import time
from typing import Callable, Optional

import psutil


RESERVA_DISCO_MB = 1024
TAMANHO_PADRAO_BLOCO_MB = 8


def listar_unidades():
    unidades = []
    for particao in psutil.disk_partitions(all=False):
        if not particao.mountpoint:
            continue
        try:
            uso = psutil.disk_usage(particao.mountpoint)
            unidades.append({
                "montagem": particao.mountpoint,
                "dispositivo": particao.device or particao.mountpoint,
                "sistema_arquivos": particao.fstype or "Desconhecido",
                "espaco_livre_mb": int(uso.free / (1024 ** 2)),
                "espaco_total_mb": int(uso.total / (1024 ** 2)),
            })
        except (PermissionError, OSError):
            continue
    return unidades


def executar_benchmark(
    unidade_montagem: str,
    quantidade_mb: int,
    evento_parada: threading.Event,
    atualizar_progresso: Optional[Callable[[float, str], None]] = None,
):
    inicio = time.monotonic()
    arquivo_temporario = None
    gravacao_mb_por_segundo = None
    leitura_mb_por_segundo = None

    try:
        if quantidade_mb <= 0:
            raise ValueError("O tamanho do teste deve ser maior que zero.")

        uso = psutil.disk_usage(unidade_montagem)
        livre_mb = int(uso.free / (1024 ** 2))
        if livre_mb - quantidade_mb < RESERVA_DISCO_MB:
            raise RuntimeError(
                f"Espaço insuficiente. Disponível: {livre_mb} MB; "
                f"reserva mínima exigida: {RESERVA_DISCO_MB} MB."
            )

        descritor, arquivo_temporario = tempfile.mkstemp(
            prefix="diagnostico_benchmark_",
            suffix=".tmp",
            dir=unidade_montagem,
        )
        os.close(descritor)

        tamanho_mb = quantidade_mb
        bloco_bytes = bytearray(
            (TAMANHO_PADRAO_BLOCO_MB * 1024 * 1024)
        )
        bloco_bytes[:] = bytes([0xA5]) * len(bloco_bytes)

        inicio_gravacao = time.monotonic()
        escritos_mb = 0
        with open(arquivo_temporario, "wb", buffering=0) as arquivo:
            while escritos_mb < tamanho_mb:
                if evento_parada.is_set():
                    break
                tamanho_atual_mb = min(
                    TAMANHO_PADRAO_BLOCO_MB,
                    tamanho_mb - escritos_mb,
                )
                dados = (
                    bloco_bytes
                    if tamanho_atual_mb == TAMANHO_PADRAO_BLOCO_MB
                    else bloco_bytes[:tamanho_atual_mb * 1024 * 1024]
                )
                arquivo.write(dados)
                escritos_mb += tamanho_atual_mb

                progresso = (escritos_mb / tamanho_mb) * 50
                if atualizar_progresso:
                    atualizar_progresso(
                        progresso,
                        f"Gravando: {escritos_mb} MB de {tamanho_mb} MB",
                    )

        duracao_gravacao = time.monotonic() - inicio_gravacao
        if duracao_gravacao > 0 and escritos_mb > 0:
            gravacao_mb_por_segundo = escritos_mb / duracao_gravacao

        if evento_parada.is_set():
            estado = "TESTE INTERROMPIDO"
            finalizacao = "Interrompido pelo usuário"
        else:
            inicio_leitura = time.monotonic()
            lidos_mb = 0
            with open(arquivo_temporario, "rb", buffering=0) as arquivo:
                while lidos_mb < tamanho_mb:
                    if evento_parada.is_set():
                        break
                    dados = arquivo.read(
                        TAMANHO_PADRAO_BLOCO_MB * 1024 * 1024
                    )
                    if not dados:
                        break
                    lidos_mb += len(dados) / (1024 * 1024)

                    progresso = 50 + (
                        (lidos_mb / tamanho_mb) * 50
                    )
                    if atualizar_progresso:
                        atualizar_progresso(
                            progresso,
                            f"Lendo: {lidos_mb:.1f} MB de {tamanho_mb} MB",
                        )

            duracao_leitura = time.monotonic() - inicio_leitura
            if duracao_leitura > 0 and lidos_mb > 0:
                leitura_mb_por_segundo = lidos_mb / duracao_leitura

            if evento_parada.is_set():
                estado = "TESTE INTERROMPIDO"
                finalizacao = "Interrompido pelo usuário"
            else:
                estado = "CONCLUÍDO"
                finalizacao = "Concluído normalmente"

        duracao_total = time.monotonic() - inicio
        return {
            "estado": estado,
            "unidade": unidade_montagem,
            "espaco_livre_mb": livre_mb,
            "quantidade_testada_mb": escritos_mb,
            "gravacao_mb_por_segundo": (
                round(gravacao_mb_por_segundo, 2)
                if gravacao_mb_por_segundo is not None
                else None
            ),
            "leitura_mb_por_segundo": (
                round(leitura_mb_por_segundo, 2)
                if leitura_mb_por_segundo is not None
                else None
            ),
            "duracao_segundos": round(duracao_total, 2),
            "finalizacao": finalizacao,
            "arquivo_temporario": arquivo_temporario,
        }
    except (OSError, PermissionError, ValueError, RuntimeError) as erro:
        return {
            "estado": "TESTE INTERROMPIDO",
            "unidade": unidade_montagem,
            "espaco_livre_mb": (
                int(psutil.disk_usage(unidade_montagem).free / (1024 ** 2))
                if os.path.exists(unidade_montagem)
                else None
            ),
            "quantidade_testada_mb": 0,
            "gravacao_mb_por_segundo": None,
            "leitura_mb_por_segundo": None,
            "duracao_segundos": round(time.monotonic() - inicio, 2),
            "finalizacao": f"Erro: {erro}",
            "arquivo_temporario": arquivo_temporario,
        }
    finally:
        if arquivo_temporario and os.path.exists(arquivo_temporario):
            try:
                os.remove(arquivo_temporario)
            except OSError:
                pass
