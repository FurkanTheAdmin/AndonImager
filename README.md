# Andon SD Kart Yazıcı

Raspberry Pi üzerinde çalışır. Rota seçilir, SD karta yazılır; kart andon ekranına
takılınca Chromium kiosk modda o rotanın adresiyle açılır.

## Kurulum (yazıcı istasyonunda, bir kez)

Raspberry Pi OS **masaüstü** sürümü gerekir.

    git clone https://github.com/FurkanTheAdmin/AndonImager.git andon
    cd andon
    bash kur.sh

Sonra:

1. Ayarlar ekranı (aşağıda): adres, rotalar, cihaz şifresi, gerekiyorsa Wi-Fi.
   **Kaydet**. Bunlar yalnızca istasyonda kalır (`ayarlar.conf`, `rotalar.local.conf`).
2. `imaj/` klasörüne resmi **Raspberry Pi OS with desktop** imajını (`.img.xz`) koyun.

### İmaj nasıl getirilir?

İstasyon yalnızca GitHub'a erişebildiği için: imajı internetli bir bilgisayarda
raspberrypi.com'dan indirin, GitHub'da bu reponun **Releases** bölümüne dosya olarak
yükleyin (dosya başına sınır 2 GB), istasyondan oradan indirin. İndirme engellenirse
USB bellekle kopyalayın. Masaüstü sürümünü seçin; "Lite" çalışmaz, "Full" büyüktür.

Andon cihazı eski bir model ise (Pi Zero, Pi 2) **32-bit** imaj kullanın.

## Kaynak: cihazın kopyası ya da imaj

Varsayılan olarak istasyonun **kendi sistemi** karta kopyalanır (imaj dosyası gerekmez,
istasyonda Chromium kurulu olmalıdır). Kullanıcı klasörleri ve yazıcı uygulaması
kopyalanmaz. Ayarlardaki kutu kaldırılırsa `imaj/` klasöründeki dosya yazılır.

## Kullanım (operatör)

İstasyon açılınca uygulama tam ekran gelir.

1. SD kartı takın.
2. Rotaya dokunun, **YAZ**'a dokunun.
3. **HAZIR** yazınca kartı alın.

## Ayarlar (sorumlu)

**ROTA SEÇİN** başlığına 3 saniye basılı tutun (klavye gerekir). Uygulamadan çıkmak
için `Esc`.

## Sonradan rota değiştirmek

SD kartı herhangi bir bilgisayara takın, boot bölümündeki `andon-url.txt` dosyasındaki
adresi düzenleyin.

## Güncelleme

    git pull

Arayüzden kaydedilen ayarlar ve `imaj/` güncellemeden etkilenmez.
