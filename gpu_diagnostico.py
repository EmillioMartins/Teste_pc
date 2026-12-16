import shutil
import time


def identificar_compatibilidade_gpu():
    fornecedores = []

    if shutil.which("nvidia-smi"):
        fornecedores.append("NVIDIA")

    if shutil.which("rocm-smi"):
        fornecedores.append("AMD ROCm")

    try:
        import torch

        if hasattr(torch, "cuda") and torch.cuda.is_available():
            if "NVIDIA" not in fornecedores:
                fornecedores.append("NVIDIA ou AMD via PyTorch")
        if hasattr(torch, "xpu") and torch.xpu.is_available():
            fornecedores.append("Intel")
    except ImportError:
        pass

    try:
        import wmi

        sistema = wmi.WMI()
        for dispositivo in sistema.Win32_VideoController():
            compatibilidade = (dispositivo.AdapterCompatibility or "").upper()
            nome = (dispositivo.Name or "").upper()
            if "INTEL" in compatibilidade or "INTEL" in nome:
                if "Intel" not in fornecedores:
                    fornecedores.append("Intel")
            if "AMD" in compatibilidade or "ATI" in compatibilidade:
                if "AMD" not in fornecedores and "AMD ROCm" not in fornecedores:
                    fornecedores.append("AMD")
    except Exception:
        pass

    if not fornecedores:
        fornecedores.append("Não identificado")

    return sorted(set(fornecedores))


def executar_carga_gpu(duracao, evento_parada):
    compatibilidade = identificar_compatibilidade_gpu()

    try:
        import torch
    except ImportError:
        return {
            "estado": "NAO_SUPORTADO",
            "mensagem": "Teste GPU indisponível: pacote PyTorch não instalado.",
            "compatibilidade": compatibilidade,
            "operacoes": 0,
        }

    dispositivo = None
    nome_dispositivo = "GPU"

    if hasattr(torch, "cuda") and torch.cuda.is_available():
        dispositivo = torch.device("cuda")
        nome_dispositivo = torch.cuda.get_device_name(0)
    elif hasattr(torch, "xpu") and torch.xpu.is_available():
        dispositivo = torch.device("xpu")
        nome_dispositivo = torch.xpu.get_device_name(0)

    if dispositivo is None:
        return {
            "estado": "NAO_SUPORTADO",
            "mensagem": (
                "Teste GPU indisponível: NVIDIA, AMD ou Intel não apresentou "
                "um backend compatível pelo PyTorch."
            ),
            "compatibilidade": compatibilidade,
            "operacoes": 0,
        }

    try:
        matriz = torch.ones((1024, 1024), device=dispositivo)
        inicio = time.monotonic()
        operacoes = 0

        while (
            time.monotonic() - inicio < duracao
            and not evento_parada.is_set()
        ):
            matriz = torch.matmul(matriz, matriz)
            if hasattr(torch, "cuda") and dispositivo.type == "cuda":
                torch.cuda.synchronize()
            elif hasattr(torch, "xpu") and dispositivo.type == "xpu":
                torch.xpu.synchronize()
            operacoes += 1

            if operacoes % 5 == 0:
                tempo_decorrido = time.monotonic() - inicio
                if tempo_decorrido >= duracao:
                    break

        if evento_parada.is_set():
            estado = "INTERRUPPIDO"
            mensagem = "GPU: INTERRUPPIDO - teste encerrado antes da duração configurada."
        else:
            estado = "OK"
            mensagem = (
                f"GPU: OK - {nome_dispositivo}\n"
                f"GPU: {operacoes} ciclos de cálculo concluídos"
            )

        del matriz
        if hasattr(torch, "cuda") and dispositivo.type == "cuda":
            torch.cuda.empty_cache()
        elif hasattr(torch, "xpu") and dispositivo.type == "xpu":
            torch.xpu.empty_cache()

        return {
            "estado": estado,
            "mensagem": mensagem,
            "compatibilidade": compatibilidade,
            "operacoes": operacoes,
        }
    except Exception as erro:
        return {
            "estado": "FALHA",
            "mensagem": f"GPU: POSSÍVEL FALHA - erro durante o teste: {erro}",
            "compatibilidade": compatibilidade,
            "operacoes": 0,
        }
