import platform
import subprocess
import json
import threading
import multiprocessing
import time
import re
import os
from datetime import datetime
import psutil
import cpuinfo
import wmi
import customtkinter as ctk
from monitor_desempenho import ler_dados_gpu, ler_frequencia_cpu
from gpu_diagnostico import executar_carga_gpu
from teste_memoria import (
    executar_teste_memoria,
    obter_informacoes_memoria,
)
from benchmark_armazenamento import (
    executar_benchmark,
    listar_unidades,
)
from diagnostico_windows import (
    executar_verificacao_sfc,
    executar_como_administrador,
)
from diagnostico_rede import executar_ping, DESTINO_PADRAO
from relatorio_pdf import gerar_pdf, gerar_laudo_completo
from diagnostico_bateria import diagnosticar_bateria
from tkinter import filedialog
from relatorio_geral import (
    gerar_consolidado,
    MODULOS_SUPORTADOS,
    normalizar_estado,
)
from portatil import (
    carregar_configuracoes,
    caminho_historico_seguro,
    caminho_relatorio_seguro,
    espaco_disponivel_mb,
    verificar_espaco_para_relatorio,
    migrar_historico_legado,
    registrar_log,
    identificar_equipamento,
)
from compatibilidade_windows import gerar_diagnostico_compatibilidade
from interface_visual import (
    CORES,
    configurar_tema,
    criar_botao_menu,
    criar_cartao,
    criar_painel_metrica,
    criar_area_status,
    criar_painel_teste,
    criar_painel_resultado,
)

# Configuração visual (Tema Escuro moderno)
configurar_tema()

DURACOES_TESTE = (5, 10, 20)


def executar_carga_processador(evento_parada):
    while not evento_parada.is_set():
        for _ in range(100000):
            914359 * 195731


def ler_temperatura_hardware():
    temperaturas = []

    try:
        sensores = psutil.sensors_temperatures()
        for nome_sensor, leituras in sensores.items():
            for leitura in leituras:
                if leitura.current is not None:
                    temperaturas.append(f"{nome_sensor}: {leitura.current:.1f} °C")
    except (AttributeError, NotImplementedError):
        pass

    try:
        sistema = wmi.WMI(namespace="root/wmi")
        for zona in sistema.MSAcpi_ThermalZoneTemperature():
            if zona.CurrentTemperature:
                celsius = (zona.CurrentTemperature / 10) - 273.15
                temperaturas.append(f"Zona térmica: {celsius:.1f} °C")
    except Exception:
        pass

    try:
        resultado = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=temperature.gpu",
                "--format=csv,noheader,nounits"
            ],
            capture_output=True,
            text=True,
            timeout=3
        )
        if resultado.returncode == 0:
            for indice, temperatura in enumerate(resultado.stdout.strip().splitlines()):
                temperaturas.append(
                    f"GPU {indice}: {float(temperatura.strip()):.1f} °C"
                )
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
        pass

    return temperaturas


def ler_uso_gpu():
    try:
        resultado = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu",
                "--format=csv,noheader,nounits"
            ],
            capture_output=True,
            text=True,
            timeout=3
        )
        if resultado.returncode == 0:
            usos = [
                float(valor.strip())
                for valor in resultado.stdout.strip().splitlines()
                if valor.strip()
            ]
            if usos:
                return max(usos)
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
        pass
    return None


class MeuAidaApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Configurações da janela principal
        self.title("Diagnóstico Técnico de Hardware")
        self.geometry("1180x720")
        self.minsize(980, 620)
        self.configure(fg_color=CORES["fundo"])
        self.configuracoes_portateis = carregar_configuracoes()
        self.identificador_equipamento = identificar_equipamento()
        self.arquivo_historico = caminho_historico_seguro()
        migrar_historico_legado(
            os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "historico_testes.json",
            ),
            self.arquivo_historico,
        )
        self.pasta_relatorios_portatil = caminho_relatorio_seguro()
        self.cadeado_historico = threading.RLock()
        self.protocol("WM_DELETE_WINDOW", self.encerrar_aplicacao)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.menu_lateral = ctk.CTkFrame(
            self,
            width=220,
            fg_color=CORES["painel"],
            corner_radius=0,
        )
        self.menu_lateral.grid(row=0, column=0, sticky="nsew")
        self.menu_lateral.grid_propagate(False)

        ctk.CTkLabel(
            self.menu_lateral,
            text="DIAGNÓSTICO",
            text_color=CORES["laranja"],
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack(padx=20, pady=(24, 5), anchor="w")
        ctk.CTkLabel(
            self.menu_lateral,
            text="Técnico",
            text_color=CORES["texto_secundario"],
            font=ctk.CTkFont(size=12),
        ).pack(padx=20, pady=(0, 18), anchor="w")

        self.area_principal = ctk.CTkFrame(
            self,
            fg_color=CORES["fundo"],
            corner_radius=0,
        )
        self.area_principal.grid(row=0, column=1, sticky="nsew")
        self.area_principal.grid_rowconfigure(1, weight=1)
        self.area_principal.grid_columnconfigure(0, weight=1)

        self.cabecalho = ctk.CTkFrame(
            self.area_principal,
            height=76,
            fg_color=CORES["painel"],
            corner_radius=0,
        )
        self.cabecalho.grid(row=0, column=0, sticky="ew")
        self.cabecalho.grid_columnconfigure(0, weight=1)

        self.lbl_titulo = ctk.CTkLabel(
            self.cabecalho,
            text="Visão Geral",
            text_color=CORES["texto"],
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.lbl_titulo.grid(row=0, column=0, padx=24, pady=(14, 0), sticky="w")

        self.lbl_status_sistema = ctk.CTkLabel(
            self.cabecalho,
            text="Sistema integrado - aguardando diagnóstico",
            text_color=CORES["texto_secundario"],
            font=ctk.CTkFont(size=11),
        )
        self.lbl_status_sistema.grid(row=1, column=0, padx=24, pady=(2, 12), sticky="w")

        self.area_conteudo = ctk.CTkFrame(
            self.area_principal,
            fg_color=CORES["fundo"],
            corner_radius=0,
        )
        self.area_conteudo.grid(row=1, column=0, sticky="nsew", padx=16, pady=16)

        self.visao_geral = ctk.CTkScrollableFrame(
            self.area_conteudo,
            fg_color=CORES["fundo"],
            corner_radius=0,
        )

        # Área dos módulos existentes
        self.abas = ctk.CTkTabview(
            self.area_conteudo,
            fg_color=CORES["painel"],
            segmented_button_fg_color=CORES["painel_2"],
            segmented_button_selected_color=CORES["laranja"],
            segmented_button_selected_hover_color=CORES["laranja_hover"],
        )

        self.tab_geral = self.abas.add("Monitoramento")
        self.tab_discos = self.abas.add("Saúde dos Discos")
        self.tab_placa = self.abas.add("Resumo")
        self.tab_testes = self.abas.add("CPU e GPU")
        self.tab_memoria = self.abas.add("Memória RAM")
        self.tab_armazenamento = self.abas.add("Armazenamento")
        self.tab_windows = self.abas.add("Windows")
        self.tab_rede = self.abas.add("Rede")
        self.tab_relatorio = self.abas.add("Relatório Técnico")
        self.tab_bateria = self.abas.add("Bateria")
        self.tab_relatorio_geral = self.abas.add("Relatório Geral")
        self.tab_compatibilidade = self.abas.add("Compatibilidade")

        # Monta o conteúdo de cada aba
        self.montar_aba_geral()
        self.montar_aba_discos()
        self.montar_aba_placa()
        self.montar_aba_testes()
        self.montar_aba_memoria()
        self.montar_aba_armazenamento()
        self.montar_aba_windows()
        self.montar_aba_rede()
        self.montar_aba_relatorio()
        self.montar_aba_bateria()
        self.montar_aba_relatorio_geral()
        self.montar_aba_compatibilidade()
        self.montar_menu_lateral()
        self.montar_visao_geral()
        self.navegar_para("Visão Geral")

        # Inicia a atualização automática da CPU e RAM
        self.atualizar_tempo_real()

    def montar_menu_lateral(self):
        itens = (
            ("Visão Geral", "visao"),
            ("Monitoramento", "monitoramento"),
            ("Processador (CPU)", "cpu"),
            ("Placa de Vídeo (GPU)", "gpu"),
            ("Memória RAM", "ram"),
            ("Discos e SSD", "discos"),
            ("Saúde da Bateria", "bateria"),
            ("Sistema Windows", "windows"),
            ("Diagnóstico de Rede", "rede"),
            ("Relatório Geral", "relatorio"),
            ("Configurações", "config"),
        )
        self.botoes_menu = {}
        for texto, chave in itens:
            botao = criar_botao_menu(
                self.menu_lateral,
                texto,
                lambda c=texto: self.navegar_para(c),
            )
            botao.pack(fill="x", padx=10, pady=2)
            self.botoes_menu[chave] = botao

        self.botoes_menu["visao"].configure(
            fg_color=CORES["laranja"],
            text_color=CORES["texto"],
        )

    def navegar_para(self, destino):
        for chave, botao in self.botoes_menu.items():
            botao.configure(
                fg_color="transparent",
                text_color=CORES["texto_secundario"],
            )

        mapa_titulo = {
            "Visão Geral": "Visão Geral",
            "Monitoramento": "Monitoramento",
            "Processador (CPU)": "Processador",
            "Placa de Vídeo (GPU)": "Placa de Vídeo",
            "Memória RAM": "Memória RAM",
            "Discos e SSD": "Discos e SSD",
            "Saúde da Bateria": "Saúde da Bateria",
            "Sistema Windows": "Sistema Windows",
            "Diagnóstico de Rede": "Diagnóstico de Rede",
            "Relatório Geral": "Relatório Geral",
            "Configurações": "Configurações",
        }
        mapa_aba = {
            "Visão Geral": None,
            "Monitoramento": "Monitoramento",
            "Processador (CPU)": "CPU e GPU",
            "Placa de Vídeo (GPU)": "CPU e GPU",
            "Memória RAM": "Memória RAM",
            "Discos e SSD": "Saúde dos Discos",
            "Saúde da Bateria": "Bateria",
            "Sistema Windows": "Windows",
            "Diagnóstico de Rede": "Rede",
            "Relatório Geral": "Relatório Geral",
            "Configurações": "Compatibilidade",
        }

        self.lbl_titulo.configure(text=mapa_titulo[destino])
        chave_destino = next(
            (
                chave
                for chave, texto in (
                    ("visao", "Visão Geral"),
                    ("monitoramento", "Monitoramento"),
                    ("cpu", "Processador (CPU)"),
                    ("gpu", "Placa de Vídeo (GPU)"),
                    ("ram", "Memória RAM"),
                    ("discos", "Discos e SSD"),
                    ("bateria", "Saúde da Bateria"),
                    ("windows", "Sistema Windows"),
                    ("rede", "Diagnóstico de Rede"),
                    ("relatorio", "Relatório Geral"),
                    ("config", "Configurações"),
                )
                if texto == destino
            ),
            None,
        )
        if chave_destino and chave_destino in self.botoes_menu:
            self.botoes_menu[chave_destino].configure(
                fg_color=CORES["laranja"],
                text_color=CORES["texto"],
            )

        aba = mapa_aba[destino]
        if destino == "Visão Geral":
            self.abas.pack_forget()
            self.visao_geral.pack(fill="both", expand=True)
            self.atualizar_visao_geral()
        else:
            self.visao_geral.pack_forget()
            self.abas.pack(fill="both", expand=True)
            self.abas.set(aba)

    def montar_visao_geral(self):
        self.visao_geral.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(
            self.visao_geral,
            text="Resumo do equipamento",
            text_color=CORES["texto"],
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 10))

        self.cartoes_visao = {}
        for indice, nome in enumerate(("CPU", "RAM", "GPU", "PLACAMAE", "DISCOS", "BATERIA")):
            linha = indice // 3
            coluna = indice % 3
            cartao = criar_cartao(self.visao_geral, altura=150)
            cartao.grid(row=linha + 1, column=coluna, padx=7, pady=7, sticky="nsew")
            self.cartoes_visao[nome] = cartao

            ctk.CTkLabel(
                cartao,
                text=nome.replace("PLACAMAE", "PLACA-MÃE").replace("DISCOS", "DISCOS"),
                text_color=CORES["texto_secundario"],
                font=ctk.CTkFont(size=11, weight="bold"),
            ).pack(anchor="w", padx=14, pady=(12, 4))
            valor = ctk.CTkLabel(
                cartao,
                text="Identificando...",
                text_color=CORES["texto"],
                font=ctk.CTkFont(size=14, weight="bold"),
                wraplength=260,
                justify="left",
            )
            valor.pack(anchor="w", padx=14, pady=(3, 4), fill="x")
            status = ctk.CTkLabel(
                cartao,
                text="PENDENTE",
                text_color=CORES["texto_secundario"],
                font=ctk.CTkFont(size=11, weight="bold"),
            )
            status.pack(anchor="w", padx=14, pady=(5, 0))
            cartao.valor = valor
            cartao.status = status

        frame_acoes = ctk.CTkFrame(
            self.visao_geral,
            fg_color=CORES["painel"],
            border_width=1,
            border_color=CORES["borda"],
            corner_radius=12,
        )
        frame_acoes.grid(row=3, column=0, columnspan=3, sticky="ew", padx=7, pady=(12, 8))

        ctk.CTkLabel(
            frame_acoes,
            text="Resumo dos diagnósticos",
            text_color=CORES["texto"],
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(12, 6))

        frame_resumo = ctk.CTkFrame(frame_acoes, fg_color="transparent")
        frame_resumo.pack(fill="x", padx=12, pady=(4, 12))
        self.resumos_visao = {}
        for indice, (nome, cor) in enumerate((
            ("Aprovados", CORES["verde"]),
            ("Alertas", CORES["amarelo"]),
            ("Reprovados", CORES["vermelho"]),
            ("Pendentes", CORES["texto_secundario"]),
        )):
            frame = ctk.CTkFrame(frame_resumo, fg_color=CORES["painel_2"], corner_radius=8)
            frame.pack(side="left", expand=True, fill="x", padx=5)
            ctk.CTkLabel(frame, text=nome, text_color=CORES["texto_secundario"], font=ctk.CTkFont(size=11)).pack(pady=(8, 2))
            valor = ctk.CTkLabel(frame, text="0", text_color=cor, font=ctk.CTkFont(size=20, weight="bold"))
            valor.pack(pady=(2, 8))
            self.resumos_visao[nome] = valor

        ctk.CTkButton(
            frame_acoes,
            text="Iniciar Diagnóstico Completo",
            height=44,
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            font=ctk.CTkFont(size=14, weight="bold"),
            command=lambda: self.navegar_para("Processador (CPU)"),
        ).pack(padx=16, pady=(0, 16), fill="x")

    def atualizar_visao_geral(self):
        info_cpu = cpuinfo.get_cpu_info()
        ram = psutil.virtual_memory()

        placa_mae = "Não identificada"
        gpu_texto = "Não identificada"
        bateria_texto = "Não identificada"
        discos_texto = "Não identificado"
        try:
            sistema = wmi.WMI()
            placas = list(sistema.Win32_BaseBoard())
            if placas:
                placa_mae = f"{placas[0].Manufacturer} {placas[0].Product}"
            gpus = list(sistema.Win32_VideoController())
            if gpus:
                gpu_texto = gpus[0].Name or "Não identificada"
            discos = list(sistema.Win32_DiskDrive())
            if discos:
                discos_texto = f"{len(discos)} unidade(s) física(s)"
            baterias = list(sistema.Win32_Battery())
            if baterias:
                bateria_texto = "Bateria presente"
        except Exception:
            pass

        valores = {
            "CPU": info_cpu.get("brand_raw", "Não identificado"),
            "RAM": f"{ram.total / (1024**3):.2f} GB",
            "GPU": gpu_texto,
            "PLACAMAE": placa_mae,
            "DISCOS": discos_texto,
            "BATERIA": bateria_texto,
        }
        for nome, valor in valores.items():
            cartao = self.cartoes_visao[nome]
            cartao.valor.configure(text=valor)
            cartao.status.configure(text="IDENTIFICADO")
            cartao.status.configure(text_color=CORES["verde"])

        try:
            consolidado = gerar_consolidado(str(self.arquivo_historico))
            contagem = consolidado["contagem"]
            self.resumos_visao["Aprovados"].configure(text=str(contagem["aprovados"]))
            self.resumos_visao["Alertas"].configure(text=str(contagem["alertas"]))
            self.resumos_visao["Reprovados"].configure(text=str(contagem["reprovados"]))
            self.resumos_visao["Pendentes"].configure(text=str(contagem["nao_executados"]))
        except Exception as erro:
            registrar_log(f"Falha ao atualizar Visão Geral: {erro}", "interface")

    def montar_aba_geral(self):
        info_cpu = cpuinfo.get_cpu_info()
        nucleos = psutil.cpu_count(logical=False)
        threads = psutil.cpu_count(logical=True)
        ram = psutil.virtual_memory()
        total_gb = ram.total / (1024**3)

        scroll = ctk.CTkScrollableFrame(
            self.tab_geral,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)
        scroll.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(
            scroll,
            text="Monitoramento em Tempo Real",
            text_color=CORES["texto"],
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 10))

        self.painel_cpu = criar_painel_metrica(
            scroll,
            "UTILIZAÇÃO DA CPU",
            "%",
            CORES["azul"],
        )
        self.painel_cpu.grid(row=1, column=0, padx=6, pady=6, sticky="nsew")

        self.painel_ram = criar_painel_metrica(
            scroll,
            "UTILIZAÇÃO DA RAM",
            "%",
            CORES["verde"],
        )
        self.painel_ram.grid(row=1, column=1, padx=6, pady=6, sticky="nsew")

        self.painel_gpu = criar_painel_metrica(
            scroll,
            "UTILIZAÇÃO DA GPU",
            "%",
            CORES["laranja"],
        )
        self.painel_gpu.grid(row=1, column=2, padx=6, pady=6, sticky="nsew")

        self.painel_temp_cpu = criar_area_status(
            scroll,
            "TEMPERATURA DA CPU",
            "Não disponível",
        )
        self.painel_temp_cpu.grid(row=2, column=0, padx=6, pady=6, sticky="nsew")

        self.painel_temp_gpu = criar_area_status(
            scroll,
            "TEMPERATURA DA GPU",
            "Não disponível",
        )
        self.painel_temp_gpu.grid(row=2, column=1, padx=6, pady=6, sticky="nsew")

        frequencia = ler_frequencia_cpu()
        texto_frequencia = (
            f"{frequencia:.0f} MHz"
            if frequencia is not None
            else "Não disponível"
        )
        self.painel_frequencia = criar_area_status(
            scroll,
            "FREQUÊNCIA DA CPU",
            texto_frequencia,
        )
        self.painel_frequencia.grid(row=2, column=2, padx=6, pady=6, sticky="nsew")

        detalhes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            corner_radius=10,
        )
        detalhes.grid(row=3, column=0, columnspan=3, sticky="ew", padx=6, pady=10)

        ctk.CTkLabel(
            detalhes,
            text=info_cpu.get("brand_raw", "Processador não identificado"),
            text_color=CORES["texto"],
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(12, 3))
        ctk.CTkLabel(
            detalhes,
            text=f"Núcleos físicos: {nucleos} | Threads: {threads} | RAM total: {total_gb:.2f} GB",
            text_color=CORES["texto_secundario"],
            font=ctk.CTkFont(size=12),
        ).pack(anchor="w", padx=16, pady=(3, 12))

        self.lbl_cpu_uso = self.painel_cpu.valor
        self.lbl_ram_uso = self.painel_ram.valor
        self.barra_cpu = self.painel_cpu.barra
        self.barra_ram = self.painel_ram.barra

    def montar_aba_discos(self):
        btn_atualizar = ctk.CTkButton(self.tab_discos, text="Escanear Saúde dos Discos Novamente", command=self.carregar_discos_thread)
        btn_atualizar.pack(pady=(5, 10))

        self.caixa_discos = ctk.CTkTextbox(self.tab_discos, width=700, height=340, font=ctk.CTkFont(family="Consolas", size=13))
        self.caixa_discos.pack(padx=10, pady=5)

        # Carrega os dados do disco em segundo plano para não travar a janela
        self.carregar_discos_thread()

    def carregar_discos_thread(self):
        self.caixa_discos.delete("1.0", "end")
        self.caixa_discos.insert("end", "Lendo sensores físicos (S.M.A.R.T.) dos discos... Aguarde...\n")
        threading.Thread(target=self.ler_saude_discos, daemon=True).start()

    def ler_saude_discos(self):
        texto_resultado = ""
        try:
            c = wmi.WMI()
            texto_resultado += "=== STATUS RÁPIDO DO WINDOWS ===\n"
            for disco in c.Win32_DiskDrive():
                texto_resultado += f"• {disco.Model} -> Status: {disco.Status}\n"

            texto_resultado += "\n=== DIAGNÓSTICO PROFUNDO (S.M.A.R.T.) ===\n"
            scan = subprocess.run(
                ["smartctl", "--scan", "-j"],
                capture_output=True,
                text=True,
                timeout=30
            )
            try:
                dispositivos = json.loads(scan.stdout).get("devices", [])
            except json.JSONDecodeError:
                dispositivos = []
                texto_resultado += "Não foi possível interpretar a resposta do smartctl.\n"

            if not dispositivos:
                texto_resultado += "Nenhum disco físico acessível via smartctl.\n(Dica: Execute o VS Code/Terminal como Administrador)\n"
            else:
                for dev in dispositivos:
                    caminho = dev["name"]
                    res = subprocess.run(
                        ["smartctl", "-a", caminho, "-j"],
                        capture_output=True,
                        text=True,
                        timeout=30
                    )
                    try:
                        dados = json.loads(res.stdout)
                    except json.JSONDecodeError:
                        texto_resultado += f"\nDisco: {caminho}\n"
                        texto_resultado += "Resultado indisponível: smartctl retornou dados inválidos.\n"
                        continue

                    modelo = dados.get("model_name", caminho)
                    passou = dados.get("smart_status", {}).get("passed", None)
                    temp = dados.get("temperature", {}).get("current", "N/A")
                    horas = dados.get("power_on_time", {}).get("hours", "N/A")

                    status_txt = "SAUDÁVEL (OK)" if passou else "ALERTA DE FALHA!" if passou is False else "Desconhecido"

                    texto_resultado += f"\nDisco: {modelo} ({caminho})\n"
                    texto_resultado += f" ├── Saúde Geral: {status_txt}\n"
                    texto_resultado += f" ├── Temperatura: {temp} °C\n"
                    texto_resultado += f" └── Tempo Ligado: {horas} horas\n"

                    nvme_log = dados.get("nvme_smart_health_information_log", {})
                    if "percentage_used" in nvme_log:
                        vida = 100 - nvme_log["percentage_used"]
                        texto_resultado += f" └── Vida Útil Restante (SSD): {vida}%\n"

        except FileNotFoundError:
            texto_resultado += "\n[Aviso] 'smartctl' não encontrado. Instale o 'smartmontools' para ver temperatura e vida útil.\n"
        except Exception as e:
            texto_resultado += f"\n[Erro] Falha ao ler discos: {e}\n"

        try:
            self.after(
                0,
                lambda: self.atualizar_caixa_discos(texto_resultado)
            )
        except RuntimeError:
            pass

    def atualizar_caixa_discos(self, texto):
        self.caixa_discos.delete("1.0", "end")
        self.caixa_discos.insert("end", texto)

    def montar_aba_placa(self):
        caixa_sistema = ctk.CTkTextbox(self.tab_placa, width=700, height=380, font=ctk.CTkFont(family="Consolas", size=13))
        caixa_sistema.pack(padx=10, pady=10)

        info = f"=== SISTEMA OPERACIONAL ===\n"
        info += f"Sistema: {platform.system()} {platform.release()} (Build {platform.version()})\n"
        info += f"Arquitetura: {platform.machine()}\n\n"

        try:
            c = wmi.WMI()
            info += "=== PLACA-MÃE E BIOS ===\n"
            for board in c.Win32_BaseBoard():
                info += f"Fabricante: {board.Manufacturer}\n"
                info += f"Modelo: {board.Product}\n"
            for bios in c.Win32_BIOS():
                info += f"Versão da BIOS: {bios.SMBIOSBIOSVersion}\n\n"

            info += "=== PLACA DE VÍDEO ===\n"
            for placa_video in c.Win32_VideoController():
                nome = placa_video.Name or "Desconhecido"
                fabricante = placa_video.AdapterCompatibility or "Desconhecido"
                status = placa_video.Status or "Desconhecido"
                versao_driver = placa_video.DriverVersion or "Desconhecida"
                resolucao = placa_video.VideoModeDescription or "Desconhecida"
                memoria = placa_video.AdapterRAM

                info += f"Modelo: {nome}\n"
                info += f"Fabricante: {fabricante}\n"
                info += f"Status: {status}\n"
                info += f"Versão do driver: {versao_driver}\n"
                info += f"Resolução atual: {resolucao}\n"
                if memoria:
                    info += f"Memória de vídeo: {memoria / (1024**2):.0f} MB\n"
                else:
                    info += "Memória de vídeo: Não informada pelo sistema\n"
                info += "\n"

            info += "=== PARTIÇÕES E ESPAÇO EM DISCO ===\n"
            for part in psutil.disk_partitions():
                try:
                    uso = psutil.disk_usage(part.mountpoint)
                    livre = uso.free / (1024**3)
                    total = uso.total / (1024**3)
                    info += f"Unidade {part.device} ({part.fstype}) -> Livre: {livre:.2f} GB / Total: {total:.2f} GB\n"
                except PermissionError:
                    continue
        except Exception as e:
            info += f"Erro ao ler WMI: {e}\n"

        caixa_sistema.insert("end", info)
        caixa_sistema.configure(state="disabled") # Trava edição do texto

    def montar_aba_testes(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_testes,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        frame_configuracao = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_configuracao.pack(fill="x", padx=15, pady=(12, 8))

        ctk.CTkLabel(
            frame_configuracao,
            text="Duração do teste:",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(10, 8), pady=10)

        self.selecao_duracao = ctk.CTkSegmentedButton(
            frame_configuracao,
            values=[f"{duracao} minutos" for duracao in DURACOES_TESTE]
        )
        self.selecao_duracao.set("5 minutos")
        self.selecao_duracao.pack(side="left", padx=5)

        frame_botoes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_botoes.pack(fill="x", padx=15, pady=8)

        self.btn_teste_cpu = ctk.CTkButton(
            frame_botoes,
            text="Testar CPU",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.iniciar_teste("cpu")
        )
        self.btn_teste_cpu.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_teste_gpu = ctk.CTkButton(
            frame_botoes,
            text="Testar GPU",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.iniciar_teste("gpu")
        )
        self.btn_teste_gpu.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_teste_ambos = ctk.CTkButton(
            frame_botoes,
            text="Testar Ambos",
            fg_color=CORES["painel_3"],
            hover_color=CORES["borda"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.iniciar_teste("ambos")
        )
        self.btn_teste_ambos.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_parar_teste = ctk.CTkButton(
            frame_botoes,
            text="Parar Teste",
            command=self.parar_teste,
            fg_color="#C0392B",
            hover_color="#922B21",
            state="disabled"
        )
        self.btn_parar_teste.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_historico = ctk.CTkButton(
            frame_botoes,
            text="Ver Histórico",
            command=self.exibir_historico,
            state="normal"
        )
        self.btn_historico.pack(side="left", expand=True, padx=5, pady=8)

        self.lbl_status_teste = ctk.CTkLabel(
            scroll,
            text="Nenhum teste em execução.",
            font=ctk.CTkFont(weight="bold")
        )
        self.lbl_status_teste.pack(anchor="w", padx=20, pady=(6, 2))

        self.caixa_resultado_teste = ctk.CTkTextbox(
            scroll,
            width=700,
            height=260,
            font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.caixa_resultado_teste.pack(padx=15, pady=(5, 10))

    def iniciar_teste(self, tipo):
        duracao_texto = self.selecao_duracao.get()
        duracao = int(duracao_texto.split()[0]) * 60
        nomes = {
            "cpu": "CPU",
            "gpu": "GPU",
            "ambos": "CPU e GPU"
        }

        self.btn_teste_cpu.configure(state="disabled")
        self.btn_teste_gpu.configure(state="disabled")
        self.btn_teste_ambos.configure(state="disabled")
        self.btn_parar_teste.configure(state="normal")
        self.selecao_duracao.configure(state="disabled")
        self.evento_parada = multiprocessing.Event()
        self.motivo_interrupcao = ""
        self.temperaturas_maximas = []
        self.processos_teste = []
        self.teste_em_execucao = True
        self.lbl_status_teste.configure(
            text=f"Executando teste de {nomes[tipo]} por {duracao // 60} minutos..."
        )
        self.caixa_resultado_teste.delete("1.0", "end")
        self.caixa_resultado_teste.insert(
            "end",
            "O teste está em execução. Não feche o programa até concluir.\n"
        )

        threading.Thread(
            target=self.executar_teste,
            args=(tipo, duracao),
            daemon=True
        ).start()

    def parar_teste(self):
        if getattr(self, "teste_em_execucao", False):
            self.evento_parada.set()
            self.motivo_interrupcao = "Interrupção solicitada pelo usuário."
            self.lbl_status_teste.configure(
                text="Interrupção solicitada. Encerrando o teste..."
            )

    def montar_aba_memoria(self):
        informacoes = obter_informacoes_memoria()
        limite_seguro = informacoes["limite_seguro_mb"]

        scroll = ctk.CTkScrollableFrame(
            self.tab_memoria,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        opcoes = [128, 256, 512]
        opcoes = [
            tamanho
            for tamanho in opcoes
            if tamanho <= limite_seguro
        ]
        if limite_seguro >= 1024:
            opcoes.append(1024)
        if not opcoes:
            opcoes = [max(16, limite_seguro)]

        frame_quantidade = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_quantidade.pack(fill="x", padx=15, pady=(12, 8))
        ctk.CTkLabel(
            frame_quantidade,
            text="Quantidade a testar:",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(10, 8), pady=10)

        self.selecao_memoria = ctk.CTkSegmentedButton(
            frame_quantidade,
            values=[f"{tamanho} MB" for tamanho in opcoes]
        )
        self.selecao_memoria.set(f"{opcoes[0]} MB")
        self.selecao_memoria.pack(side="left", padx=5)

        ctk.CTkLabel(
            frame_quantidade,
            text=f"Limite seguro: {limite_seguro} MB",
            text_color="#F39C12"
        ).pack(side="right", padx=10)

        frame_controles = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_controles.pack(fill="x", padx=15, pady=8)

        self.btn_teste_memoria = ctk.CTkButton(
            frame_controles,
            text="Iniciar Teste de RAM",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.iniciar_teste_memoria
        )
        self.btn_teste_memoria.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_parar_memoria = ctk.CTkButton(
            frame_controles,
            text="Parar Teste",
            command=self.parar_teste_memoria,
            fg_color=CORES["vermelho"],
            hover_color="#B91C1C",
            text_color=CORES["texto"],
            height=42,
            state="disabled"
        )
        self.btn_parar_memoria.pack(side="left", expand=True, padx=5, pady=8)

        self.progresso_memoria = ctk.CTkProgressBar(
            scroll,
            width=700,
            progress_color=CORES["laranja"],
            fg_color=CORES["painel_3"],
        )
        self.progresso_memoria.pack(padx=15, pady=(8, 4))
        self.progresso_memoria.set(0)

        self.lbl_status_memoria = ctk.CTkLabel(
            scroll,
            text="Aguardando início do teste.",
            font=ctk.CTkFont(weight="bold")
        )
        self.lbl_status_memoria.pack(anchor="w", padx=20, pady=(4, 2))

        self.caixa_resultado_memoria = ctk.CTkTextbox(
            scroll,
            width=700,
            height=260,
            font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.caixa_resultado_memoria.pack(padx=15, pady=(5, 10))
        self.caixa_resultado_memoria.insert(
            "end",
            "Limitação: este teste em execução no Windows não substitui "
            "ferramentas especializadas iniciadas fora do sistema operacional.\n"
        )

    def iniciar_teste_memoria(self):
        texto_quantidade = self.selecao_memoria.get()
        quantidade_mb = int(texto_quantidade.split()[0])

        self.evento_parada_memoria = threading.Event()
        self.btn_teste_memoria.configure(state="disabled")
        self.btn_parar_memoria.configure(state="normal")
        self.selecao_memoria.configure(state="disabled")
        self.progresso_memoria.set(0)
        self.lbl_status_memoria.configure(
            text=f"Testando {quantidade_mb} MB de RAM..."
        )
        self.caixa_resultado_memoria.delete("1.0", "end")

        threading.Thread(
            target=self.executar_teste_memoria,
            args=(quantidade_mb,),
            daemon=True
        ).start()

    def parar_teste_memoria(self):
        if hasattr(self, "evento_parada_memoria"):
            self.evento_parada_memoria.set()
            self.lbl_status_memoria.configure(
                text="Interrupção solicitada. Encerrando o teste de RAM..."
            )

    def executar_teste_memoria(self, quantidade_mb):
        try:
            resultado = executar_teste_memoria(
                quantidade_mb,
                self.evento_parada_memoria,
                lambda progresso, status: self.after(
                    0,
                    lambda p=progresso, s=status: self.atualizar_teste_memoria(
                        p,
                        s
                    )
                )
            )
        except (ValueError, RuntimeError, MemoryError) as erro:
            resultado = {
                "estado": "TESTE INTERROMPIDO",
                "quantidade_solicitada_mb": quantidade_mb,
                "quantidade_testada_mb": 0,
                "erros_encontrados": 1,
                "detalhes_erros": [str(erro)],
                "duracao_segundos": 0,
                "finalizacao": "Falha antes do início",
                "progresso_percentual": 0,
                "limite_seguro_mb": obter_informacoes_memoria()["limite_seguro_mb"],
            }
        except Exception as erro:
            resultado = {
                "estado": "TESTE INTERROMPIDO",
                "quantidade_solicitada_mb": quantidade_mb,
                "quantidade_testada_mb": 0,
                "erros_encontrados": 1,
                "detalhes_erros": [f"Erro inesperado: {erro}"],
                "duracao_segundos": 0,
                "finalizacao": "Falha inesperada",
                "progresso_percentual": 0,
                "limite_seguro_mb": obter_informacoes_memoria()["limite_seguro_mb"],
            }

        dados_historico = {
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": "ram",
            "quantidade_solicitada_mb": resultado["quantidade_solicitada_mb"],
            "quantidade_testada_mb": resultado["quantidade_testada_mb"],
            "erros_encontrados": resultado["erros_encontrados"],
            "tempo_total_segundos": resultado["duracao_segundos"],
            "finalizacao": resultado["finalizacao"],
            "resultado": resultado["estado"],
            "motivo": (
                "; ".join(resultado["detalhes_erros"])
                if resultado["detalhes_erros"]
                else None
            ),
        }
        self.salvar_historico(dados_historico)
        self.after(0, lambda: self.exibir_resultado_memoria(resultado))

    def atualizar_teste_memoria(self, progresso, status):
        self.progresso_memoria.set(progresso / 100)
        self.lbl_status_memoria.configure(text=status)

    def exibir_resultado_memoria(self, resultado):
        texto = "=== RELATÓRIO DO TESTE DE MEMÓRIA RAM ===\n"
        texto += f"Quantidade solicitada: {resultado['quantidade_solicitada_mb']} MB\n"
        texto += f"Quantidade testada: {resultado['quantidade_testada_mb']} MB\n"
        texto += f"Duração: {resultado['duracao_segundos']:.2f} segundos\n"
        texto += f"Finalização: {resultado['finalizacao']}\n"
        texto += f"Erros encontrados: {resultado['erros_encontrados']}\n"
        texto += f"Resultado automático: {resultado['estado']}\n"
        texto += "\nObservação: o teste executado no Windows não substitui "
        texto += "ferramentas especializadas iniciadas fora do sistema operacional."

        if resultado["detalhes_erros"]:
            texto += "\n\nDetalhes:\n"
            texto += "\n".join(
                f"- {erro}"
                for erro in resultado["detalhes_erros"]
            )

        self.caixa_resultado_memoria.delete("1.0", "end")
        self.caixa_resultado_memoria.insert("end", texto)
        self.progresso_memoria.set(
            resultado["progresso_percentual"] / 100
        )
        self.lbl_status_memoria.configure(text="Teste de RAM concluído.")
        self.btn_teste_memoria.configure(state="normal")
        self.btn_parar_memoria.configure(state="disabled")
        self.selecao_memoria.configure(state="normal")
        self.lbl_status_sistema.configure(
            text="Memória RAM - teste concluído",
            text_color="#2CC985",
        )

    def montar_aba_armazenamento(self):
        unidades = listar_unidades()
        self.opcoes_armazenamento = unidades

        scroll = ctk.CTkScrollableFrame(
            self.tab_armazenamento,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        if unidades:
            valores = [
                f"{item['dispositivo']} ({item['montagem']})"
                for item in unidades
            ]
        else:
            valores = ["Nenhuma unidade disponível"]

        frame_configuracao = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_configuracao.pack(fill="x", padx=15, pady=(12, 8))

        ctk.CTkLabel(
            frame_configuracao,
            text="Unidade:",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(10, 8), pady=10)

        self.selecao_unidade = ctk.CTkSegmentedButton(
            frame_configuracao,
            values=valores
        )
        self.selecao_unidade.set(valores[0])
        self.selecao_unidade.pack(side="left", padx=5)

        frame_tamanho = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_tamanho.pack(fill="x", padx=15, pady=8)

        ctk.CTkLabel(
            frame_tamanho,
            text="Arquivo temporário:",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(10, 8), pady=10)

        opcoes_tamanho = ["128 MB", "256 MB", "512 MB"]
        self.selecao_tamanho_disco = ctk.CTkSegmentedButton(
            frame_tamanho,
            values=opcoes_tamanho
        )
        self.selecao_tamanho_disco.set("128 MB")
        self.selecao_tamanho_disco.pack(side="left", padx=5)

        frame_controles = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_controles.pack(fill="x", padx=15, pady=8)

        self.btn_teste_disco = ctk.CTkButton(
            frame_controles,
            text="Iniciar Benchmark",
            command=self.iniciar_benchmark_armazenamento,
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            state="normal" if unidades else "disabled"
        )
        self.btn_teste_disco.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_parar_disco = ctk.CTkButton(
            frame_controles,
            text="Parar Teste",
            command=self.parar_benchmark_armazenamento,
            fg_color=CORES["vermelho"],
            hover_color="#B91C1C",
            text_color=CORES["texto"],
            height=42,
            state="disabled"
        )
        self.btn_parar_disco.pack(side="left", expand=True, padx=5, pady=8)

        self.progresso_disco = ctk.CTkProgressBar(
            scroll,
            width=700,
            progress_color=CORES["laranja"],
            fg_color=CORES["painel_3"],
        )
        self.progresso_disco.pack(padx=15, pady=(8, 4))
        self.progresso_disco.set(0)

        self.lbl_status_disco = ctk.CTkLabel(
            scroll,
            text="Aguardando início do benchmark.",
            font=ctk.CTkFont(weight="bold")
        )
        self.lbl_status_disco.pack(anchor="w", padx=20, pady=(4, 2))

        self.caixa_resultado_disco = ctk.CTkTextbox(
            scroll,
            width=700,
            height=260,
            font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.caixa_resultado_disco.pack(padx=15, pady=(5, 10))

        for unidade in unidades:
            self.caixa_resultado_disco.insert(
                "end",
                f"{unidade['dispositivo']} ({unidade['montagem']}): "
                f"{unidade['espaco_livre_mb']} MB livres\n"
            )

    def iniciar_benchmark_armazenamento(self):
        indice = self.selecao_unidade.get()
        unidade = None
        for item in self.opcoes_armazenamento:
            descricao = f"{item['dispositivo']} ({item['montagem']})"
            if descricao == indice:
                unidade = item
                break

        if unidade is None:
            return

        quantidade_mb = int(
            self.selecao_tamanho_disco.get().split()[0]
        )
        self.evento_parada_disco = threading.Event()
        self.btn_teste_disco.configure(state="disabled")
        self.btn_parar_disco.configure(state="normal")
        self.selecao_unidade.configure(state="disabled")
        self.selecao_tamanho_disco.configure(state="disabled")
        self.progresso_disco.set(0)
        self.lbl_status_disco.configure(
            text=f"Iniciando benchmark em {unidade['montagem']}..."
        )

        threading.Thread(
            target=self.executar_benchmark_armazenamento,
            args=(unidade["montagem"], quantidade_mb),
            daemon=True
        ).start()

    def parar_benchmark_armazenamento(self):
        if hasattr(self, "evento_parada_disco"):
            self.evento_parada_disco.set()
            self.lbl_status_disco.configure(
                text="Interrupção solicitada. Limpando arquivo temporário..."
            )

    def executar_benchmark_armazenamento(self, montagem, quantidade_mb):
        resultado = executar_benchmark(
            montagem,
            quantidade_mb,
            self.evento_parada_disco,
            lambda progresso, status: self.after(
                0,
                lambda p=progresso, s=status: self.atualizar_benchmark(
                    p,
                    s
                )
            )
        )

        dados_historico = {
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": "armazenamento",
            "unidade": resultado["unidade"],
            "espaco_livre_mb": resultado["espaco_livre_mb"],
            "quantidade_testada_mb": resultado["quantidade_testada_mb"],
            "gravacao_mb_por_segundo": resultado["gravacao_mb_por_segundo"],
            "leitura_mb_por_segundo": resultado["leitura_mb_por_segundo"],
            "tempo_total_segundos": resultado["duracao_segundos"],
            "finalizacao": resultado["finalizacao"],
            "resultado": resultado["estado"],
            "motivo": (
                resultado["finalizacao"]
                if resultado["estado"] != "CONCLUÍDO"
                else None
            ),
        }
        self.salvar_historico(dados_historico)
        self.after(0, lambda: self.exibir_resultado_armazenamento(resultado))

    def atualizar_benchmark(self, progresso, status):
        self.progresso_disco.set(progresso / 100)
        self.lbl_status_disco.configure(text=status)

    def exibir_resultado_armazenamento(self, resultado):
        texto = "=== BENCHMARK DE ARMAZENAMENTO ===\n"
        texto += f"Unidade: {resultado['unidade']}\n"
        texto += f"Espaço livre antes do teste: {resultado['espaco_livre_mb']} MB\n"
        texto += f"Quantidade testada: {resultado['quantidade_testada_mb']} MB\n"
        texto += f"Duração: {resultado['duracao_segundos']:.2f} segundos\n"
        texto += f"Velocidade de gravação: "
        if resultado["gravacao_mb_por_segundo"] is not None:
            texto += f"{resultado['gravacao_mb_por_segundo']:.2f} MB/s\n"
        else:
            texto += "não disponível\n"
        texto += "Velocidade de leitura: "
        if resultado["leitura_mb_por_segundo"] is not None:
            texto += f"{resultado['leitura_mb_por_segundo']:.2f} MB/s\n"
        else:
            texto += "não disponível\n"
        texto += f"Finalização: {resultado['finalizacao']}\n"
        texto += f"Resultado: {resultado['estado']}"

        self.caixa_resultado_disco.delete("1.0", "end")
        self.caixa_resultado_disco.insert("end", texto)
        self.progresso_disco.set(
            1 if resultado["estado"] == "CONCLUÍDO" else 0
        )
        self.lbl_status_disco.configure(
            text="Benchmark de armazenamento concluído."
        )
        self.btn_teste_disco.configure(state="normal")
        self.btn_parar_disco.configure(state="disabled")
        self.selecao_unidade.configure(state="normal")
        self.selecao_tamanho_disco.configure(state="normal")
        self.lbl_status_sistema.configure(
            text="Armazenamento - benchmark concluído",
            text_color="#2CC985",
        )

    def montar_aba_windows(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_windows,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        frame_acoes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_acoes.pack(fill="x", padx=15, pady=(12, 8))

        self.btn_verificar_windows = ctk.CTkButton(
            frame_acoes,
            text="Verificar Integridade do Windows",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.iniciar_verificacao_windows
        )
        self.btn_verificar_windows.pack(side="left", expand=True, padx=5, pady=8)

        administrador = executar_como_administrador()
        texto_privilegio = (
            "Execução atual: administrador"
            if administrador
            else "Execução atual: usuário comum - privilégios podem ser necessários"
        )

        self.lbl_status_windows = ctk.CTkLabel(
            scroll,
            text=f"{texto_privilegio}\nModo: sfc /verifyonly (sem reparos)",
            font=ctk.CTkFont(weight="bold")
        )
        self.lbl_status_windows.pack(anchor="w", padx=20, pady=(8, 4))

        self.caixa_resultado_windows = ctk.CTkTextbox(
            scroll,
            width=700,
            height=330,
            font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.caixa_resultado_windows.pack(padx=15, pady=(5, 10))
        self.caixa_resultado_windows.insert(
            "end",
            "O diagnóstico verifica os arquivos protegidos do Windows.\n"
            "Nenhuma alteração ou reparo é realizado automaticamente.\n"
        )

    def iniciar_verificacao_windows(self):
        self.btn_verificar_windows.configure(state="disabled")
        self.lbl_status_windows.configure(
            text="Executando sfc /verifyonly. Aguarde a conclusão..."
        )
        self.caixa_resultado_windows.delete("1.0", "end")
        self.caixa_resultado_windows.insert(
            "end",
            "Verificação em andamento...\n"
        )

        threading.Thread(
            target=self.executar_verificacao_windows,
            daemon=True
        ).start()

    def executar_verificacao_windows(self):
        resultado = executar_verificacao_sfc()
        dados_historico = {
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": "windows",
            "tempo_total_segundos": resultado["duracao_segundos"],
            "finalizacao": resultado["estado"],
            "resultado": resultado["estado"],
            "motivo": resultado["mensagem"],
            "administrador": resultado["administrador"],
            "codigo_retorno": resultado.get("codigo_retorno"),
        }
        self.salvar_historico(dados_historico)
        self.after(
            0,
            lambda: self.exibir_resultado_windows(resultado)
        )

    def exibir_resultado_windows(self, resultado):
        texto = "=== DIAGNÓSTICO DE INTEGRIDADE DO WINDOWS ===\n"
        texto += "Comando: sfc /verifyonly\n"
        texto += "Modo: somente verificação, sem reparos\n"
        texto += f"Estado: {resultado['estado']}\n"
        texto += f"Resultado: {resultado['mensagem']}\n"
        texto += f"Duração: {resultado['duracao_segundos']:.2f} segundos\n"
        texto += (
            "Privilégios: "
            + ("administrador" if resultado["administrador"] else "usuário comum")
            + "\n"
        )
        if resultado.get("codigo_retorno") is not None:
            texto += f"Código de retorno: {resultado['codigo_retorno']}\n"

        texto += "\n=== SAÍDA CAPTURADA ===\n"
        texto += resultado["saida"].strip() or "Nenhuma saída capturada."

        self.caixa_resultado_windows.delete("1.0", "end")
        self.caixa_resultado_windows.insert("end", texto)
        self.lbl_status_windows.configure(
            text=f"Diagnóstico concluído: {resultado['estado']}"
        )
        self.btn_verificar_windows.configure(state="normal")
        self.lbl_status_sistema.configure(
            text=f"Windows - {resultado['estado']}",
            text_color="#2CC985",
        )

    def montar_aba_rede(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_rede,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        frame_destino = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_destino.pack(fill="x", padx=15, pady=(12, 8))

        ctk.CTkLabel(
            frame_destino,
            text="Destino:",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(10, 8), pady=10)

        self.campo_destino_rede = ctk.CTkEntry(
            frame_destino,
            width=220,
            placeholder_text="IP ou servidor"
        )
        self.campo_destino_rede.insert(0, DESTINO_PADRAO)
        self.campo_destino_rede.pack(side="left", padx=5)

        ctk.CTkLabel(
            frame_destino,
            text="Pacotes:",
            font=ctk.CTkFont(weight="bold")
        ).pack(side="left", padx=(12, 8))

        self.selecao_pacotes_rede = ctk.CTkSegmentedButton(
            frame_destino,
            values=["10", "20", "50"]
        )
        self.selecao_pacotes_rede.set("10")
        self.selecao_pacotes_rede.pack(side="left", padx=5)

        frame_controles = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_controles.pack(fill="x", padx=15, pady=8)

        self.btn_teste_rede = ctk.CTkButton(
            frame_controles,
            text="Iniciar Teste de Rede",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.iniciar_teste_rede
        )
        self.btn_teste_rede.pack(side="left", expand=True, padx=5, pady=8)

        self.btn_parar_rede = ctk.CTkButton(
            frame_controles,
            text="Parar Teste",
            command=self.parar_teste_rede,
            fg_color=CORES["vermelho"],
            hover_color="#B91C1C",
            text_color=CORES["texto"],
            height=42,
            state="disabled"
        )
        self.btn_parar_rede.pack(side="left", expand=True, padx=5, pady=8)

        self.lbl_status_rede = ctk.CTkLabel(
            scroll,
            text="Aguardando início do teste de rede.",
            font=ctk.CTkFont(weight="bold")
        )
        self.lbl_status_rede.pack(anchor="w", padx=20, pady=(8, 4))

        self.caixa_resultado_rede = ctk.CTkTextbox(
            scroll,
            width=700,
            height=330,
            font=ctk.CTkFont(family="Consolas", size=13)
        )
        self.caixa_resultado_rede.pack(padx=15, pady=(5, 10))

    def iniciar_teste_rede(self):
        destino = self.campo_destino_rede.get().strip()
        if not destino:
            self.lbl_status_rede.configure(
                text="Informe um endereço ou servidor válido."
            )
            return

        quantidade_pacotes = int(self.selecao_pacotes_rede.get())
        self.evento_parada_rede = threading.Event()
        self.btn_teste_rede.configure(state="disabled")
        self.btn_parar_rede.configure(state="normal")
        self.campo_destino_rede.configure(state="disabled")
        self.selecao_pacotes_rede.configure(state="disabled")
        self.caixa_resultado_rede.delete("1.0", "end")
        self.lbl_status_rede.configure(
            text=f"Testando conexão com {destino}..."
        )

        threading.Thread(
            target=self.executar_teste_rede,
            args=(destino, quantidade_pacotes),
            daemon=True
        ).start()

    def parar_teste_rede(self):
        if hasattr(self, "evento_parada_rede"):
            self.evento_parada_rede.set()
            self.lbl_status_rede.configure(
                text="Interrupção solicitada. Encerrando o teste de rede..."
            )

    def executar_teste_rede(self, destino, quantidade_pacotes):
        resultado = executar_ping(
            destino,
            quantidade_pacotes=quantidade_pacotes,
            timeout_segundos=5,
            evento_parada=self.evento_parada_rede,
        )
        dados_historico = {
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": "rede",
            "tempo_total_segundos": resultado["duracao_segundos"],
            "destino": resultado["destino"],
            "quantidade_enviada": resultado["quantidade_enviada"],
            "quantidade_recebida": resultado["quantidade_recebida"],
            "percentual_perda": resultado["percentual_perda"],
            "tempo_medio_ms": resultado["tempo_medio_ms"],
            "tempo_menor_ms": resultado["tempo_menor_ms"],
            "tempo_maior_ms": resultado["tempo_maior_ms"],
            "jitter_ms": resultado["jitter_ms"],
            "finalizacao": resultado["finalizacao"],
            "resultado": resultado["estado"],
            "motivo": (
                "ICMP pode estar bloqueado pelo servidor ou pela rede."
                if resultado["destino_bloqueia_icmp"]
                else None
            ),
        }
        self.salvar_historico(dados_historico)
        self.after(0, lambda: self.exibir_resultado_rede(resultado))

    def exibir_resultado_rede(self, resultado):
        texto = "=== TESTE DE CONECTIVIDADE DE REDE ===\n"
        texto += f"Destino: {resultado['destino']}\n"
        texto += f"Pacotes enviados: {resultado['quantidade_enviada']}\n"
        texto += f"Pacotes recebidos: {resultado['quantidade_recebida']}\n"
        texto += f"Perda de pacotes: {resultado['percentual_perda']:.1f}%\n"

        if resultado["tempo_medio_ms"] is not None:
            texto += f"Tempo médio: {resultado['tempo_medio_ms']:.2f} ms\n"
            texto += f"Tempo mínimo: {resultado['tempo_menor_ms']:.2f} ms\n"
            texto += f"Tempo máximo: {resultado['tempo_maior_ms']:.2f} ms\n"
            texto += f"Variação de latência (jitter): {resultado['jitter_ms']:.2f} ms\n"
        else:
            texto += "Tempo médio, mínimo e máximo: não disponíveis\n"
            texto += "Jitter: não disponível\n"

        texto += f"Duração: {resultado['duracao_segundos']:.2f} segundos\n"
        texto += f"Finalização: {resultado['finalizacao']}\n"
        texto += f"Estado: {resultado['estado']}\n"

        if resultado["destino_bloqueia_icmp"]:
            texto += "\nAviso: o servidor pode bloquear respostas ICMP. "
            texto += "A ausência de respostas não prova indisponibilidade completa.\n"

        texto += "\n=== SAÍDA DO PING ===\n"
        texto += resultado["saida"].strip() or "Nenhuma saída capturada."

        self.caixa_resultado_rede.delete("1.0", "end")
        self.caixa_resultado_rede.insert("end", texto)
        self.lbl_status_rede.configure(
            text=f"Teste de rede concluído: {resultado['estado']}"
        )
        self.btn_teste_rede.configure(state="normal")
        self.btn_parar_rede.configure(state="disabled")
        self.campo_destino_rede.configure(state="normal")
        self.selecao_pacotes_rede.configure(state="normal")
        self.lbl_status_sistema.configure(
            text=f"Rede - {resultado['estado']}",
            text_color="#2CC985",
        )

    def montar_aba_relatorio_geral(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_relatorio_geral,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        frame_acoes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_acoes.pack(fill="x", padx=15, pady=(12, 8))

        self.btn_atualizar_relatorio_geral = ctk.CTkButton(
            frame_acoes,
            text="Atualizar Relatório Geral",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.atualizar_relatorio_geral,
        )
        self.btn_atualizar_relatorio_geral.pack(
            side="left",
            expand=True,
            padx=5,
            pady=8,
        )

        self.lbl_status_relatorio_geral = ctk.CTkLabel(
            scroll,
            text="Nenhum relatório consolidado nesta sessão.",
            font=ctk.CTkFont(weight="bold"),
        )
        self.lbl_status_relatorio_geral.pack(
            anchor="w",
            padx=20,
            pady=(8, 4),
        )

        self.frame_resumo_geral = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        self.frame_resumo_geral.pack(fill="x", padx=15, pady=5)

        self.labels_resumo_geral = {}
        textos_resumo = (
            ("executados", "Executados"),
            ("aprovados", "Aprovados"),
            ("alertas", "Alertas"),
            ("reprovados", "Reprovados"),
            ("nao_executados", "Não executados"),
        )
        for chave, texto in textos_resumo:
            frame = ctk.CTkFrame(self.frame_resumo_geral)
            frame.pack(side="left", expand=True, padx=4, pady=8)
            ctk.CTkLabel(
                frame,
                text=texto,
                font=ctk.CTkFont(size=12),
            ).pack(pady=(5, 2))
            label = ctk.CTkLabel(
                frame,
                text="0",
                font=ctk.CTkFont(size=18, weight="bold"),
            )
            label.pack(pady=(2, 5))
            self.labels_resumo_geral[chave] = label

        frame_teste = ctk.CTkFrame(self.tab_relatorio_geral)
        frame_teste.pack(fill="x", padx=15, pady=5)

        ctk.CTkLabel(
            frame_teste,
            text="Detalhar módulo:",
            font=ctk.CTkFont(weight="bold"),
        ).pack(side="left", padx=(10, 8))

        self.selecao_detalhe_geral = ctk.CTkSegmentedButton(
            frame_teste,
            values=["Todos"],
        )
        self.selecao_detalhe_geral.set("Todos")
        self.selecao_detalhe_geral.pack(side="left", padx=5)
        self.selecao_detalhe_geral.configure(
            command=self.exibir_detalhe_relatorio_geral
        )

        self.caixa_resultado_relatorio_geral = ctk.CTkTextbox(
            scroll,
            width=700,
            height=260,
            font=ctk.CTkFont(family="Consolas", size=12),
        )
        self.caixa_resultado_relatorio_geral.pack(
            padx=15,
            pady=(5, 10),
        )
        self.consolidado_geral = None
        self.atualizar_relatorio_geral()

    def atualizar_relatorio_geral(self):
        consolidado = gerar_consolidado(self.arquivo_historico)
        self.consolidado_geral = consolidado
        contagem = consolidado["contagem"]

        for chave, label in self.labels_resumo_geral.items():
            label.configure(text=str(contagem[chave]))

        situacoes = consolidado["situacoes"]
        modulos_com_estado = [
            f"{MODULOS_SUPORTADOS.get(tipo, tipo)}: {estado}"
            for tipo, estado in situacoes.items()
        ]

        opcoes = ["Todos"] + [
            MODULOS_SUPORTADOS.get(tipo, tipo)
            for tipo in situacoes
        ]
        self.selecao_detalhe_geral.configure(values=opcoes)
        self.selecao_detalhe_geral.set("Todos")

        texto = "=== RELATÓRIO GERAL DO EQUIPAMENTO ===\n"
        identificacao = consolidado["identificacao"]
        texto += f"Nome do computador: {identificacao['nome_computador']}\n"
        texto += f"Fabricante: {identificacao['fabricante']}\n"
        texto += f"Modelo: {identificacao['modelo']}\n"
        texto += f"Sistema: {identificacao['sistema_operacional']}\n"
        texto += f"Arquitetura: {identificacao['arquitetura']}\n"
        texto += f"Processador: {identificacao['processador']}\n"
        texto += f"Placa-mãe: {identificacao['placa_mae']}\n"
        texto += f"Memória RAM: {identificacao['memoria_ram']}\n"
        texto += f"Placa de vídeo: {identificacao['placa_video']}\n"
        texto += f"Data e hora: {identificacao['data_hora']}\n\n"
        texto += "=== SITUAÇÃO DOS MÓDULOS ===\n"
        texto += "\n".join(modulos_com_estado)
        texto += f"\n\nResultado geral: {consolidado['resultado_geral']}"

        if consolidado["problemas"]:
            texto += "\n\nPrincipais problemas:\n"
            texto += "\n".join(
                f"- {problema}"
                for problema in consolidado["problemas"]
            )
        else:
            texto += "\n\nPrincipais problemas: nenhum identificado."

        self.caixa_resultado_relatorio_geral.delete("1.0", "end")
        self.caixa_resultado_relatorio_geral.insert("end", texto)
        self.lbl_status_relatorio_geral.configure(
            text=f"Resultado geral: {consolidado['resultado_geral']}"
        )

    def exibir_detalhe_relatorio_geral(self, nome_modulo):
        if not self.consolidado_geral:
            return
        tipo_selecionado = None
        for tipo, nome in MODULOS_SUPORTADOS.items():
            if nome == nome_modulo:
                tipo_selecionado = tipo
                break

        if nome_modulo == "Todos" or tipo_selecionado is None:
            self.atualizar_relatorio_geral()
            return

        registro = self.consolidado_geral["registros"].get(tipo_selecionado)
        if tipo_selecionado in ("cpu", "gpu") and "ambos" in (
            self.consolidado_geral["registros"]
        ):
            registro = self.consolidado_geral["registros"]["ambos"]

        if not registro:
            texto = (
                f"=== {nome_modulo} ===\n"
                "Estado: NÃO EXECUTADO\n"
                "Nenhum registro deste módulo foi encontrado."
            )
        else:
            texto = f"=== {nome_modulo} ===\n"
            texto += f"Estado: {normalizar_estado(registro)}\n"
            texto += "\n".join(
                f"{chave}: {valor}"
                for chave, valor in registro.items()
            )

        self.caixa_resultado_relatorio_geral.delete("1.0", "end")
        self.caixa_resultado_relatorio_geral.insert("end", texto)

    def montar_aba_compatibilidade(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_compatibilidade,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        frame_acoes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_acoes.pack(fill="x", padx=15, pady=(12, 8))

        self.btn_atualizar_compatibilidade = ctk.CTkButton(
            frame_acoes,
            text="Atualizar Compatibilidade",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.atualizar_compatibilidade,
        )
        self.btn_atualizar_compatibilidade.pack(
            side="left",
            expand=True,
            padx=5,
            pady=8,
        )

        self.lbl_status_compatibilidade = ctk.CTkLabel(
            scroll,
            text="Aguardando análise de compatibilidade.",
            font=ctk.CTkFont(weight="bold"),
        )
        self.lbl_status_compatibilidade.pack(
            anchor="w",
            padx=20,
            pady=(8, 4),
        )

        self.caixa_resultado_compatibilidade = ctk.CTkTextbox(
            scroll,
            width=700,
            height=330,
            font=ctk.CTkFont(family="Consolas", size=13),
        )
        self.caixa_resultado_compatibilidade.pack(
            padx=15,
            pady=(5, 10),
        )
        self.atualizar_compatibilidade()

    def atualizar_compatibilidade(self):
        diagnostico = gerar_diagnostico_compatibilidade()
        windows = diagnostico["windows"]
        ferramentas = diagnostico["ferramentas"]

        texto = "=== COMPATIBILIDADE E PERMISSÕES ===\n"
        texto += f"Sistema: {windows['nome']}\n"
        texto += f"Versão: {windows['versao']} | Build: {windows['build']}\n"
        texto += f"Compatibilidade: {windows['motivo']}\n"
        texto += (
            "Sessão atual: "
            + ("administrador" if diagnostico["administrador"] else "usuário comum")
            + "\n\n"
        )

        texto += "=== FERRAMENTAS ===\n"
        nomes = {
            "sfc": "SFC",
            "ping": "Ping",
            "smartctl": "SMARTCTL",
            "powercfg": "PowerCfg",
            "nvidia-smi": "NVIDIA-SMI",
            "rocm-smi": "ROCM-SMI",
        }
        for chave, nome in nomes.items():
            estado = "disponível" if ferramentas[chave] else "não disponível"
            texto += f"{nome}: {estado}\n"

        if diagnostico["faltantes"]:
            texto += "\nRecursos ausentes:\n"
            texto += "\n".join(
                f"- {nome}"
                for nome in diagnostico["faltantes"]
            )
        else:
            texto += "\nNenhuma ferramenta obrigatória ausente detectada.\n"

        texto += "\n=== PRIVALEGIOS POR MÓDULO ===\n"
        for modulo in diagnostico["modulos"]:
            texto += (
                f"\n{modulo['nome']}:\n"
                f"  Privilégio: {modulo['privilegios']}\n"
                f"  Restrição: {modulo['restricao']}\n"
            )

        texto += (
            "\nOs módulos sem privilégio elevado continuam disponíveis "
            "mesmo quando outro diagnóstico exigir administrador."
        )

        self.caixa_resultado_compatibilidade.delete("1.0", "end")
        self.caixa_resultado_compatibilidade.insert("end", texto)
        self.lbl_status_compatibilidade.configure(
            text=(
                "Compatibilidade analisada"
                if windows["compativel"]
                else "Compatibilidade limitada"
            )
        )
        registrar_log(
            (
                f"Compatibilidade: {windows['nome']} build {windows['build']}; "
                f"administrador={diagnostico['administrador']}; "
                f"faltantes={','.join(diagnostico['faltantes'])}"
            ),
            "compatibilidade",
        )

    def montar_aba_relatorio(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_relatorio,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        pasta_relatorios = str(self.pasta_relatorios_portatil)
        os.makedirs(pasta_relatorios, exist_ok=True)
        self.pasta_relatorios = pasta_relatorios

        frame_titulo = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_titulo.pack(fill="x", padx=15, pady=(12, 8))

        ctk.CTkLabel(
            frame_titulo,
            text="Título do laudo:",
            font=ctk.CTkFont(weight="bold"),
        ).pack(side="left", padx=(10, 8), pady=10)

        self.campo_titulo_relatorio = ctk.CTkEntry(
            frame_titulo,
            width=330,
            placeholder_text="Laudo Técnico",
        )
        self.campo_titulo_relatorio.insert(0, "Laudo Técnico de Hardware")
        self.campo_titulo_relatorio.pack(side="left", padx=5)

        frame_acoes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_acoes.pack(fill="x", padx=15, pady=8)

        self.btn_gerar_relatorio = ctk.CTkButton(
            frame_acoes,
            text="Gerar Laudo Completo em PDF",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=44,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.iniciar_geracao_relatorio,
        )
        self.btn_gerar_relatorio.pack(side="left", expand=True, padx=5, pady=8)

        self.lbl_status_relatorio = ctk.CTkLabel(
            scroll,
            text="Nenhum relatório gerado nesta sessão.",
            font=ctk.CTkFont(weight="bold"),
        )
        self.lbl_status_relatorio.pack(anchor="w", padx=20, pady=(8, 4))

        self.caixa_resultado_relatorio = ctk.CTkTextbox(
            scroll,
            width=700,
            height=330,
            font=ctk.CTkFont(family="Consolas", size=13),
        )
        self.caixa_resultado_relatorio.pack(padx=15, pady=(5, 10))
        self.caixa_resultado_relatorio.insert(
            "end",
            "O relatório consolidará o hardware identificado e os resultados "
            "presentes no histórico atual.\n"
        )

    def iniciar_geracao_relatorio(self):
        titulo = self.campo_titulo_relatorio.get().strip()
        if not titulo:
            titulo = "Laudo Técnico de Hardware"

        nome_seguro = re.sub(r'[<>:"/\\\\|?*]', "_", titulo)
        nome_arquivo = (
            f"{datetime.now():%Y%m%d_%H%M%S}_{nome_seguro}.pdf"
        )
        caminho_pdf = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("Documento PDF", "*.pdf")],
            initialdir=self.pasta_relatorios,
            initialfile=nome_arquivo,
            title="Salvar laudo técnico completo",
        )
        if not caminho_pdf:
            return

        pasta_destino = os.path.dirname(caminho_pdf)
        if not verificar_espaco_para_relatorio(pasta_destino, mb_minimos=10):
            registrar_log(
                "Espaço insuficiente para gerar relatório.",
                "relatorios",
            )
            self.lbl_status_relatorio.configure(
                text="Espaço insuficiente no destino para gerar o PDF."
            )
            self.btn_gerar_relatorio.configure(state="normal")
            self.campo_titulo_relatorio.configure(state="normal")
            return

        self.btn_gerar_relatorio.configure(state="disabled")
        self.campo_titulo_relatorio.configure(state="disabled")
        self.lbl_status_relatorio.configure(
            text="Coletando dados e gerando relatório..."
        )
        self.lbl_status_sistema.configure(
            text="Relatório técnico - geração em andamento",
            text_color="#F39C12",
        )

        threading.Thread(
            target=self.executar_geracao_relatorio,
            args=(caminho_pdf, titulo),
            daemon=True,
        ).start()

    def executar_geracao_relatorio(self, caminho_pdf, titulo):
        try:
            gerar_laudo_completo(
                caminho_pdf,
                self.arquivo_historico,
                cabecalho="Laudo Técnico Completo",
            )
            registrar_log(
                f"Relatório gerado: {caminho_pdf}",
                "relatorios",
            )
            texto = (
                "Relatório técnico gerado com sucesso.\n"
                f"Arquivo: {caminho_pdf}\n"
            )
            erro = None
        except Exception as excecao:
            registrar_log(
                f"Falha ao gerar relatório: {excecao}",
                "relatorios",
            )
            texto = f"Falha ao gerar o relatório técnico: {excecao}"
            erro = excecao

        self.after(
            0,
            lambda: self.exibir_resultado_relatorio(texto, caminho_pdf, erro),
        )

    def exibir_resultado_relatorio(self, texto, caminho_pdf, erro):
        self.caixa_resultado_relatorio.delete("1.0", "end")
        self.caixa_resultado_relatorio.insert("end", texto)
        self.btn_gerar_relatorio.configure(state="normal")
        self.campo_titulo_relatorio.configure(state="normal")

        if erro is None:
            self.lbl_status_relatorio.configure(
                text="Relatório técnico concluído."
            )
            self.lbl_status_sistema.configure(
                text="Relatório técnico - concluído",
                text_color="#2CC985",
            )
            if os.name == "nt":
                try:
                    os.startfile(caminho_pdf)
                except OSError:
                    pass
        else:
            self.lbl_status_relatorio.configure(
                text="Falha ao gerar o relatório técnico."
            )
            self.lbl_status_sistema.configure(
                text="Relatório técnico - falha",
                text_color="#E74C3C",
            )

    def montar_aba_bateria(self):
        scroll = ctk.CTkScrollableFrame(
            self.tab_bateria,
            fg_color=CORES["painel"],
            corner_radius=10,
        )
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        frame_limites = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_limites.pack(fill="x", padx=15, pady=(12, 8))

        ctk.CTkLabel(
            frame_limites,
            text="Limites de desgaste:",
            font=ctk.CTkFont(weight="bold"),
        ).pack(side="left", padx=(10, 8), pady=10)

        ctk.CTkLabel(frame_limites, text="ATENÇÃO").pack(side="left")
        self.campo_bateria_atencao = ctk.CTkEntry(
            frame_limites,
            width=55,
            justify="center",
        )
        self.campo_bateria_atencao.insert(0, "20")
        self.campo_bateria_atencao.pack(side="left", padx=(5, 10))

        ctk.CTkLabel(frame_limites, text="CRÍTICA").pack(side="left")
        self.campo_bateria_critica = ctk.CTkEntry(
            frame_limites,
            width=55,
            justify="center",
        )
        self.campo_bateria_critica.insert(0, "40")
        self.campo_bateria_critica.pack(side="left", padx=(5, 10))

        ctk.CTkLabel(
            frame_limites,
            text="%",
            text_color="#F39C12",
        ).pack(side="left")

        frame_acoes = ctk.CTkFrame(
            scroll,
            fg_color=CORES["painel_2"],
            border_width=1,
            border_color=CORES["borda"],
        )
        frame_acoes.pack(fill="x", padx=15, pady=8)

        self.btn_diagnostico_bateria = ctk.CTkButton(
            frame_acoes,
            text="Diagnosticar Bateria",
            fg_color=CORES["laranja"],
            hover_color=CORES["laranja_hover"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.iniciar_diagnostico_bateria,
        )
        self.btn_diagnostico_bateria.pack(
            side="left",
            expand=True,
            padx=5,
            pady=8,
        )

        self.btn_salvar_bateria = ctk.CTkButton(
            frame_acoes,
            text="Salvar Relatório Individual",
            command=self.salvar_relatorio_bateria,
            fg_color=CORES["painel_3"],
            hover_color=CORES["borda"],
            text_color=CORES["texto"],
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            state="disabled",
        )
        self.btn_salvar_bateria.pack(
            side="left",
            expand=True,
            padx=5,
            pady=8,
        )

        self.lbl_status_bateria = ctk.CTkLabel(
            scroll,
            text="Aguardando diagnóstico da bateria.",
            font=ctk.CTkFont(weight="bold"),
        )
        self.lbl_status_bateria.pack(anchor="w", padx=20, pady=(8, 4))

        self.caixa_resultado_bateria = ctk.CTkTextbox(
            scroll,
            width=700,
            height=330,
            font=ctk.CTkFont(family="Consolas", size=13),
        )
        self.caixa_resultado_bateria.pack(padx=15, pady=(5, 10))
        self.caixa_resultado_bateria.insert(
            "end",
            "Não serão realizados ciclos artificiais de descarga.\n"
            "Dados não disponíveis não serão classificados como defeito.\n",
        )

        self.resultado_bateria = None

    def iniciar_diagnostico_bateria(self):
        try:
            limite_atencao = float(
                self.campo_bateria_atencao.get().strip()
            )
            limite_critico = float(
                self.campo_bateria_critica.get().strip()
            )
            if not 0 <= limite_atencao < limite_critico <= 100:
                raise ValueError
        except ValueError:
            self.lbl_status_bateria.configure(
                text="Limites inválidos. Use valores entre 0 e 100."
            )
            return

        self.btn_diagnostico_bateria.configure(state="disabled")
        self.btn_salvar_bateria.configure(state="disabled")
        self.campo_bateria_atencao.configure(state="disabled")
        self.campo_bateria_critica.configure(state="disabled")
        self.lbl_status_bateria.configure(
            text="Identificando bateria e lendo informações disponíveis..."
        )
        self.caixa_resultado_bateria.delete("1.0", "end")

        threading.Thread(
            target=self.executar_diagnostico_bateria,
            args=(limite_atencao, limite_critico),
            daemon=True,
        ).start()

    def executar_diagnostico_bateria(self, limite_atencao, limite_critico):
        resultado = diagnosticar_bateria(
            limite_atencao=limite_atencao,
            limite_critico=limite_critico,
        )
        dados_historico = {
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": "bateria",
            "tempo_total_segundos": resultado["duracao_segundos"],
            "fabricante": resultado["fabricante"],
            "modelo": resultado["modelo"],
            "capacidade_original_mwh": resultado["capacidade_original_mwh"],
            "capacidade_atual_mwh": resultado["capacidade_atual_mwh"],
            "nivel_percentual": resultado["nivel_percentual"],
            "tensao_mv": resultado["tensao_mv"],
            "ciclos": resultado["ciclos"],
            "saude_percentual": resultado["saude_percentual"],
            "desgaste_percentual": resultado["desgaste_percentual"],
            "estado_carregamento": resultado["estado_carregamento"],
            "conectada": resultado["conectada"],
            "finalizacao": "concluído",
            "resultado": resultado["estado"],
            "motivo": resultado["motivo"],
        }
        self.salvar_historico(dados_historico)
        self.after(
            0,
            lambda: self.exibir_resultado_bateria(resultado),
        )

    def exibir_resultado_bateria(self, resultado):
        self.resultado_bateria = resultado
        texto = "=== DIAGNÓSTICO DE BATERIA ===\n"
        texto += f"Fabricante: {resultado['fabricante']}\n"
        texto += f"Modelo: {resultado['modelo']}\n"
        texto += (
            "Presença: "
            f"{'identificada' if resultado['presente'] else 'não identificada'}\n"
        )
        texto += (
            "Capacidade original: "
            f"{resultado['capacidade_original_mwh']} mWh\n"
            if resultado["capacidade_original_mwh"] is not None
            else "Capacidade original: não disponível\n"
        )
        texto += (
            "Capacidade atual: "
            f"{resultado['capacidade_atual_mwh']} mWh\n"
            if resultado["capacidade_atual_mwh"] is None
            else "Capacidade atual: "
            f"{resultado['capacidade_atual_mwh']} mWh\n"
        )
        texto += (
            "Carga atual: "
            f"{resultado['nivel_percentual']}%\n"
            if resultado["nivel_percentual"] is not None
            else "Carga atual: não disponível\n"
        )
        texto += (
            "Tensão: "
            f"{resultado['tensao_mv'] / 1000:.2f} V\n"
            if resultado["tensao_mv"] is not None
            else "Tensão: não disponível\n"
        )
        texto += f"Estado: {resultado['estado_carregamento']}\n"
        texto += (
            "Ciclos: "
            f"{resultado['ciclos']}\n"
            if resultado["ciclos"] is not None
            else "Ciclos: não disponíveis\n"
        )
        texto += (
            "Saúde estimada: "
            f"{resultado['saude_percentual']:.1f}%\n"
            if resultado["saude_percentual"] is not None
            else "Saúde estimada: não disponível\n"
        )
        texto += (
            "Desgaste estimado: "
            f"{resultado['desgaste_percentual']:.1f}%\n"
            if resultado["desgaste_percentual"] is not None
            else "Desgaste estimado: não disponível\n"
        )
        texto += f"Classificação: {resultado['estado']}\n"
        texto += f"Observação: {resultado['motivo']}\n"
        if resultado["erro"]:
            texto += f"Aviso técnico: {resultado['erro']}\n"
        texto += (
            "\nO diagnóstico não executa descarregamento artificial "
            "nem altera a carga da bateria."
        )

        self.caixa_resultado_bateria.delete("1.0", "end")
        self.caixa_resultado_bateria.insert("end", texto)
        self.lbl_status_bateria.configure(
            text=f"Diagnóstico concluído: {resultado['estado']}"
        )
        self.btn_diagnostico_bateria.configure(state="normal")
        self.btn_salvar_bateria.configure(state="normal")
        self.campo_bateria_atencao.configure(state="normal")
        self.campo_bateria_critica.configure(state="normal")
        self.lbl_status_sistema.configure(
            text=f"Bateria - {resultado['estado']}",
            text_color=(
                "#E74C3C"
                if resultado["estado"] == "CRÍTICA"
                else "#F39C12"
                if resultado["estado"] == "ATENÇÃO"
                else "#2CC985"
            ),
        )

    def salvar_relatorio_bateria(self):
        if not self.resultado_bateria:
            return

        caminho = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[
                ("Texto", "*.txt"),
                ("Todos os arquivos", "*.*"),
            ],
            initialdir=os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "relatorios",
            ),
            initialfile=(
                f"bateria_{datetime.now():%Y%m%d_%H%M%S}.txt"
            ),
            title="Salvar relatório individual da bateria",
        )
        if not caminho:
            return

        resultado = self.resultado_bateria
        texto = self.caixa_resultado_bateria.get("1.0", "end")
        try:
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write(texto)
            self.lbl_status_bateria.configure(
                text=f"Relatório salvo em {caminho}"
            )
        except OSError as erro:
            self.lbl_status_bateria.configure(
                text=f"Falha ao salvar relatório: {erro}"
            )

    def executar_teste_gpu(self, duracao, evento_parada):
        resultado = executar_carga_gpu(duracao, evento_parada)
        compatibilidade = ", ".join(resultado["compatibilidade"])
        mensagem = resultado["mensagem"]
        if resultado["estado"] == "NAO_SUPORTADO":
            mensagem = f"GPU: NÃO SUPORTADO - {mensagem}"

        dados_gpu = ler_dados_gpu()
        memoria_usada = dados_gpu["memoria_usada_mb"]
        memoria_total = dados_gpu["memoria_total_mb"]

        if memoria_usada is not None and memoria_total is not None:
            mensagem += (
                f"\nGPU: memória registrada {memoria_usada:.0f} MB "
                f"de {memoria_total:.0f} MB"
            )

        mensagem += f"\nGPU: compatibilidade detectada: {compatibilidade}"
        return mensagem

    def executar_teste(self, tipo, duracao):
        inicio = time.monotonic()
        cpu_resultado = ""
        gpu_resultado = ""
        componentes_testados = []
        processos = []
        evento_parada = self.evento_parada
        resultado_gpu = []
        amostras_gpu = []
        amostras_frequencia_cpu = []
        erro_execucao = ""
        amostras_cpu = []
        leituras_temperatura = []
        tempo_total = 0.0
        concluido_normalmente = False

        if tipo in ("cpu", "ambos"):
            componentes_testados.append("CPU")
            quantidade = psutil.cpu_count(logical=True) or 1
            for _ in range(quantidade):
                try:
                    processo = multiprocessing.Process(
                        target=executar_carga_processador,
                        args=(evento_parada,),
                        daemon=True
                    )
                    processo.start()
                    processos.append(processo)
                except Exception as erro:
                    erro_execucao = (
                        f"Falha ao iniciar processo de carga da CPU: {erro}"
                    )
                    self.motivo_interrupcao = erro_execucao
                    evento_parada.set()
                    break

        self.processos_teste = processos

        gpu_thread = None
        if tipo in ("gpu", "ambos"):
            componentes_testados.append("GPU")
            gpu_thread = threading.Thread(
                target=lambda: resultado_gpu.append(
                    self.executar_teste_gpu(duracao, evento_parada)
                ),
                daemon=True
            )
            gpu_thread.start()

        while (
            time.monotonic() - inicio < duracao
            and not evento_parada.is_set()
        ):
            amostras_cpu.append(psutil.cpu_percent(interval=1))
            frequencia_cpu = ler_frequencia_cpu()
            if frequencia_cpu is not None:
                amostras_frequencia_cpu.append(frequencia_cpu)
            dados_gpu = ler_dados_gpu()
            if dados_gpu["uso_percentual"] is not None:
                amostras_gpu.append(dados_gpu["uso_percentual"])
            temperaturas = ler_temperatura_hardware()
            leituras_temperatura.extend(temperaturas)
            temperaturas_numericas = []
            for leitura in temperaturas:
                valores = re.findall(r"[-+]?\d+(?:\.\d+)?", leitura)
                if valores:
                    temperaturas_numericas.append(float(valores[-1]))

            if temperaturas_numericas:
                temperatura_atual = max(temperaturas_numericas)
                self.temperaturas_maximas.append(temperatura_atual)
                if temperatura_atual >= 90:
                    self.motivo_interrupcao = (
                        f"Temperatura de segurança excedida: {temperatura_atual:.1f} °C "
                        "(limite: 90 °C)."
                    )
                    evento_parada.set()
            tempo_restante = max(
                0,
                int(duracao - (time.monotonic() - inicio))
            )
            minutos = tempo_restante // 60
            segundos = tempo_restante % 60
            self.after(
                0,
                lambda m=minutos, s=segundos: self.lbl_status_teste.configure(
                    text=f"Teste em execução: {m:02d}:{s:02d} restantes"
                )
            )

        tempo_total = time.monotonic() - inicio
        concluido_normalmente = (
            tempo_total >= duracao
            and not evento_parada.is_set()
            and not self.motivo_interrupcao
            and not erro_execucao
        )

        if tipo in ("cpu", "ambos"):
            uso_medio = sum(amostras_cpu) / len(amostras_cpu) if amostras_cpu else 0
            uso_maximo = max(amostras_cpu) if amostras_cpu else 0
            if not concluido_normalmente:
                cpu_resultado = (
                    "CPU: INTERRUPPIDO - teste encerrado antes da duração configurada\n"
                    f"CPU: uso médio {uso_medio:.1f}% | uso máximo {uso_maximo:.1f}%"
                )
            else:
                cpu_resultado = (
                    f"CPU: OK - teste concluído\n"
                    f"CPU: uso médio {uso_medio:.1f}% | uso máximo {uso_maximo:.1f}%"
                )

        if gpu_thread is not None:
            gpu_thread.join()
            gpu_resultado = resultado_gpu[0] if resultado_gpu else (
                "GPU: POSSÍVEL FALHA - o teste não retornou um resultado"
            )

        evento_parada.set()
        for processo in processos:
            processo.join(timeout=3)
            if processo.is_alive():
                processo.terminate()
                processo.join(timeout=3)

        secoes = []
        if cpu_resultado:
            secoes.append(cpu_resultado)
        if gpu_resultado:
            secoes.append(gpu_resultado)

        uso_cpu_maximo = max(amostras_cpu) if amostras_cpu else 0
        uso_gpu_maximo = max(amostras_gpu) if amostras_gpu else None
        frequencia_cpu_maxima = (
            max(amostras_frequencia_cpu)
            if amostras_frequencia_cpu
            else None
        )
        temperatura_maxima = (
            max(self.temperaturas_maximas)
            if self.temperaturas_maximas
            else None
        )

        texto = "=== RELATÓRIO SIMPLIFICADO ===\n"
        texto += f"Duração configurada: {duracao // 60} minutos\n"
        texto += f"Tempo total de execução: {tempo_total:.1f} segundos\n"
        if concluido_normalmente:
            texto += "Finalização: concluído normalmente\n"
        else:
            texto += "Finalização: interrompido\n"
        texto += f"Componentes testados: {' e '.join(componentes_testados)}\n"
        texto += f"Pico de uso da CPU: {uso_cpu_maximo:.1f}%\n"
        if frequencia_cpu_maxima is not None:
            texto += f"Frequência máxima registrada da CPU: {frequencia_cpu_maxima:.0f} MHz\n"
        else:
            texto += "Frequência da CPU: não disponível\n"
        if uso_gpu_maximo is not None:
            texto += f"Pico de uso da GPU: {uso_gpu_maximo:.1f}%\n"
        else:
            texto += "Pico de uso da GPU: não disponível\n"
        texto += "\n".join(secoes)

        if temperatura_maxima is not None:
            texto += f"\nTemperatura máxima monitorada: {temperatura_maxima:.1f} °C"
        else:
            texto += "\nTemperaturas: não disponíveis; nenhum sensor acessível foi detectado."

        if self.motivo_interrupcao:
            texto += f"\nAviso: {self.motivo_interrupcao}"

        if (
            temperatura_maxima is not None
            and temperatura_maxima > 90
        ):
            resultado = "ALERTA TÉRMICO"
        elif (
            not concluido_normalmente
            or "POSSÍVEL FALHA" in texto
            or "INTERRUPPIDO" in texto
        ):
            resultado = "TESTE INTERROMPIDO"
        elif (
            "NÃO SUPORTADO" in texto
            or "INDETERMINADA" in texto
        ):
            resultado = "TESTE NÃO SUPORTADO"
        elif temperatura_maxima is not None and temperatura_maxima < 85:
            resultado = "ESTÁVEL (Aprovado)"
        elif temperatura_maxima is None:
            resultado = "ATENÇÃO"
        else:
            resultado = "ALERTA TÉRMICO"

        texto += f"\n\nResultado automático: {resultado}"

        dados_historico = {
            "data_hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": tipo,
            "duracao_configurada_segundos": duracao,
            "tempo_total_segundos": round(tempo_total, 1),
            "finalizacao": "normal" if concluido_normalmente else "interrompido",
            "pico_cpu_percentual": round(uso_cpu_maximo, 1),
            "frequencia_cpu_maxima_mhz": (
                round(frequencia_cpu_maxima, 0)
                if frequencia_cpu_maxima is not None
                else None
            ),
            "pico_gpu_percentual": (
                round(uso_gpu_maximo, 1)
                if uso_gpu_maximo is not None
                else None
            ),
            "temperatura_maxima_celsius": (
                round(temperatura_maxima, 1)
                if temperatura_maxima is not None
                else None
            ),
            "resultado": resultado,
            "motivo": self.motivo_interrupcao or None
        }
        self.salvar_historico(dados_historico)

        self.after(0, lambda: self.exibir_resultado_teste(texto))

    def salvar_historico(self, resultado):
        with self.cadeado_historico:
            historico = []
            if os.path.exists(self.arquivo_historico):
                try:
                    with open(
                        self.arquivo_historico,
                        "r",
                        encoding="utf-8"
                    ) as arquivo:
                        historico = json.load(arquivo)
                except (json.JSONDecodeError, OSError):
                    historico = []

            if not isinstance(historico, list):
                historico = []
            historico.append(resultado)
            historico = historico[-100:]

            try:
                with open(
                    self.arquivo_historico,
                    "w",
                    encoding="utf-8"
                ) as arquivo:
                    json.dump(historico, arquivo, ensure_ascii=False, indent=2)
            except OSError as erro:
                self.after(
                    0,
                    lambda: self.lbl_status_sistema.configure(
                        text=f"Não foi possível salvar o histórico: {erro}",
                        text_color="#E74C3C",
                    )
                )

    def exibir_historico(self):
        if not os.path.exists(self.arquivo_historico):
            texto = "Nenhum teste foi registrado no histórico."
        else:
            try:
                with open(
                    self.arquivo_historico,
                    "r",
                    encoding="utf-8"
                ) as arquivo:
                    historico = json.load(arquivo)

                linhas = ["=== HISTÓRICO DOS TESTES ==="]
                for item in reversed(historico[-20:]):
                    if item.get("tipo") == "bateria":
                        saude = item.get("saude_percentual")
                        desgaste = item.get("desgaste_percentual")
                        saude_texto = (
                            f"{saude:.1f}%"
                            if saude is not None
                            else "não disponível"
                        )
                        desgaste_texto = (
                            f"{desgaste:.1f}%"
                            if desgaste is not None
                            else "não disponível"
                        )
                        linhas.append(
                            f"\n{item.get('data_hora', 'Data desconhecida')}"
                            " - BATERIA"
                            f"\nResultado: {item.get('resultado', 'desconhecido')}"
                            f"\nModelo: {item.get('modelo', 'não identificado')}"
                            f"\nSaúde estimada: {saude_texto}"
                            f"\nDesgaste estimado: {desgaste_texto}"
                            f"\nDuração real: "
                            f"{item.get('tempo_total_segundos', 0):.2f} s"
                        )
                        continue

                    if item.get("tipo") == "ram":
                        linhas.append(
                            f"\n{item.get('data_hora', 'Data desconhecida')}"
                            " - MEMÓRIA RAM"
                            f"\nResultado: {item.get('resultado', 'desconhecido')}"
                            f"\nQuantidade testada: "
                            f"{item.get('quantidade_testada_mb', 0)} MB"
                            f"\nErros encontrados: "
                            f"{item.get('erros_encontrados', 0)}"
                            f"\nDuração real: "
                            f"{item.get('tempo_total_segundos', 0):.2f} s"
                        )
                        continue

                    if item.get("tipo") == "armazenamento":
                        gravacao = item.get("gravacao_mb_por_segundo")
                        leitura = item.get("leitura_mb_por_segundo")
                        linhas.append(
                            f"\n{item.get('data_hora', 'Data desconhecida')}"
                            " - ARMAZENAMENTO"
                            f"\nResultado: {item.get('resultado', 'desconhecido')}"
                            f"\nUnidade: {item.get('unidade', 'desconhecida')}"
                            f"\nGravação: "
                            f"{gravacao:.2f} MB/s"
                            if gravacao is not None
                            else "\nGravação: não disponível"
                            f"\nLeitura: "
                            f"{leitura:.2f} MB/s"
                            if leitura is not None
                            else "\nLeitura: não disponível"
                            f"\nDuração real: "
                            f"{item.get('tempo_total_segundos', 0):.2f} s"
                        )
                        continue

                    if item.get("tipo") == "windows":
                        privilegios = (
                            "administrador"
                            if item.get("administrador")
                            else "usuário comum"
                        )
                        linhas.append(
                            f"\n{item.get('data_hora', 'Data desconhecida')}"
                            " - WINDOWS"
                            f"\nResultado: {item.get('resultado', 'desconhecido')}"
                            f"\nPrivilégios: {privilegios}"
                            f"\nDescrição: {item.get('motivo', 'sem detalhes')}"
                            f"\nDuração real: "
                            f"{item.get('tempo_total_segundos', 0):.2f} s"
                        )
                        continue

                    if item.get("tipo") == "rede":
                        tempo_medio = item.get("tempo_medio_ms")
                        tempo_medio_texto = (
                            f"{tempo_medio:.2f} ms"
                            if tempo_medio is not None
                            else "não disponível"
                        )
                        linhas.append(
                            f"\n{item.get('data_hora', 'Data desconhecida')}"
                            " - REDE"
                            f"\nResultado: {item.get('resultado', 'desconhecido')}"
                            f"\nDestino: {item.get('destino', 'desconhecido')}"
                            f"\nPerda: {item.get('percentual_perda', 100):.1f}%"
                            f"\nTempo médio: {tempo_medio_texto}"
                            f"\nJitter: "
                            f"{item.get('jitter_ms', 0):.2f} ms"
                            if item.get("jitter_ms") is not None
                            else "\nJitter: não disponível"
                            f"\nDuração real: "
                            f"{item.get('tempo_total_segundos', 0):.2f} s"
                        )
                        continue

                    cpu = f"{item.get('pico_cpu_percentual', 0):.1f}%"
                    gpu = item.get("pico_gpu_percentual")
                    gpu_texto = f"{gpu:.1f}%" if gpu is not None else "não disponível"
                    temperatura = item.get("temperatura_maxima_celsius")
                    frequencia = item.get("frequencia_cpu_maxima_mhz")
                    temperatura_texto = (
                        f"{temperatura:.1f} °C"
                        if temperatura is not None
                        else "não disponível"
                    )
                    frequencia_texto = (
                        f"{frequencia:.0f} MHz"
                        if frequencia is not None
                        else "não disponível"
                    )
                    linhas.append(
                        f"\n{item.get('data_hora', 'Data desconhecida')}"
                        f" - {item.get('tipo', 'tipo desconhecido').upper()}"
                        f"\nResultado: {item.get('resultado', 'desconhecido')}"
                        f"\nFinalização: {item.get('finalizacao', 'desconhecida')}"
                        f"\nPicos: CPU {cpu} | GPU {gpu_texto}"
                        f"\nTemperatura máxima: {temperatura_texto}"
                        f"\nFrequência máxima da CPU: {frequencia_texto}"
                        f"\nDuração real: {item.get('tempo_total_segundos', 0):.1f} s"
                    )
                texto = "\n".join(linhas)
            except (json.JSONDecodeError, OSError) as erro:
                texto = f"Não foi possível ler o histórico: {erro}"

        self.caixa_resultado_teste.delete("1.0", "end")
        self.caixa_resultado_teste.insert("end", texto)
        self.lbl_status_teste.configure(text="Histórico de testes exibido.")

    def exibir_resultado_teste(self, texto):
        self.caixa_resultado_teste.delete("1.0", "end")
        self.caixa_resultado_teste.insert("end", texto)
        self.lbl_status_teste.configure(text="Teste concluído.")
        self.lbl_status_sistema.configure(
            text="CPU/GPU - teste concluído",
            text_color="#2CC985",
        )
        self.teste_em_execucao = False
        self.btn_teste_cpu.configure(state="normal")
        self.btn_teste_gpu.configure(state="normal")
        self.btn_teste_ambos.configure(state="normal")
        self.btn_parar_teste.configure(state="disabled")
        self.selecao_duracao.configure(state="normal")

    def atualizar_tempo_real(self):
        uso_cpu = psutil.cpu_percent(interval=None)
        self.lbl_cpu_uso.configure(text=f"{uso_cpu:.1f}%")
        self.barra_cpu.set(uso_cpu / 100)
        self.painel_cpu.detalhe.configure(
            text="Uso atual do processador"
        )

        ram = psutil.virtual_memory()
        usado_gb = ram.used / (1024**3)
        total_gb = ram.total / (1024**3)
        self.lbl_ram_uso.configure(text=f"{ram.percent:.1f}%")
        self.barra_ram.set(ram.percent / 100)
        self.painel_ram.detalhe.configure(
            text=f"{usado_gb:.2f} GB de {total_gb:.2f} GB"
        )

        frequencia = ler_frequencia_cpu()
        if frequencia is not None:
            self.painel_frequencia.status.configure(
                text=f"{frequencia:.0f} MHz",
                text_color=CORES["texto"],
            )

        dados_gpu = ler_dados_gpu()
        uso_gpu = dados_gpu["uso_percentual"]
        temperatura_gpu = dados_gpu["temperatura_celsius"]
        if uso_gpu is not None:
            self.painel_gpu.valor.configure(text=f"{uso_gpu:.1f}%")
            self.painel_gpu.barra.set(min(max(uso_gpu / 100, 0), 1))
            self.painel_gpu.detalhe.configure(text="Utilização atual da GPU")
        else:
            self.painel_gpu.valor.configure(text="N/D")
            self.painel_gpu.detalhe.configure(
                text="NVIDIA-SMI não disponível"
            )

        if temperatura_gpu is not None:
            cor = CORES["vermelho"] if temperatura_gpu >= 90 else CORES["texto"]
            self.painel_temp_gpu.status.configure(
                text=f"{temperatura_gpu:.1f} °C",
                text_color=cor,
            )

        temperaturas = ler_temperatura_hardware()
        temperaturas_numericas = []
        for leitura in temperaturas:
            valores = re.findall(r"[-+]?\d+(?:\.\d+)?", leitura)
            if valores:
                temperaturas_numericas.append(float(valores[-1]))
        if temperaturas_numericas:
            temperatura_cpu = max(temperaturas_numericas)
            cor = CORES["vermelho"] if temperatura_cpu >= 90 else CORES["texto"]
            self.painel_temp_cpu.status.configure(
                text=f"{temperatura_cpu:.1f} °C",
                text_color=cor,
            )

        # Repete a cada 1000 milissegundos (1 segundo)
        self.after(1000, self.atualizar_tempo_real)

    def encerrar_aplicacao(self):
        eventos = (
            getattr(self, "evento_parada", None),
            getattr(self, "evento_parada_memoria", None),
            getattr(self, "evento_parada_disco", None),
            getattr(self, "evento_parada_rede", None),
        )
        for evento in eventos:
            if evento is not None:
                evento.set()

        if getattr(self, "processos_teste", None):
            for processo in self.processos_teste:
                if processo.is_alive():
                    processo.terminate()
                    processo.join(timeout=1)

        self.destroy()

if __name__ == "__main__":
    multiprocessing.freeze_support()
    app = MeuAidaApp()
    app.mainloop()
