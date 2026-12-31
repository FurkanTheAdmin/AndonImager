#!/usr/bin/env python3
"""Andon SD kart yazici: ayarlari gir, rotayi sec, karti sec, YAZ."""
import json
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

DIR = Path(__file__).resolve().parent


def rota_dosyasi():
    """Arayuzden kaydedilen liste varsa o, yoksa GitHub'dan gelen liste."""
    yerel = DIR / "rotalar.local.conf"
    return yerel if yerel.exists() else DIR / "rotalar.conf"


def anahtar_deger(dosya):
    sonuc = {}
    if dosya.exists():
        for satir in dosya.read_text(encoding="utf-8-sig").splitlines():
            satir = satir.strip()
            if satir and not satir.startswith("#") and "=" in satir:
                ad, deger = satir.split("=", 1)
                sonuc[ad.strip()] = deger.strip()
    return sonuc


def rotalari_oku():
    rotalar = anahtar_deger(rota_dosyasi())
    rotalar.pop("ANA_URL", None)
    return rotalar


def son_imaj():
    imajlar = [*DIR.glob("imaj/*.img"), *DIR.glob("imaj/*.img.xz")]
    return str(max(imajlar, key=lambda p: p.stat().st_mtime)) if imajlar else ""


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

        sekmeler = ttk.Notebook(self)
        sekmeler.pack(fill="both", expand=True)
        cerceve = ttk.Frame(sekmeler, padding=20)
        sekmeler.add(cerceve, text="İmaj Yaz")
        ayar_cerceve = ttk.Frame(sekmeler, padding=20)
        sekmeler.add(ayar_cerceve, text="Ayarlar")
        self.ayar_sekmesi(ayar_cerceve)

        ttk.Label(cerceve, text="1. Rota").pack(anchor="w")
        self.rota = ttk.Combobox(cerceve, values=list(self.rotalar), state="readonly", width=45)
        self.rota.pack(fill="x", pady=(0, 10))

        ttk.Label(cerceve, text="2. SD kart").pack(anchor="w")
        satir = ttk.Frame(cerceve)
        satir.pack(fill="x", pady=(0, 10))
        self.disk = ttk.Combobox(satir, state="readonly")
        self.disk.pack(side="left", fill="x", expand=True)
        ttk.Button(satir, text="Yenile", command=self.yenile).pack(side="left", padx=(5, 0))

        ttk.Label(cerceve, text="3. İmaj dosyası").pack(anchor="w")
        satir = ttk.Frame(cerceve)
        satir.pack(fill="x", pady=(0, 10))
        self.imaj = tk.StringVar(value=son_imaj())
        ttk.Entry(satir, textvariable=self.imaj, state="readonly").pack(
            side="left", fill="x", expand=True)
        ttk.Button(satir, text="Seç", command=self.imaj_sec).pack(side="left", padx=(5, 0))

        self.dugme = ttk.Button(cerceve, text="YAZ", command=self.yaz)
        self.dugme.pack(fill="x", ipady=10)
        self.cubuk = ttk.Progressbar(cerceve, maximum=100)
        self.cubuk.pack(fill="x", pady=10)
        self.durum = ttk.Label(cerceve, text="Hazır", wraplength=380)
        self.durum.pack(anchor="w")

        self.protocol("WM_DELETE_WINDOW", self.kapat)
        self.yenile()

    def ayar_sekmesi(self, cerceve):
        ayarlar = anahtar_deger(DIR / "ayarlar.conf")
        ana_url = ayarlar.get("ANA_URL") or anahtar_deger(rota_dosyasi()).get("ANA_URL", "")
        ayarlar["ANA_URL"] = "" if "ORNEK-SUNUCU" in ana_url else ana_url

        self.alanlar = {}
        for anahtar, etiket, gizli in (
                ("ANA_URL", "Adresin sabit kısmı (numara hariç)", False),
                ("SIFRE", "Andon cihazı şifresi", True),
                ("WIFI_AD", "Wi-Fi adı (kablolu ise boş)", False),
                ("WIFI_SIFRE", "Wi-Fi şifresi", True)):
            ttk.Label(cerceve, text=etiket).pack(anchor="w")
            deger = tk.StringVar(value=ayarlar.get(anahtar, ""))
            ttk.Entry(cerceve, textvariable=deger, show="*" if gizli else "").pack(
                fill="x", pady=(0, 8))
            self.alanlar[anahtar] = deger

        self.ssh = tk.BooleanVar(value=ayarlar.get("SSH") == "evet")
        ttk.Checkbutton(cerceve, text="Uzaktan bağlantı (SSH) açık", variable=self.ssh).pack(
            anchor="w", pady=(0, 8))

        ttk.Label(cerceve, text="Rotalar (her satıra: Ad=numara)").pack(anchor="w")
        self.rota_metni = tk.Text(cerceve, height=8, width=45)
        self.rota_metni.pack(fill="both", expand=True, pady=(0, 8))
        self.rota_metni.insert("1.0", "\n".join(f"{a}={n}" for a, n in rotalari_oku().items()))
        ttk.Button(cerceve, text="Kaydet", command=self.kaydet).pack(fill="x", ipady=5)

    def kaydet(self):
        """Kaydedildiyse True doner."""
        rotalar = []
        for satir in self.rota_metni.get("1.0", "end").splitlines():
            if not satir.strip():
                continue
            ad, _, no = (p.strip() for p in satir.partition("="))
            if not ad or ad == "ANA_URL" or ad.startswith("#") or not (no.isascii() and no.isdigit()):
                messagebox.showerror("Hatalı satır", f"{satir}\n\nBiçim: Ad=numara")
                return False
            rotalar.append(f"{ad}={no}")
        degerler = {a: d.get().strip() for a, d in self.alanlar.items()}
        if not degerler["ANA_URL"] or not degerler["SIFRE"] or not rotalar:
            messagebox.showerror("Eksik", "Adres, cihaz şifresi ve en az bir rota gerekli.")
            return False
        degerler["SSH"] = "evet" if self.ssh.get() else "hayir"
        (DIR / "ayarlar.conf").write_text(
            "".join(f"{a}={d}\n" for a, d in degerler.items()), encoding="utf-8")
        (DIR / "rotalar.local.conf").write_text("\n".join(rotalar) + "\n", encoding="utf-8")
        self.rotalar = rotalari_oku()
        self.rota["values"] = list(self.rotalar)
        if self.rota.get() not in self.rotalar:
            self.rota.set("")
        messagebox.showinfo("Tamam", "Ayarlar kaydedildi.")
        return True

    def imaj_sec(self):
        yol = filedialog.askopenfilename(
            initialdir=DIR / "imaj", filetypes=[("Raspberry imajı", "*.img *.img.xz")])
        if yol:
            self.imaj.set(yol)

    def yenile(self):
        self.diskler = diskleri_bul()
        self.disk["values"] = list(self.diskler)
        self.disk.set(next(iter(self.diskler), ""))

    def yaz(self):
        rota, disk = self.rota.get(), self.disk.get()
        if not rota or not disk or not self.imaj.get():
            messagebox.showwarning("Eksik", "Rota, SD kart ve imaj dosyası seçin.")
            return
        if not messagebox.askyesno(
                "Emin misiniz?", f"{disk}\n\nÜzerindeki HER ŞEY silinecek ve {rota} yazılacak."):
            return
        self.calisiyor = True
        self.dugme["state"] = "disabled"
        self.cubuk["value"] = 0
        self.durum["text"] = "Başlıyor..."
        komut = ["pkexec", "/bin/bash", str(DIR / "yaz.sh"), self.diskler[disk], self.rotalar[rota],
                 self.imaj.get()]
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
