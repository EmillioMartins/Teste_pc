import customtkinter as ctk


CORES = {
    "fundo": "#171A1F",
    "painel": "#20242B",
    "painel_2": "#262B34",
    "painel_3": "#303640",
    "borda": "#3A414D",
    "texto": "#F4F6F8",
    "texto_secundario": "#AAB2BD",
    "laranja": "#F97316",
    "laranja_hover": "#EA580C",
    "verde": "#22C55E",
    "amarelo": "#EAB308",
    "vermelho": "#EF4444",
    "azul": "#3B82F6",
}


def configurar_tema():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")


def criar_botao_menu(pai, texto, comando):
    return ctk.CTkButton(
        pai,
        text=texto,
        height=42,
        corner_radius=8,
        fg_color="transparent",
        hover_color=CORES["painel_3"],
        text_color=CORES["texto_secundario"],
        anchor="w",
        font=ctk.CTkFont(size=13, weight="bold"),
        command=comando,
    )


def criar_cartao(pai, largura=1, altura=150):
    cartao = ctk.CTkFrame(
        pai,
        fg_color=CORES["painel"],
        border_width=1,
        border_color=CORES["borda"],
        corner_radius=12,
    )
    cartao.grid_propagate(False)
    cartao.configure(width=largura, height=altura)
    return cartao


def configurar_texto_status(label, estado):
    cores = {
        "APROVADO": CORES["verde"],
        "ESTAVEL": CORES["verde"],
        "ATENÇÃO": CORES["amarelo"],
        "ALERTA": CORES["amarelo"],
        "REPROVADO": CORES["vermelho"],
        "INTERROMPIDO": CORES["vermelho"],
        "PENDENTE": CORES["texto_secundario"],
    }
    label.configure(
        text_color=cores.get(estado.upper(), CORES["texto_secundario"])
    )
