#!/usr/bin/env python3
"""M86 RGB - controle de luz do teclado Attack Shark M86 (USB 258a:010c) no Linux.

Protocolo obtido por captura USB do software oficial:
  relatorio de feature 6, 520 bytes, interface 1
  06 84 ... -> pede a configuracao atual (lida com GET_FEATURE)
  06 04 ... -> grava configuracao (efeito no byte 18, brilho/velocidade por efeito)
  06 0a ... -> grava paletas (7 cores RGB por efeito)
Uso:
  m86rgb.py                       abre a interface grafica
  m86rgb.py --efeito fixo --cor ff0000 [--brilho 0-4] [--velocidade 0-4] [--colorido]
  m86rgb.py --status
"""
import os, sys, fcntl, glob, time, json, argparse, select

VID_PID = "0000258A:0000010C"
EFEITOS = {"fixo": 0x01, "respire": 0x02, "rainbow": 0x03, "neon stream": 0x0B, "reaction": 0x0C}
NOMES = {v: k for k, v in EFEITOS.items()}
TAM = 520
CONF_DIR = os.path.expanduser("~/.config/m86rgb")
PALETA_ARQ = os.path.join(CONF_DIR, "paletas.hex")
# pacote 06 04 capturado do software oficial (configuracao original conhecida)
MODELO_04 = bytes.fromhex("06040000010080000003030100000404070002200100000000000301040200ff0400000201000301000000000000000000000000000000000000000000000000ffff04400440044704470447044704470447044704470447044704470447044704470447044704470427074707470744074407440744074407440744040404040404040404045aa5000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000")
# bytes da configuracao que o programa pode mudar: efeito (18) e brilho/velocidade por efeito (64..91)
EDITAVEIS = {18} | set(range(64, 92))
# pacote 06 0a capturado do software oficial (paletas padrao)
MODELO_0A = bytes.fromhex("060a000001000002000000000000000000000000000000000000000000ffffff00ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffffff000000ff000000ffffff00ff00ff00ffffffffff00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000005aa500000000")


def _ioc(n, size):
    return (3 << 30) | (size << 16) | (ord("H") << 8) | n


def achar_dispositivo():
    for p in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            ue = open(p + "/device/uevent").read()
        except OSError:
            continue
        intf = os.path.realpath(p + "/device").rsplit("/", 2)[-2]
        if VID_PID in ue and intf.endswith(".1"):
            return "/dev/" + os.path.basename(p)
    raise RuntimeError("Teclado M86 nao encontrado (USB 258a:010c). Esta conectado?")


