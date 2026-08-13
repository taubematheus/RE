import os
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk



# Importação da biblioteca de PDF
try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    from PyPDF2 import PdfReader, PdfWriter


# ==============================================================================
# 1. LÓGICA DE EXTRAÇÃO E PROCESSAMENTO DO PDF
# ==============================================================================

def formatar_cnpj(cnpj_bruto):
    """
    Higieniza e garante o formato 00.000.000-0000-00 para nomear o arquivo.
    """
    digitos = re.sub(r'\D', '', cnpj_bruto)
    if len(digitos) == 14:
        return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}-{digitos[8:12]}-{digitos[12:]}"
    # Se não tiver 14 dígitos mas capturou a string, apenas troca a barra por hífen
    return cnpj_bruto.replace('/', '-').strip()


def extrair_cnpj_tomador(texto):
    """
    Busca o CNPJ do Tomador especificamente nos padrões do FGTS Digital / Relatórios.
    """
    if not texto:
        return None

    # 1. Busca Direta: "Tomador: 00.000.000/0000-00" ou "Total do Tomador 00.000.000/0000-00"
    padrao_fgts = r'(?:Tomador|Total do Tomador)[\s:]*(\d{2}\.\d{3}\.\d{3}[\/\.]?\d{4}-\d{2}|\d{14})'
    match = re.search(padrao_fgts, texto, re.IGNORECASE)
    if match:
        return formatar_cnpj(match.group(1))

    # 2. Fallback: Procura a palavra 'TOMADOR' no texto e pega o CNPJ mais próximo
    pos_tomador = texto.upper().find("TOMADOR")
    if pos_tomador != -1:
        trecho = texto[pos_tomador:pos_tomador + 250]
        padrao_cnpj_generico = r'(\d{2}\.\d{3}\.\d{3}[\/\.]?\d{4}-\d{2}|\d{14})'
        match_trecho = re.search(padrao_cnpj_generico, trecho)
        if match_trecho:
            return formatar_cnpj(match_trecho.group(1))

    return None

    
def desmembrar_pdf(caminho_pdf, pasta_destino, callback_status):
    """
    Lê o PDF página por página e salva individualmente.
    """
    reader = PdfReader(caminho_pdf)
    total_paginas = len(reader.pages)
    paginas_sem_tomador = []

    for i, pagina in enumerate(reader.pages):
        num_pagina = i + 1
        callback_status(f"Processando página {num_pagina} de {total_paginas}...")

        texto = pagina.extract_text() or ""
        cnpj = extrair_cnpj_tomador(texto)

        writer = PdfWriter()
        writer.add_page(pagina)

        # Define o nome do arquivo
        if cnpj:
            nome_arquivo = f"{cnpj}.pdf"
        else:
            nome_arquivo = f"SEM_TOMADOR_Pagina_{num_pagina:02d}.pdf"
            paginas_sem_tomador.append(num_pagina)

        caminho_saida = os.path.join(pasta_destino, nome_arquivo)

        # Evita sobrescrever se houver múltiplas páginas para o mesmo Tomador
        contador = 1
        while os.path.exists(caminho_saida):
            if cnpj:
                nome_arquivo = f"{cnpj}_({contador}).pdf"
            else:
                nome_arquivo = f"SEM_TOMADOR_Pagina_{num_pagina:02d}_({contador}).pdf"
            caminho_saida = os.path.join(pasta_destino, nome_arquivo)
            contador += 1

        with open(caminho_saida, "wb") as f_out:
            writer.write(f_out)

    callback_status("Desmembramento concluído!")
    return total_paginas, paginas_sem_tomador


# ==============================================================================
# 2. INTERFACE GRÁFICA (TKINTER)
# ==============================================================================

def selecionar_arquivo():
    caminho = filedialog.askopenfilename(
        title="Selecione o PDF principal",
        filetypes=[("Arquivos PDF", "*.pdf")]
    )
    if caminho:
        entry_pdf.delete(0, tk.END)
        entry_pdf.insert(0, caminho)
        if not entry_destino.get():
            entry_destino.insert(0, os.path.dirname(caminho))


def selecionar_pasta():
    pasta = filedialog.askdirectory(title="Selecione a pasta onde os arquivos serão salvos")
    if pasta:
        entry_destino.delete(0, tk.END)
        entry_destino.insert(0, pasta)


