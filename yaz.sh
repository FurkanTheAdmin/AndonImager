#!/bin/bash
# SD karta imaj yazar ve secilen rotayi kurar.
# Kullanim: sudo ./yaz.sh /dev/sda 1 [imaj-dosyasi | KOPYA]
# KOPYA: imaj yerine bu cihazin calisan sistemi karta kopyalanir
set -euo pipefail

DIR=$(cd "$(dirname "$0")" && pwd)
DEV=${1:-}
NO=${2:-}
MNT=""

hata() { echo "HATA: $*"; exit 1; }
adim() { echo "ADIM: $*"; }

temizle() {
    [ -n "$MNT" ] || return 0
    umount -R "$MNT" 2>/dev/null || umount -R -l "$MNT" 2>/dev/null || true
    rmdir "$MNT" 2>/dev/null || true
}
trap temizle EXIT

ayar() { # ayar DOSYA ANAHTAR
    sed -n "s/^$2=//p" "$1" | head -n1 | tr -d '\r'
}

# --- Kontroller ---
[ "$(id -u)" = 0 ] || hata "sudo ile calistirin"
[ -b "$DEV" ] || hata "disk bulunamadi: $DEV"
[[ "$NO" =~ ^[0-9]+$ ]] || hata "rota numarasi sayi olmali: $NO"
[ "$(lsblk -dno TYPE "$DEV")" = disk ] || hata "$DEV bir disk degil"
for m in / /boot /boot/firmware; do
    src=$(findmnt -no SOURCE "$m" 2>/dev/null) || continue
    disk=$(lsblk -no PKNAME "$src" | head -n1)
    [ "/dev/$disk" != "$DEV" ] || hata "$DEV bu cihazin kendi diski!"
done

[ -f "$DIR/ayarlar.conf" ] || hata "ayarlar.conf yok (ayarlar.conf.ornek dosyasini kopyalayin)"
SIFRE=$(ayar "$DIR/ayarlar.conf" SIFRE)
WIFI_AD=$(ayar "$DIR/ayarlar.conf" WIFI_AD)
WIFI_SIFRE=$(ayar "$DIR/ayarlar.conf" WIFI_SIFRE)
SSH=$(ayar "$DIR/ayarlar.conf" SSH)
[ -n "$SIFRE" ] || hata "ayarlar.conf icinde SIFRE bos"

# ayarlar.conf icindeki adres onceliklidir (GitHub'a gitmez)
ANA_URL=$(ayar "$DIR/ayarlar.conf" ANA_URL)
[ -n "$ANA_URL" ] || ANA_URL=$(ayar "$DIR/rotalar.conf" ANA_URL)  # yedek
[ -n "$ANA_URL" ] || hata "ANA_URL yok"
[[ "$ANA_URL" != *ORNEK-SUNUCU* ]] || hata "ayarlar.conf icine ANA_URL yazin"