class Teclado:
    def restaurar_original(self):
        self._enviar(bytearray(MODELO_04))
        self._descartar_entrada()
        self._enviar(bytearray(MODELO_0A))
        self._esperar_confirmacao(0x0A)
        salvar_paletas(MODELO_0A)

    def __init__(self):
        self.dev = achar_dispositivo()
        try:
            self.fd = os.open(self.dev, os.O_RDWR)
        except PermissionError:
            raise PermissionError(f"Sem permissao em {self.dev}.")

    def fechar(self):
        os.close(self.fd)

    def _enviar(self, pacote):
        assert len(pacote) == TAM and pacote[0] == 6
        fcntl.ioctl(self.fd, _ioc(6, TAM), bytes(pacote))
        time.sleep(0.15)

    def _descartar_entrada(self):
        while select.select([self.fd], [], [], 0)[0]:
            os.read(self.fd, 64)

    def _esperar_confirmacao(self, cmd, limite=3.0):
        """O teclado responde 06 <cmd> ... quando termina de gravar."""
        fim = time.time() + limite
        while time.time() < fim:
            if select.select([self.fd], [], [], fim - time.time())[0]:
                r = os.read(self.fd, 64)
                if len(r) >= 2 and r[0] == 6 and r[1] == cmd:
                    time.sleep(0.1)
                    return True
        raise RuntimeError("O teclado nao confirmou a gravacao. Desconecte e reconecte o cabo USB.")

    def ler_config(self):
        req = bytearray(TAM)
        req[:8] = bytes.fromhex("0684000001008000")
        self._enviar(req)
        buf = bytearray(TAM)
        buf[0] = 6
        fcntl.ioctl(self.fd, _ioc(7, TAM), buf, True)
        if buf[:2] != b"\x06\x84" or buf[134:136] != b"\x5a\xa5":
            raise RuntimeError("Resposta inesperada do teclado; nada foi gravado.")
        return bytearray(buf[8:136])  # 128 bytes de configuracao

    def aplicar(self, efeito, cor, brilho, velocidade, colorido=False):
        if efeito not in NOMES:
            raise ValueError("efeito invalido")
        brilho = max(0, min(4, int(brilho)))
        velocidade = max(0, min(4, int(velocidade)))
        # parte SEMPRE da configuracao original conhecida; da leitura so aproveita
        # brilho/velocidade dos outros efeitos, e so se a leitura estiver integra
        p04 = bytearray(MODELO_04)
        cfg = self.ler_config_valida()
        if cfg is not None:
            p04[64:92] = cfg[56:84]
        p04[18] = efeito
        p04[64 + 2 * efeito] = brilho
        p04[65 + 2 * efeito] = (velocidade << 4) | (7 if colorido else 0)
        assert all(p04[i] == MODELO_04[i] for i in range(TAM) if i not in EDITAVEIS)
        self._enviar(p04)

        p0a = bytearray(carregar_paletas())
        base = 8 + 21 * efeito                              # cor 1 da paleta do efeito
        p0a[base:base + 3] = bytes(cor)
        self._descartar_entrada()
        self._enviar(p0a)
        self._esperar_confirmacao(0x0A)                     # igual ao software oficial
        salvar_paletas(p0a)

    def ler_config_valida(self):
        """Le a configuracao; devolve None se ela nao bater com a original fora dos bytes editaveis."""
        try:
            cfg = self.ler_config()
        except RuntimeError:
            return None
        for i in range(8, 136):
            if i not in EDITAVEIS and cfg[i - 8] != MODELO_04[i]:
                return None
        for m in range(1, 14):
            if cfg[56 + 2 * m] > 4 or (cfg[57 + 2 * m] >> 4) > 4:
                return None
        return cfg

    def estado(self):
        cfg = self.ler_config_valida()
        if cfg is None:
            raise RuntimeError("A configuracao do teclado parece corrompida. Use 'Restaurar original'.")
        ef = cfg[10]
        b, f = cfg[56 + 2 * ef], cfg[57 + 2 * ef]
        pal = carregar_paletas()
        base = 8 + 21 * ef
        return {"efeito": ef, "nome": NOMES.get(ef, f"0x{ef:02x}"), "brilho": b,
                "velocidade": f >> 4, "colorido": (f & 0x0F) == 7,
                "cor": tuple(pal[base:base + 3])}


def carregar_paletas():
    try:
        b = bytes.fromhex(open(PALETA_ARQ).read().strip())
        if len(b) == TAM and b[:2] == b"\x06\x0a":
            return b
    except (OSError, ValueError):
        pass
    return MODELO_0A


def salvar_paletas(b):
    os.makedirs(CONF_DIR, exist_ok=True)
    open(PALETA_ARQ, "w").write(bytes(b).hex())


def cor_hex(s):
    s = s.lstrip("#")
    if len(s) != 6:
        raise argparse.ArgumentTypeError("use RRGGBB, ex.: ff0000")
    return tuple(bytes.fromhex(s))


REGRA_UDEV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "70-m86rgb.rules")
CORES_PRONTAS = ["ff0000", "ff6a00", "ffd800", "00ff00", "00ffff", "0000ff", "8000ff", "ff00ff", "ffffff"]


def instalar_permissao():
    import subprocess
    cmd = (f"cp '{REGRA_UDEV}' /etc/udev/rules.d/70-m86rgb.rules && "
           "udevadm control --reload-rules && udevadm trigger --subsystem-match=hidraw")
    r = subprocess.run(["pkexec", "sh", "-c", cmd])
    time.sleep(1.5)
    return r.returncode == 0


