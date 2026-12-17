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


def criar_painel_metrica(pai, titulo, unidade="%", cor="#3B82F6"):
    painel = criar_cartao(pai, altura=150)

    ctk.CTkLabel(
        painel,
        text=titulo,
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(anchor="w", padx=16, pady=(14, 2))

    valor = ctk.CTkLabel(
        painel,
        text=f"0{unidade}",
        text_color=CORES["texto"],
        font=ctk.CTkFont(size=26, weight="bold"),
    )
    valor.pack(anchor="w", padx=16, pady=(2, 8))

    barra = ctk.CTkProgressBar(
        painel,
        height=10,
        corner_radius=5,
        fg_color=CORES["painel_3"],
        progress_color=cor,
    )
    barra.pack(fill="x", padx=16, pady=(3, 10))
    barra.set(0)

    detalhe = ctk.CTkLabel(
        painel,
        text="Aguardando dados",
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=10),
    )
    detalhe.pack(anchor="w", padx=16, pady=(0, 8))

    painel.valor = valor
    painel.barra = barra
    painel.detalhe = detalhe
    painel.unidade = unidade
    return painel


def criar_area_status(pai, titulo, texto="PENDENTE"):
    painel = criar_cartao(pai, altura=110)
    ctk.CTkLabel(
        painel,
        text=titulo,
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=11, weight="bold"),
    ).pack(anchor="w", padx=14, pady=(12, 4))

    status = ctk.CTkLabel(
        painel,
        text=texto,
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=16, weight="bold"),
    )
    status.pack(anchor="w", padx=14, pady=(4, 10))
    painel.status = status
    return painel


def criar_painel_teste(pai, titulo, descricao):
    painel = criar_cartao(pai, altura=150)
    ctk.CTkLabel(
        painel,
        text=titulo,
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=12, weight="bold"),
    ).pack(anchor="w", padx=16, pady=(14, 3))
    ctk.CTkLabel(
        painel,
        text=descricao,
        text_color=CORES["texto"],
        font=ctk.CTkFont(size=13),
        wraplength=260,
        justify="left",
    ).pack(anchor="w", padx=16, pady=(3, 8), fill="x")
    barra = ctk.CTkProgressBar(
        painel,
        height=10,
        progress_color=CORES["laranja"],
        fg_color=CORES["painel_3"],
    )
    barra.pack(fill="x", padx=16, pady=(4, 10))
    barra.set(0)
    status = ctk.CTkLabel(
        painel,
        text="Aguardando",
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=11, weight="bold"),
    )
    status.pack(anchor="w", padx=16, pady=(0, 8))
    painel.barra = barra
    painel.status = status
    return painel


def criar_painel_resultado(pai, titulo, valor="Não informado", cor=None):
    painel = criar_cartao(pai, altura=120)
    ctk.CTkLabel(
        painel,
        text=titulo,
        text_color=CORES["texto_secundario"],
        font=ctk.CTkFont(size=11, weight="bold"),
    ).pack(anchor="w", padx=14, pady=(12, 4))
    valor_label = ctk.CTkLabel(
        painel,
        text=valor,
        text_color=cor or CORES["texto"],
        font=ctk.CTkFont(size=15, weight="bold"),
        wraplength=260,
        justify="left",
    )
    valor_label.pack(anchor="w", padx=14, pady=(4, 10), fill="x")
    painel.valor = valor_label
    return painel
