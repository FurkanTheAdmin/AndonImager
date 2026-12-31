#!/bin/bash
# Yazici istasyonunda bir kez (sudo YAZMADAN) calistirin.
set -e
DIR=$(cd "$(dirname "$0")" && pwd)

mkdir -p "$DIR/imaj" "$HOME/Desktop" "$HOME/.local/share/applications" "$HOME/.config/autostart"
[ -f "$DIR/ayarlar.conf" ] || cp "$DIR/ayarlar.conf.ornek" "$DIR/ayarlar.conf"

for hedef in "$HOME/Desktop" "$HOME/.local/share/applications" "$HOME/.config/autostart"; do
    cat > "$hedef/andon-yazici.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Andon Yazıcı
Exec=python3 "$DIR/yazici.py"
Icon=media-flash
Terminal=false
EOF
    chmod +x "$hedef/andon-yazici.desktop"
done

# Operatore sifre sorulmasin: yalnizca yaz.sh sifresiz yetkiyle calisir
KURAL=$(mktemp)
echo "$(id -un) ALL=(root) NOPASSWD: /bin/bash $DIR/yaz.sh *" > "$KURAL"
sudo visudo -cf "$KURAL" >/dev/null
sudo install -m 440 -o root -g root "$KURAL" /etc/sudoers.d/andon-yazici
rm -f "$KURAL"

echo "Kuruldu. Simdi: ayarlar.conf ve rotalar.conf dosyalarini doldurun, imaji imaj/ klasorune koyun."