def gui():
    import tkinter as tk
    from tkinter import ttk, colorchooser, messagebox
    raiz = tk.Tk()
    raiz.title("M86 RGB")
    raiz.resizable(False, False)
    fr = ttk.Frame(raiz, padding=18)
    fr.grid()

    def conectar():
        try:
            t = Teclado()
            return t, t.estado()
        except PermissionError:
            return None, "permissao"
        except RuntimeError as e:
            return None, str(e)

    tec, st = conectar()
    if tec is None:
        msg = ("O programa nao tem permissao para acessar o teclado."
               if "permissao" in st.lower() else st)
        ttk.Label(fr, text=msg, wraplength=320).grid(pady=(0, 10))
        if "permissao" in st.lower():
            def corrigir():
                if instalar_permissao():
                    raiz.destroy(); gui()
                else:
                    messagebox.showerror("M86 RGB", "Nao foi possivel configurar a permissao.")
            ttk.Button(fr, text="Configurar permissao (pede a senha)", command=corrigir).grid()
        elif "corrompida" in st:
            def rest():
                try:
                    t = Teclado(); t.restaurar_original(); t.fechar()
                    raiz.destroy(); gui()
                except Exception as e:
                    messagebox.showerror("M86 RGB", str(e))
            ttk.Button(fr, text="Restaurar original", command=rest).grid()
        else:
            ttk.Button(fr, text="Tentar de novo", command=lambda: (raiz.destroy(), gui())).grid()
        raiz.mainloop()
        return

    v_ef = tk.StringVar(value=st["nome"] if st["nome"] in EFEITOS else "fixo")
    v_br = tk.IntVar(value=st["brilho"])
    v_ve = tk.IntVar(value=st["velocidade"])
    v_co = tk.BooleanVar(value=st["colorido"])
    cor = list(st["cor"])
    status = ttk.Label(fr, text="Conectado ao M86", foreground="gray")

    pend = {"id": None}
    con = {"tec": tec}

    def gravar():
        pend["id"] = None
        status.config(text="Gravando...")
        raiz.update_idletasks()
        for tentativa in (1, 2):
            try:
                if con["tec"] is None:
                    con["tec"] = Teclado()
                con["tec"].aplicar(EFEITOS[v_ef.get()], cor, v_br.get(), v_ve.get(), v_co.get())
                status.config(text=f"Aplicado: {v_ef.get()}  " + ("multicolorido" if v_co.get() else "#%02x%02x%02x" % tuple(cor)))
                return
            except OSError:
                # teclado foi desconectado/reconectado: reabre e tenta de novo
                try:
                    con["tec"].fechar()
                except Exception:
                    pass
                con["tec"] = None
                time.sleep(1)
            except Exception as e:
                status.config(text="Erro")
                messagebox.showerror("M86 RGB", str(e))
                return
        status.config(text="Teclado nao encontrado")
        messagebox.showerror("M86 RGB", "Nao consegui falar com o teclado. Ele esta conectado?")

    def aplicar(*_):
        # junta cliques rapidos: grava so 0,6 s depois do ultimo
        if pend["id"]:
            raiz.after_cancel(pend["id"])
        status.config(text="...")
        pend["id"] = raiz.after(600, gravar)

    ttk.Label(fr, text="Efeito", font=("", 11, "bold")).grid(row=0, column=0, sticky="w")
    fe = ttk.Frame(fr); fe.grid(row=1, column=0, sticky="w", pady=(4, 12))
    for i, nome in enumerate(EFEITOS):
        ttk.Radiobutton(fe, text=nome.capitalize(), value=nome, variable=v_ef, command=aplicar).grid(row=0, column=i, padx=(0, 10))

    ttk.Label(fr, text="Cor", font=("", 11, "bold")).grid(row=2, column=0, sticky="w")
    fc = ttk.Frame(fr); fc.grid(row=3, column=0, sticky="w", pady=(4, 4))
    amostra = tk.Label(fc, width=6, height=2, relief="sunken", bg="#%02x%02x%02x" % tuple(cor))

    def usar_cor(hx):
        cor[:] = list(bytes.fromhex(hx)); amostra.config(bg="#" + hx); v_co.set(False); aplicar()
    for i, hx in enumerate(CORES_PRONTAS):
        tk.Button(fc, bg="#" + hx, activebackground="#" + hx, width=2, height=1, relief="raised",
                  command=lambda h=hx: usar_cor(h)).grid(row=0, column=i, padx=2)

    def escolher():
        r = colorchooser.askcolor(color=amostra["bg"], title="Escolher cor")
        if r and r[1]:
            usar_cor(r[1].lstrip("#").lower())
    ttk.Button(fc, text="Outra...", command=escolher).grid(row=0, column=len(CORES_PRONTAS), padx=(8, 8))
    amostra.grid(row=0, column=len(CORES_PRONTAS) + 1)
    ttk.Checkbutton(fr, text="Multicolorido (alterna todas as cores)", variable=v_co, command=aplicar).grid(row=4, column=0, sticky="w", pady=(2, 12))

    for i, (txt, var) in enumerate((("Brilho", v_br), ("Velocidade", v_ve))):
        ttk.Label(fr, text=txt, font=("", 11, "bold")).grid(row=5 + 2 * i, column=0, sticky="w")
        s = tk.Scale(fr, from_=0, to=4, orient="horizontal", variable=var, length=360, showvalue=True)
        s.grid(row=6 + 2 * i, column=0, sticky="w", pady=(0, 8))
        s.bind("<ButtonRelease-1>", aplicar)

    status.grid(row=9, column=0, sticky="w", pady=(6, 0))

    def restaurar():
        if not messagebox.askyesno("M86 RGB", "Voltar o teclado para a configuracao original (respire vermelho)?"):
            return
        try:
            if con["tec"] is None:
                con["tec"] = Teclado()
            con["tec"].restaurar_original()
            raiz.destroy(); gui()
        except Exception as e:
            messagebox.showerror("M86 RGB", str(e))
    ttk.Button(fr, text="Restaurar original", command=restaurar).grid(row=10, column=0, sticky="e", pady=(10, 0))
    raiz.mainloop()
    if con["tec"]:
        con["tec"].fechar()


