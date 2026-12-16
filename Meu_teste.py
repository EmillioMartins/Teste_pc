import platform

import psutil
import wmi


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
    for particao in psutil.disk_partitions():
        try:
            uso = psutil.disk_usage(particao.mountpoint)
            livre = uso.free / (1024 ** 3)
            total = uso.total / (1024 ** 3)
            print(f"Unidade {particao.device}: {livre:.2f} GB livres de {total:.2f} GB")
        except PermissionError:
            continue


if __name__ == "__main__":
    identificar_hardware()
