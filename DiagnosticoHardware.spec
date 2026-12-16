# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all

pacotes = ["customtkinter", "reportlab", "wmi", "cpuinfo", "numpy"]
dados = []
dependencias_ocultas = []
dependencias_ocultas += ["torch", "torch.cuda", "torch.xpu"]

for pacote in pacotes:
    collected_datas, collected_binaries, collected_hiddenimports = collect_all(pacote)
    dados += collected_datas
    dependencias_ocultas += collected_hiddenimports

a = Analysis(
    ["Meu_teste.py"],
    pathex=[],
    binaries=[],
    datas=dados,
    hiddenimports=dependencias_ocultas,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DiagnosticoHardware",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
