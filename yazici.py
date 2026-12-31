#!/usr/bin/env python3
"""Andon SD kart yazici: rotayi sec, karti sec, YAZ."""
import json
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

DIR = Path(__file__).resolve().parent


def rotalari_oku():
    rotalar = {}
    for satir in (DIR / "rotalar.conf").read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        ad, no = (p.strip() for p in satir.split("=", 1))
        if ad != "ANA_URL":
            rotalar[ad] = no
    return rotalar


def diskleri_bul():
    """Sadece USB / cikarilabilir diskler; sistemin kendi diski haric."""
    cikti = subprocess.check_output(
        ["lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,MODEL,TRAN,RM,TYPE,MOUNTPOINT"])
    diskler = {}
    for d in json.loads(cikti)["blockdevices"]:
        if d["type"] != "disk" or not int(d["size"] or 0):
            continue
        if d["tran"] != "usb" and d["rm"] not in (True, "1"):
            continue
        baglantilar = [c.get("mountpoint") for c in d.get("children", [])]
        if any(m in ("/", "/boot", "/boot/firmware") for m in baglantilar):
            continue
        ad = f"{d['path']}  {(d['model'] or 'SD kart').strip()}  {int(d['size']) / 1e9:.0f} GB"
        diskler[ad] = d["path"]
    return diskler


class Uygulama(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Andon SD Kart Yazıcı")
        self.kuyruk = queue.Queue()
        self.calisiyor = False
        self.rotalar = rotalari_oku()
        self.diskler = {}

        cerceve = ttk.Frame(self, padding=20)
        cerceve.pack(fill="both", expand=True)

        ttk.Label(cerceve, text="1. Rota").pack(anchor="w")
        self.rota = ttk.Combobox(cerceve, values=list(self.rotalar), state="readonly", width=45)
        self.rota.pack(fill="x", pady=(0, 10))

        ttk.Label(cerceve, text="2. SD kart").pack(anchor="w")
        satir = ttk.Frame(cerceve)
        satir.pack(fill="x", pady=(0, 10))
        self.disk = ttk.Combobox(satir, state="readonly")
        self.disk.pack(side="left", fill="x", expand=True)
        ttk.Button(satir, text="Yenile", command=self.yenile).pack(side="left", padx=(5, 0))

        self.dugme = ttk.Button(cerceve, text="YAZ", command=self.yaz)
        self.dugme.pack(fill="x", ipady=10)
        self.cubuk = ttk.Progressbar(cerceve, maximum=100)
        self.cubuk.pack(fill="x", pady=10)
        self.durum = ttk.Label(cerceve, text="Hazır", wraplength=380)
        self.durum.pack(anchor="w")

        self.protocol("WM_DELETE_WINDOW", self.kapat)
        self.yenile()

    def yenile(self):
        self.diskler = diskleri_bul()
        self.disk["values"] = list(self.diskler)
        self.disk.set(next(iter(self.diskler), ""))

    def yaz(self):
        rota, disk = self.rota.get(), self.disk.get()
        if not rota or not disk:
            messagebox.showwarning("Eksik", "Rota ve SD kart seçin.")
            return
        if not messagebox.askyesno(
                "Emin misiniz?", f"{disk}\n\nÜzerindeki HER ŞEY silinecek ve {rota} yazılacak."):
            return
        self.calisiyor = True
        self.dugme["state"] = "disabled"
        self.cubuk["value"] = 0
        self.durum["text"] = "Başlıyor..."
        komut = ["pkexec", "/bin/bash", str(DIR / "yaz.sh"), self.diskler[disk], self.rotalar[rota]]
        threading.Thread(target=self.calistir, args=(komut,), daemon=True).start()
        self.after(200, self.izle)

    def calistir(self, komut):
        son = []
        try:
            p = subprocess.Popen(komut, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace")
            for satir in p.stdout:
                satir = satir.strip()
                son = (son + [satir])[-5:]
                self.kuyruk.put(("satir", satir))
            self.kuyruk.put(("bitti", (p.wait(), "\n".join(son))))
        except OSError as e:
            self.kuyruk.put(("bitti", (1, str(e))))

    def izle(self):
        while not self.kuyruk.empty():
            tur, veri = self.kuyruk.get()
            if tur == "bitti":
                self.bitti(*veri)
                return
            if veri.startswith("YUZDE: "):
                self.cubuk["value"] = int(veri[7:])
            elif veri.startswith("ADIM: "):
                self.durum["text"] = veri[6:]
        self.after(200, self.izle)

    def bitti(self, kod, son):
        self.calisiyor = False
        self.dugme["state"] = "normal"
        if kod == 0:
            self.cubuk["value"] = 100
            self.durum["text"] = "Kart hazır, çıkarabilirsiniz."
            messagebox.showinfo("Tamam", son.splitlines()[-1])
        else:
            self.durum["text"] = "Başarısız"
            messagebox.showerror("Hata", son or "İşlem iptal edildi.")

    def kapat(self):
        if self.calisiyor:
            messagebox.showwarning("Bekleyin", "Kart yazılırken pencere kapatılamaz.")
        else:
            self.destroy()


if __name__ == "__main__":
    Uygulama().mainloop()
