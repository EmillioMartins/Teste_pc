import ctypes
import os
import subprocess
import time


TIMEOUT_SFC_SEGUNDOS = 600


def executar_como_administrador():
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except AttributeError:
        return False


def interpretar_resultado_sfc(codigo_retorno, saida):
    texto = saida.lower()

    if codigo_retorno == 0:
        if "não encontrou nenhuma violação" in texto or "did not find any integrity violations" in texto:
            estado = "INTEGRIDADE OK"
            mensagem = "Nenhuma violação de integridade encontrada."
        else:
            estado = "VERIFICADO"
            mensagem = "A verificação foi concluída. Revise a saída detalhada."
    elif codigo_retorno == 1:
        estado = "FALHA"
        mensagem = "Foi encontrada uma falha que o SFC não pôde corrigir."
    else:
        estado = "FALHA"
        mensagem = f"O SFC retornou o código inesperado {codigo_retorno}."

    if (
        "privileges" in texto
        or "privilégios" in texto
        or "administrator" in texto
        or "administrador" in texto
    ):
        estado = "PRIVILEGIOS NECESSARIOS"
        mensagem = "A verificação exige execução em uma janela como administrador."

    if (
        "integrity violations" in texto
        or "violações de integridade" in texto
        or "arquivos corrompidos" in texto
        or "corrupt" in texto
    ):
        estado = "ARQUIVOS CORROMPIDOS"
        mensagem = "Arquivos protegidos do Windows podem estar corrompidos."

    return estado, mensagem


def executar_verificacao_sfc(timeout=TIMEOUT_SFC_SEGUNDOS):
    inicio = time.monotonic()
    administrador = executar_como_administrador()

    if os.name != "nt":
        return {
            "estado": "NAO_SUPORTADO",
            "mensagem": "O diagnóstico SFC está disponível somente no Windows.",
            "saida": "",
            "duracao_segundos": round(time.monotonic() - inicio, 2),
            "administrador": administrador,
        }

    comando = ["sfc", "/verifyonly"]

    try:
        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        saida = "\n".join(
            parte.strip()
            for parte in (resultado.stdout, resultado.stderr)
            if parte and parte.strip()
        )
        estado, mensagem = interpretar_resultado_sfc(
            resultado.returncode,
            saida,
        )
        return {
            "estado": estado,
            "mensagem": mensagem,
            "saida": saida,
            "codigo_retorno": resultado.returncode,
            "duracao_segundos": round(time.monotonic() - inicio, 2),
            "administrador": administrador,
        }
    except subprocess.TimeoutExpired as erro:
        saida = erro.stdout or erro.stderr or ""
        if isinstance(saida, bytes):
            saida = saida.decode("utf-8", errors="replace")
        return {
            "estado": "TIMEOUT",
            "mensagem": (
                f"A verificação excedeu o limite de {timeout} segundos."
            ),
            "saida": saida,
            "codigo_retorno": None,
            "duracao_segundos": round(time.monotonic() - inicio, 2),
            "administrador": administrador,
        }
    except FileNotFoundError:
        return {
            "estado": "NAO_SUPORTADO",
            "mensagem": "O comando sfc não foi encontrado no sistema.",
            "saida": "",
            "codigo_retorno": None,
            "duracao_segundos": round(time.monotonic() - inicio, 2),
            "administrador": administrador,
        }
    except OSError as erro:
        return {
            "estado": "FALHA",
            "mensagem": f"Falha ao iniciar o diagnóstico SFC: {erro}",
            "saida": "",
            "codigo_retorno": None,
            "duracao_segundos": round(time.monotonic() - inicio, 2),
            "administrador": administrador,
        }
