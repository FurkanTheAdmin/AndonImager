#!/bin/bash
# Yazici istasyonunda bir kez calistirin: masaustune kisayol koyar.
set -e
DIR=$(cd "$(dirname "$0")" && pwd)

mkdir -p "$DIR/imaj" "$HOME/Desktop" "$HOME/.local/share/applications"
[ -f "$DIR/ayarlar.conf" ] || cp "$DIR/ayarlar.conf.ornek" "$DIR/ayarlar.conf"

for hedef in "$HOME/Desktop" "$HOME/.local/share/applications"; do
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

echo "Kuruldu. Simdi: ayarlar.conf ve rotalar.conf dosyalarini doldurun, imaji imaj/ klasorune koyun."
