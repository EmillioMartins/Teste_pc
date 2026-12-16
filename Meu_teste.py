import platform
import time

import psutil
import wmi
from cpuinfo import get_cpu_info


def identificar_hardware():
    sistema = wmi.WMI()
    print("=== SISTEMA OPERACIONAL ===")
    print(f"Sistema: {platform.system()} {platform.release()} (Build {platform.version()})")
    print(f"Arquitetura: {platform.machine()}")

    print("\n=== PLACA-MÃE E BIOS ===")
    for placa in sistema.Win32_BaseBoard():
        print(f"Fabricante: {placa.Manufacturer}")
        print(f"Modelo: {placa.Product}")
    for bios in sistema.Win32_BIOS():
        print(f"Versão da BIOS: {bios.SMBIOSBIOSVersion}")

    print("\n=== DISCOS ===")
    for disco in sistema.Win32_DiskDrive():
        print(f"Modelo: {disco.Model}")
        print(f"Status: {disco.Status}")


def identificar_processador_e_memoria():
    info_cpu = get_cpu_info()
    nucleos = psutil.cpu_count(logical=False)
    threads = psutil.cpu_count(logical=True)
    ram = psutil.virtual_memory()

    print("\n=== PROCESSADOR ===")
    print(f"Modelo: {info_cpu.get('brand_raw', 'Desconhecido')}")
    print(f"Núcleos físicos: {nucleos} | Threads: {threads}")

    print("\n=== MEMÓRIA RAM ===")
    print(f"Total: {ram.total / (1024 ** 3):.2f} GB")

    for _ in range(3):
        uso_cpu = psutil.cpu_percent(interval=1)
        ram = psutil.virtual_memory()
        usado = ram.used / (1024 ** 3)
        print(f"Uso da CPU: {uso_cpu:.1f}%")
        print(f"Uso da RAM: {usado:.2f} GB / {ram.total / (1024 ** 3):.2f} GB ({ram.percent:.1f}%)")
        time.sleep(1)


if __name__ == "__main__":
    identificar_hardware()
    identificar_processador_e_memoria()
