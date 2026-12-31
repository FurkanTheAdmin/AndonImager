# Andon SD Kart Yazıcı

Raspberry Pi üzerinde çalışır. Rota seçilir, SD karta yazılır; kart andon ekranına
takılınca Chromium kiosk modda o rotanın adresiyle açılır.

## Kurulum (yazıcı istasyonunda, bir kez)

Raspberry Pi OS **masaüstü** sürümü gerekir.

    git clone https://github.com/FurkanTheAdmin/AndonImager.git andon
    cd andon
    bash kur.sh

Sonra:

1. `rotalar.conf`: rota listesini doldurun.
2. `ayarlar.conf`: `ANA_URL`, andon cihazlarının şifresi, gerekiyorsa Wi-Fi.
   Repo herkese açık olduğu için gerçek adresi yalnızca bu dosyaya yazın.
3. `imaj/` klasörüne resmi **Raspberry Pi OS with desktop** imajını (`.img.xz`) koyun.

### İmaj nasıl getirilir?

İstasyon yalnızca GitHub'a erişebildiği için: imajı internetli bir bilgisayarda
raspberrypi.com'dan indirin, GitHub'da bu reponun **Releases** bölümüne dosya olarak
yükleyin (dosya başına sınır 2 GB), istasyondan oradan indirin. İndirme engellenirse
USB bellekle kopyalayın. Masaüstü sürümünü seçin; "Lite" çalışmaz, "Full" büyüktür.

Andon cihazı eski bir model ise (Pi Zero, Pi 2) **32-bit** imaj kullanın.

## Kullanım

Masaüstündeki **Andon Yazıcı** → rota seç → SD kartı seç → **YAZ**.
Yetki penceresi çıkarsa istasyon kullanıcısının şifresini girin.

Terminalden: `sudo ./yaz.sh /dev/sda 1`

## Sonradan rota değiştirmek

SD kartı herhangi bir bilgisayara takın, boot bölümündeki `andon-url.txt` dosyasındaki
adresi düzenleyin.

## Güncelleme

    git pull

`rotalar.conf` değişikliklerini GitHub'da yapın; istasyonda elle değiştirirseniz
`git pull` çakışabilir. `ayarlar.conf` ve `imaj/` güncellemeden etkilenmez.
