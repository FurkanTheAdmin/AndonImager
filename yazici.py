#!/usr/bin/env python3
"""Andon SD kart yazici (dokunmatik): rotaya dokun, onayla, karti al."""
import json
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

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


def kaynak():
    """KOPYA (bu cihazin sistemi) ya da imaj dosyasinin yolu."""
    if anahtar_deger(DIR / "ayarlar.conf").get("KAYNAK") == "imaj":
        return son_imaj()
    return "KOPYA"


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
    ZEMIN, MAVI, YESIL, KIRMIZI, GRI = "#101418", "#1565c0", "#2e7d32", "#c62828", "#455a64"

    def __init__(self):
        super().__init__()
        self.title("Andon SD Kart Yazıcı")
        self.configure(bg=self.ZEMIN)
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", lambda e: self.kapat())
        self.protocol("WM_DELETE_WINDOW", self.kapat)
        self.kuyruk = queue.Queue()
        self.calisiyor = False
        self.disk = None
        self.ekran = None
        self.ayar_penceresi = None
        self.ana_ekran()
        self.disk_izle()

    # --- ekran parcalari ---
    def yeni_ekran(self):
        if self.ekran:
            self.ekran.destroy()
        self.ekran = tk.Frame(self, bg=self.ZEMIN, padx=30, pady=20)
        self.ekran.pack(fill="both", expand=True)
        return self.ekran

    def yazi(self, metin, boyut=28, renk="white"):
        etiket = tk.Label(self.ekran, text=metin, bg=self.ZEMIN, fg=renk,
                          font=("DejaVu Sans", boyut, "bold"), wraplength=900)
        etiket.pack(pady=10)
        return etiket

    def buton(self, ust, metin, renk, komut, boyut=28):
        return tk.Button(ust, text=metin, command=komut, bg=renk, fg="white",
                         activebackground=renk, activeforeground="white", relief="flat",
                         font=("DejaVu Sans", boyut, "bold"), wraplength=400, pady=20)

    # --- ekranlar ---
    def ana_ekran(self):
        ekran = self.yeni_ekran()
        baslik = self.yazi("ROTA SEÇİN", 36)
        # Ayarlar operatorden gizli: basliga 3 saniye basili tutun
        baslik.bind("<ButtonPress-1>",
                    lambda e: setattr(self, "basili", self.after(3000, self.ayarlari_ac)))
        baslik.bind("<ButtonRelease-1>", lambda e: self.after_cancel(self.basili))
        self.kart_yazisi = self.yazi("", 20)
        self.kart_durumu()

        izgara = tk.Frame(ekran, bg=self.ZEMIN)
        izgara.pack(fill="both", expand=True)
        rotalar = rotalari_oku()
        sutun = 1 if len(rotalar) < 4 else 2 if len(rotalar) < 7 else 3
        for i, (ad, no) in enumerate(rotalar.items()):
            self.buton(izgara, ad, self.MAVI, lambda a=ad, n=no: self.onay_ekrani(a, n)).grid(
                row=i // sutun, column=i % sutun, sticky="nsew", padx=10, pady=10)
            izgara.rowconfigure(i // sutun, weight=1)
        for c in range(sutun):
            izgara.columnconfigure(c, weight=1, uniform="s")

    def onay_ekrani(self, ad, no):
        if not self.disk:
            return  # ust yazi zaten "SD kart takin" diyor
        ayarlar = anahtar_deger(DIR / "ayarlar.conf")
        if not ayarlar.get("SIFRE") or not kaynak():
            self.sonuc_ekrani(False, "Cihaz henüz hazır değil (ayarlar veya imaj eksik). "
                                     "Sorumluya haber verin.")
            return
        ekran = self.yeni_ekran()
        self.yazi(ad, 48)
        self.yazi("Karttaki her şey silinecek.", 24, "#ffb300")
        alt = tk.Frame(ekran, bg=self.ZEMIN)
        alt.pack(fill="both", expand=True, pady=20)
        self.buton(alt, "VAZGEÇ", self.GRI, self.ana_ekran, 36).pack(
            side="left", fill="both", expand=True, padx=10)
        self.buton(alt, "YAZ", self.YESIL, lambda: self.yazmaya_basla(ad, no), 36).pack(
            side="left", fill="both", expand=True, padx=10)

    def yazmaya_basla(self, ad, no):
        disk = self.disk
        if not disk:
            self.ana_ekran()
            return
        self.calisiyor = True
        self.yeni_ekran()
        self.yazi(f"{ad} yazılıyor", 40)
        self.yazi("Kartı ÇIKARMAYIN", 28, "#ffb300")
        self.cubuk = ttk.Progressbar(self.ekran, maximum=100)
        self.cubuk.pack(fill="x", pady=30, ipady=20)
        self.durum = self.yazi("Başlıyor...", 24)
        komut = ["sudo", "-n", "/bin/bash", str(DIR / "yaz.sh"), disk, no, kaynak()]
        threading.Thread(target=self.calistir, args=(komut,), daemon=True).start()
        self.after(200, self.izle)

    def calistir(self, komut):
        son = []
        try:
            p = subprocess.Popen(komut, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace")
            for satir in p.stdout:
                satir = satir.strip()
                if not satir.startswith("YUZDE: "):
                    son = (son + [satir])[-5:]
                self.kuyruk.put(("satir", satir))
            self.kuyruk.put(("bitti", (p.wait(), "\n".join(son))))
        except OSError as e:
            self.kuyruk.put(("bitti", (1, str(e))))

    def izle(self):
        while not self.kuyruk.empty():
            tur, veri = self.kuyruk.get()
            if tur == "bitti":
                self.calisiyor = False
                kod, son = veri
                self.sonuc_ekrani(kod == 0, son)
                return
            if veri.startswith("YUZDE: "):
                self.cubuk["value"] = int(veri[7:])
                self.durum["text"] = f"%{veri[7:]}"
            elif veri.startswith("ADIM: "):
                self.durum["text"] = veri[6:]
        self.after(200, self.izle)

    def sonuc_ekrani(self, basarili, ayrinti):
        ekran = self.yeni_ekran()
        if basarili:
            self.yazi("✔ HAZIR", 64, "#66bb6a")
            self.yazi("SD kartı alabilirsiniz", 36)
        else:
            self.yazi("✖ YAZILAMADI", 56, "#ef5350")
            self.yazi(ayrinti, 18)
        self.buton(ekran, "TAMAM", self.YESIL if basarili else self.KIRMIZI,
                   self.ana_ekran, 36).pack(side="bottom", fill="x")

    # --- SD kart takili mi ---
    def disk_izle(self):
        if not self.calisiyor:
            try:
                diskler = list(diskleri_bul().values())
            except (OSError, subprocess.CalledProcessError):
                diskler = []
            self.disk = diskler[0] if len(diskler) == 1 else None
            self.disk_sayisi = len(diskler)
            self.kart_durumu()
        self.after(2000, self.disk_izle)

    def kart_durumu(self):
        yazi = getattr(self, "kart_yazisi", None)
        if not yazi or not yazi.winfo_exists():
            return
        sayi = getattr(self, "disk_sayisi", 0)
        if sayi == 1:
            yazi.config(text="SD kart takılı ✔", fg="#66bb6a")
        elif sayi == 0:
            yazi.config(text="SD kartı takın", fg="#ffb300")
        else:
            yazi.config(text="Birden fazla USB disk takılı, sadece SD kart kalsın", fg="#ef5350")

    # --- ayarlar (sorumlu icin, klavye gerekir) ---
    def ayarlari_ac(self):
        if self.ayar_penceresi and self.ayar_penceresi.winfo_exists():
            return
        self.ayar_penceresi = pencere = tk.Toplevel(self)
        pencere.title("Ayarlar")
        pencere.transient(self)
        cerceve = ttk.Frame(pencere, padding=20)
        cerceve.pack(fill="both", expand=True)
        self.ayar_sekmesi(cerceve)
        ttk.Button(cerceve, text="Uygulamayı kapat", command=self.kapat).pack(fill="x", pady=(10, 0))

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

        self.kopya = tk.BooleanVar(value=ayarlar.get("KAYNAK") != "imaj")
        ttk.Checkbutton(cerceve, text="İmaj dosyası yerine bu cihazın kopyasını yaz",
                        variable=self.kopya).pack(anchor="w", pady=(0, 8))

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
        degerler["KAYNAK"] = "kopya" if self.kopya.get() else "imaj"
        degerler["SSH"] = "evet" if self.ssh.get() else "hayir"
        (DIR / "ayarlar.conf").write_text(
            "".join(f"{a}={d}\n" for a, d in degerler.items()), encoding="utf-8")
        (DIR / "rotalar.local.conf").write_text("\n".join(rotalar) + "\n", encoding="utf-8")
        messagebox.showinfo("Tamam", "Ayarlar kaydedildi.")
        self.ayar_penceresi.destroy()
        self.ana_ekran()
        return True

    def kapat(self):
        if not self.calisiyor:
            self.destroy()


if __name__ == "__main__":
    Uygulama().mainloop()