def main():
    ap = argparse.ArgumentParser(description="Controle de luz do Attack Shark M86")
    ap.add_argument("--efeito", choices=list(EFEITOS))
    ap.add_argument("--cor", type=cor_hex, default=None, help="RRGGBB")
    ap.add_argument("--brilho", type=int, default=None, help="0 a 4")
    ap.add_argument("--velocidade", type=int, default=None, help="0 a 4")
    ap.add_argument("--colorido", action="store_true", help="modo multicolorido")
    ap.add_argument("--status", action="store_true", help="mostra a configuracao atual")
    ap.add_argument("--restaurar", action="store_true", help="volta a configuracao original")
    a = ap.parse_args()
    if not (a.efeito or a.status or a.restaurar):
        return gui()
    tec = Teclado()
    if a.restaurar:
        tec.restaurar_original()
    try:
        st = tec.estado()
        if a.efeito:
            ef = EFEITOS[a.efeito]
            atual = tec.estado() if ef == st["efeito"] else None
            tec.aplicar(ef,
                        a.cor or (atual["cor"] if atual else (255, 255, 255)),
                        a.brilho if a.brilho is not None else st["brilho"],
                        a.velocidade if a.velocidade is not None else st["velocidade"],
                        a.colorido)
            st = tec.estado()
        print(f"efeito={st['nome']} cor=#{bytes(st['cor']).hex()} brilho={st['brilho']} "
              f"velocidade={st['velocidade']} multicolorido={'sim' if st['colorido'] else 'nao'}")
    finally:
        tec.fechar()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, PermissionError) as e:
        sys.exit(f"Erro: {e}")