def executar_em_thread():
    caminho_pdf = entry_pdf.get().strip()
    pasta_destino = entry_destino.get().strip()

    if not caminho_pdf or not os.path.exists(caminho_pdf):
        messagebox.showwarning("Atenção", "Por favor, selecione um arquivo PDF válido.")
        return

    if not pasta_destino:
        pasta_destino = os.path.dirname(caminho_pdf)
        entry_destino.insert(0, pasta_destino)

    btn_executar.config(state="disabled")
    status_label.config(text="Status: Iniciando processamento...", foreground="#d97706")

    def atualizar_status(mensagem):
        root.after(0, lambda: status_label.config(text=f"Status: {mensagem}"))

    def worker():
        try:
            total, sem_tomador = desmembrar_pdf(caminho_pdf, pasta_destino, atualizar_status)
            qtd_sem = len(sem_tomador)

            if qtd_sem == 0:
                msg = f"Sucesso! {total} páginas foram separadas.\n\nTodos os Tomadores foram identificados e salvos com sucesso."
                root.after(0, lambda: status_label.config(text="Status: Concluído com sucesso! ✅", foreground="#16a34a"))
                root.after(0, lambda: messagebox.showinfo("Processamento Concluído", msg))
            else:
                paginas_str = ", ".join(map(str, sem_tomador[:15]))
                if qtd_sem > 15:
                    paginas_str += "..."

                msg = (
                    f"Processamento concluído com alertas!\n\n"
                    f"• Total de páginas: {total}\n"
                    f"• Com Tomador: {total - qtd_sem}\n"
                    f"• Sem Tomador: {qtd_sem}\n\n"
                    f"Páginas que ficaram sem Tomador: {paginas_str}"
                )
                root.after(0, lambda: status_label.config(text=f"Status: Concluído ({qtd_sem} sem tomador) ⚠️", foreground="#d97706"))
                root.after(0, lambda: messagebox.showwarning("Atenção - Páginas Não Identificadas", msg))

        except Exception as e:
            root.after(0, lambda: status_label.config(text="Status: Erro durante a execução ❌", foreground="#dc2626"))
            root.after(0, lambda: messagebox.showerror("Erro", f"Ocorreu uma falha:\n{e}"))
        finally:
            root.after(0, lambda: btn_executar.config(state="normal"))

    threading.Thread(target=worker, daemon=True).start()


# --- Janela Principal ---
root = tk.Tk()
root.title("Desmembrador de PDF por Tomador (FGTS / Relatórios)")
root.geometry("520x280")
root.resizable(False, False)

style = ttk.Style()
style.theme_use("clam")

# Título
titulo = ttk.Label(root, text="Desmembrador de PDF por CNPJ do Tomador", font=("Segoe UI", 12, "bold"))
titulo.pack(pady=12)

# Campo 1: Seleção de PDF
frame_pdf = ttk.Frame(root)
frame_pdf.pack(fill="x", padx=20, pady=5)

lbl_pdf = ttk.Label(frame_pdf, text="Arquivo PDF:")
lbl_pdf.pack(anchor="w")

sub_pdf = ttk.Frame(frame_pdf)
sub_pdf.pack(fill="x", pady=2)

entry_pdf = ttk.Entry(sub_pdf)
entry_pdf.pack(side="left", fill="x", expand=True, padx=(0, 5))

btn_pdf = ttk.Button(sub_pdf, text="Buscar...", command=selecionar_arquivo)
btn_pdf.pack(side="right")

# Campo 2: Seleção de Pasta de Destino
frame_destino = ttk.Frame(root)
frame_destino.pack(fill="x", padx=20, pady=5)

lbl_destino = ttk.Label(frame_destino, text="Pasta de Saída:")
lbl_destino.pack(anchor="w")

sub_destino = ttk.Frame(frame_destino)
sub_destino.pack(fill="x", pady=2)

entry_destino = ttk.Entry(sub_destino)
entry_destino.pack(side="left", fill="x", expand=True, padx=(0, 5))

btn_destino = ttk.Button(sub_destino, text="Buscar...", command=selecionar_pasta)
btn_destino.pack(side="right")

# Botão Principal
btn_executar = ttk.Button(root, text="▶ Executar e Separar PDF", command=executar_em_thread)
btn_executar.pack(pady=15, ipadx=10, ipady=4)

# Barra de Status
status_label = ttk.Label(root, text="Status: Aguardando seleção de arquivo", font=("Segoe UI", 9))
status_label.pack(pady=5)

root.mainloop()