IMG=${3:-$(ls -t "$DIR"/imaj/*.img.xz "$DIR"/imaj/*.img 2>/dev/null | head -n1 || true)}
[ "$IMG" = KOPYA ] || [ -f "$IMG" ] || hata "imaj dosyasi (.img veya .img.xz) bulunamadi"

# --- Yazma ---
for p in $(lsblk -lnpo NAME "$DEV" | tail -n +2); do
    umount "$p" 2>/dev/null || true
done

# Masaustu yeni bolumleri hemen baglayabiliyor; birakip bolum tablosunu yeniden okut
bolumleri_okut() {
    local OKUNDU="" p
    sync
    for _ in 1 2 3 4 5 6; do
        udevadm settle
        for p in $(lsblk -lnpo NAME "$DEV" | tail -n +2); do
            umount "$p" 2>/dev/null || true
        done
        if blockdev --rereadpt "$DEV" 2>/dev/null; then OKUNDU=1; break; fi
        sleep 2
    done
    [ -n "$OKUNDU" ] || hata "kart mesgul, bolumler okunamadi. Karti cikarip takin ve tekrar deneyin"
    udevadm settle
    sleep 3
}

imaj_yaz() {
    adim "Imaj yaziliyor: $(basename "$IMG")"
    if [[ "$IMG" == *.xz ]]; then
        TOPLAM=$(xz --robot -l "$IMG" | awk '$1=="totals"{print $5}')
        AC=(xz -dc)
    else
        TOPLAM=$(stat -c %s "$IMG")
        AC=(cat)
    fi
    [ "$(blockdev --getsize64 "$DEV")" -ge "$TOPLAM" ] || hata "SD kart imaj icin kucuk"

    "${AC[@]}" "$IMG" \
        | dd of="$DEV" bs=4M iflag=fullblock conv=fsync status=progress 2>&1 \
        | stdbuf -oL tr '\r' '\n' \
        | awk -v t="$TOPLAM" '/bytes/ {printf "YUZDE: %d\n", $1*100/t; fflush()}'

    bolumleri_okut
}

kopya_yaz() {
    command -v rsync >/dev/null || hata "rsync kurulu degil"
    command -v chromium >/dev/null || command -v chromium-browser >/dev/null \
        || hata "bu cihazda Chromium yok, kopyalanamaz"
    local BOOTDIR=/boot/firmware ID P
    mountpoint -q "$BOOTDIR" || BOOTDIR=/boot

    adim "Kart hazirlaniyor"
    ID=$(od -An -N4 -tx4 /dev/urandom | tr -d ' ')
    wipefs -aq "$DEV"
    printf 'label: dos\nlabel-id: 0x%s\nstart=16384, size=1048576, type=c\ntype=83\n' "$ID" \
        | sfdisk -q "$DEV" >/dev/null
    bolumleri_okut
    P=($(lsblk -lnpo NAME "$DEV" | tail -n +2))
    [ "${#P[@]}" -ge 2 ] || hata "bolumler olusturulamadi"
    mkfs.vfat -F 32 -n bootfs "${P[0]}" >/dev/null
    mkfs.ext4 -q -F -L rootfs "${P[1]}"

    MNT=$(mktemp -d)
    mount "${P[1]}" "$MNT"

    local GEREKEN HARIC BOS HATALAR
    HARIC=$({ du -sxc -B1 /home /root /var/swap /var/cache/apt/archives /var/log/journal 2>/dev/null || true; } | tail -n1 | cut -f1)
    GEREKEN=$(( $(df -B1 --output=used / | tail -n1) - HARIC ))
    BOS=$(df -B1 --output=avail "$MNT" | tail -n1)
    [ "$BOS" -gt "$GEREKEN" ] \
        || hata "SD kart kucuk: sistem $((GEREKEN / 1000000000 + 1)) GB, kartta $((BOS / 1000000000)) GB yer var"

    adim "Bu cihazin sistemi kopyalaniyor"
    HATALAR=$(mktemp)
    # 24 = calisan sistemde kopyalarken silinen dosya, sorun degil
    { rsync -aHAXx --numeric-ids --no-inc-recursive --info=progress2 \
        --exclude='/home/*' --exclude='/root/*' --exclude='/root/.*' \
        --exclude='/tmp/*' --exclude='/var/tmp/*' --exclude='/var/swap' \
        --exclude='/var/cache/apt/archives/*.deb' --exclude='/var/log/journal/*' \
        --exclude='/etc/sudoers.d/andon-yazici' --exclude='/etc/ssh/ssh_host_*' \
        / "$MNT/" 2>"$HATALAR" || [ $? = 24 ]; } \
        | stdbuf -oL tr '\r' '\n' \
        | awk 'match($0, /[0-9]+%/) {p=substr($0, RSTART, RLENGTH-1); if (p!=o) {print "YUZDE: " p; o=p; fflush()}}' \
        || {
            head -n3 "$HATALAR" | cut -c1-160   # ilk satirlar asil nedeni soyler
            rm -f "$HATALAR"
            hata "kopyalama basarisiz (kartta kalan yer: $(df -h --output=avail "$MNT" | tail -n1 | tr -d ' '))"
        }
    rm -f "$HATALAR"

    mkdir -p "$MNT$BOOTDIR"
    mount "${P[0]}" "$MNT$BOOTDIR"
    rsync -rt "$BOOTDIR/" "$MNT$BOOTDIR/"

    # Yeni kart kendi bolumlerinden acilsin
    sed -i "s#root=[^ ]*#root=PARTUUID=$ID-02#" "$MNT$BOOTDIR/cmdline.txt"
    sed -i -E "s#^[^\# \t]+([ \t]+/[ \t])#PARTUUID=$ID-02\\1#; s#^[^\# \t]+([ \t]+$BOOTDIR[ \t])#PARTUUID=$ID-01\\1#" "$MNT/etc/fstab"

    # Her kartin kimligi farkli olsun
    : > "$MNT/etc/machine-id"
    ssh-keygen -A -f "$MNT" >/dev/null || echo "UYARI: SSH anahtari uretilemedi"

    temizle
    MNT=""
}

if [ "$IMG" = KOPYA ]; then
    kopya_yaz
else
    imaj_yaz
fi

# --- Ayarlar ---
adim "Rota $NO ayarlaniyor"
PARTS=($(lsblk -lnpo NAME "$DEV" | tail -n +2))
[ "${#PARTS[@]}" -ge 2 ] || hata "yazilan kartta bolumler bulunamadi"
BOOT=${PARTS[0]}
ROOT=${PARTS[1]}
umount "$BOOT" "$ROOT" 2>/dev/null || true

MNT=$(mktemp -d)
mount "$ROOT" "$MNT"
BOOTDIR=/boot/firmware
[ -d "$MNT$BOOTDIR" ] || BOOTDIR=/boot
mount "$BOOT" "$MNT$BOOTDIR"

echo "${ANA_URL}${NO}" > "$MNT$BOOTDIR/andon-url.txt"

install -m 755 "$DIR/kiosk/andon-kiosk.sh" "$MNT/usr/local/bin/andon-kiosk"
cat > "$MNT/etc/xdg/autostart/andon-kiosk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Andon Kiosk
Exec=/usr/local/bin/andon-kiosk
EOF

LIGHTDM="$MNT/etc/lightdm/lightdm.conf"
[ -f "$LIGHTDM" ] || hata "imaj masaustu surumu degil (Lite imaj kullanmayin)"

mount --bind /dev "$MNT/dev"
mount -t proc proc "$MNT/proc"
mount -t sysfs sys "$MNT/sys"

chroot "$MNT" /bin/sh -c 'command -v chromium || command -v chromium-browser' >/dev/null \
    || hata "imajda Chromium yok. Dosya: $(basename "$IMG") / $(head -n1 "$MNT/etc/rpi-issue" 2>/dev/null) $(grep -o 'stage[0-9]' "$MNT/etc/rpi-issue" 2>/dev/null)"

# Kullanici
chroot "$MNT" id andon >/dev/null 2>&1 || chroot "$MNT" useradd -m -s /bin/bash andon
if [ ! -d "$MNT/home/andon" ]; then
    cp -a "$MNT/etc/skel" "$MNT/home/andon"
    chroot "$MNT" chown -R andon:andon /home/andon
fi
for g in sudo video audio input render netdev plugdev; do
    chroot "$MNT" usermod -aG "$g" andon 2>/dev/null || true
done
printf 'andon:%s\n' "$SIFRE" | chroot "$MNT" chpasswd

# Otomatik giris
sed -i '/^autologin-user=/d' "$LIGHTDM"
sed -i '/^\[Seat:\*\]/a autologin-user=andon' "$LIGHTDM"

# Ilk acilis sihirbazini kapat
rm -f "$MNT/etc/xdg/autostart/piwiz.desktop"
ln -sf /dev/null "$MNT/etc/systemd/system/userconfig.service"
[ ! -d "$MNT/etc/cloud" ] || touch "$MNT/etc/cloud/cloud-init.disabled"

# Ekran kararmasin
chroot "$MNT" raspi-config nonint do_blanking 1 >/dev/null 2>&1 \
    || echo "UYARI: ekran karartma kapatilamadi"

# Cihaz adi
AD="andon-$NO"
echo "$AD" > "$MNT/etc/hostname"
sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t$AD/" "$MNT/etc/hosts"

if [ "$SSH" = evet ]; then
    chroot "$MNT" systemctl enable ssh >/dev/null 2>&1 || echo "UYARI: SSH acilamadi"
fi

# Wi-Fi
if [ -n "$WIFI_AD" ]; then
    NM="$MNT/etc/NetworkManager/system-connections/andon-wifi.nmconnection"
    cat > "$NM" <<EOF
[connection]
id=andon-wifi
type=wifi
autoconnect=true

[wifi]
ssid=$WIFI_AD
mode=infrastructure

[wifi-security]
key-mgmt=wpa-psk
psk=$WIFI_SIFRE

[ipv4]
method=auto
EOF
    chmod 600 "$NM"
    CMDLINE="$MNT$BOOTDIR/cmdline.txt"
    grep -q cfg80211.ieee80211_regdom "$CMDLINE" \
        || sed -i '1s/$/ cfg80211.ieee80211_regdom=TR/' "$CMDLINE"
    mkdir -p "$MNT/var/lib/NetworkManager"
    printf '[main]\nWirelessEnabled=true\n' > "$MNT/var/lib/NetworkManager/NetworkManager.state"
fi

adim "Kart kapatiliyor"
sync
temizle
MNT=""
# Masaustu bolumleri kendiliginden baglamis olabilir
for p in "${PARTS[@]}"; do
    umount "$p" 2>/dev/null || true
done
sync
echo "TAMAM: kart hazir ($AD -> ${ANA_URL}${NO})"
