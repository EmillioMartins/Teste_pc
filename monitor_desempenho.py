import subprocess
from typing import Optional


def ler_frequencia_cpu() -> Optional[float]:
    try:
        import psutil

        frequencia = psutil.cpu_freq()
        if frequencia and frequencia.current:
            return float(frequencia.current)
    except (ImportError, AttributeError, OSError):
        pass
    return None


def ler_dados_gpu():
    dados = {
        "uso_percentual": None,
        "temperatura_celsius": None,
        "memoria_usada_mb": None,
        "memoria_total_mb": None,
        "fornecedor": "Não identificado",
    }

    try:
        resultado = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,temperature.gpu,"
                "memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if resultado.returncode == 0:
            linhas = [
                linha.strip()
                for linha in resultado.stdout.strip().splitlines()
                if linha.strip()
            ]
            if linhas:
                valores = [valor.strip() for valor in linhas[0].split(",")]
                if len(valores) == 4:
                    dados.update({
                        "uso_percentual": float(valores[0]),
                        "temperatura_celsius": float(valores[1]),
                        "memoria_usada_mb": float(valores[2]),
                        "memoria_total_mb": float(valores[3]),
                        "fornecedor": "NVIDIA",
                    })
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError, OSError):
        pass

    return dados
