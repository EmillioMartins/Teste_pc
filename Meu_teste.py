import platform
import subprocess
import json
import threading
import multiprocessing
import time
import psutil
import cpuinfo
import wmi
import customtkinter as ctk

# Configuração visual (Tema Escuro moderno)
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def executar_carga_processador(evento_parada):
    while not evento_parada.is_set():
        for _ in range(100000):
            914359 * 195731


class MeuAidaApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Configurações da janela principal
        self.title("Meu Monitor de Hardware (Estilo AIDA64)")
        self.geometry("780x540")
        self.resizable(False, False)

        # Título superior
        self.lbl_titulo = ctk.CTkLabel(
            self, text="DIAGNÓSTICO E SAÚDE DO SISTEMA",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        self.lbl_titulo.pack(pady=(15, 10))

        # Sistema de Abas (estilo menu lateral/superior do AIDA64)
        self.abas = ctk.CTkTabview(self, width=740, height=450)
        self.abas.pack(padx=20, pady=10)

        self.tab_geral = self.abas.add("Resumo e Tempo Real")
        self.tab_discos = self.abas.add("Saúde dos Discos (S.M.A.R.T.)")
        self.tab_placa = self.abas.add("Placa-Mãe e Sistema")
        self.tab_testes = self.abas.add("Testes de Estresse")

        # Monta o conteúdo de cada aba
        self.montar_aba_geral()
        self.montar_aba_discos()
        self.montar_aba_placa()
        self.montar_aba_testes()

        # Inicia a atualização automática da CPU e RAM
        self.atualizar_tempo_real()

    def montar_aba_geral(self):
        # Informações fixas da CPU
        info_cpu = cpuinfo.get_cpu_info()
        nucleos = psutil.cpu_count(logical=False)
        threads = psutil.cpu_count(logical=True)

        frame_cpu = ctk.CTkFrame(self.tab_geral)
        frame_cpu.pack(fill="x", padx=15, pady=10)

        ctk.CTkLabel(frame_cpu, text="PROCESSADOR (CPU)", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10, pady=(5, 0))
        ctk.CTkLabel(frame_cpu, text=f"Modelo: {info_cpu.get('brand_raw', 'Desconhecido')}").pack(anchor="w", padx=10)
        ctk.CTkLabel(frame_cpu, text=f"Núcleos Físicos: {nucleos} | Threads: {threads}").pack(anchor="w", padx=10, pady=(0, 5))

        self.lbl_cpu_uso = ctk.CTkLabel(frame_cpu, text="Uso atual: 0%", text_color="#3B8ED0", font=ctk.CTkFont(weight="bold"))
        self.lbl_cpu_uso.pack(anchor="w", padx=10)

        self.barra_cpu = ctk.CTkProgressBar(frame_cpu, width=680)
        self.barra_cpu.pack(padx=10, pady=(5, 12))
        self.barra_cpu.set(0)

        # Informações de Memória RAM
        ram = psutil.virtual_memory()
        total_gb = ram.total / (1024**3)

        frame_ram = ctk.CTkFrame(self.tab_geral)
        frame_ram.pack(fill="x", padx=15, pady=10)

        ctk.CTkLabel(frame_ram, text="MEMÓRIA RAM", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10, pady=(5, 0))
        self.lbl_ram_uso = ctk.CTkLabel(frame_ram, text=f"Em uso: 0.00 GB / {total_gb:.2f} GB (0%)", text_color="#2CC985", font=ctk.CTkFont(weight="bold"))
        self.lbl_ram_uso.pack(anchor="w", padx=10)

        self.barra_ram = ctk.CTkProgressBar(frame_ram, width=680, progress_color="#2CC985")
        self.barra_ram.pack(padx=10, pady=(5, 12))
        self.barra_ram.set(0)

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
            scan = subprocess.run(["smartctl", "--scan", "-j"], capture_output=True, text=True)
            dispositivos = json.loads(scan.stdout).get("devices", [])

            if not dispositivos:
                texto_resultado += "Nenhum disco físico acessível via smartctl.\n(Dica: Execute o VS Code/Terminal como Administrador)\n"
            else:
                for dev in dispositivos:
                    caminho = dev["name"]
                    res = subprocess.run(["smartctl", "-a", caminho, "-j"], capture_output=True, text=True)
                    dados = json.loads(res.stdout)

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

        # Atualiza a caixa de texto na janela
        self.caixa_discos.delete("1.0", "end")
        self.caixa_discos.insert("end", texto_resultado)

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

    def atualizar_tempo_real(self):
        # Atualiza CPU
        uso_cpu = psutil.cpu_percent(interval=None)
        self.lbl_cpu_uso.configure(text=f"Uso atual: {uso_cpu}%")
        self.barra_cpu.set(uso_cpu / 100)

        # Atualiza RAM
        ram = psutil.virtual_memory()
        usado_gb = ram.used / (1024**3)
        total_gb = ram.total / (1024**3)
        self.lbl_ram_uso.configure(text=f"Em uso: {usado_gb:.2f} GB / {total_gb:.2f} GB ({ram.percent}%)")
        self.barra_ram.set(ram.percent / 100)

        # Repete a cada 1000 milissegundos (1 segundo)
        self.after(1000, self.atualizar_tempo_real)

if __name__ == "__main__":
    app = MeuAidaApp()
    app.mainloop()
