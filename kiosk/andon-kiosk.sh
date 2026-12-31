#!/bin/bash
# Andon ekraninda calisir: adresi okur, Chromium'u kiosk modda acar.
# Adres, SD kartin boot bolumundeki andon-url.txt dosyasindadir.

for f in /boot/firmware/andon-url.txt /boot/andon-url.txt; do
    [ -f "$f" ] && URL=$(head -n1 "$f" | tr -d '\r\n') && break
done
[ -n "$URL" ] || exit 1

# X11 oturumunda ekranin kararmasini engelle
if [ -z "$WAYLAND_DISPLAY" ] && command -v xset >/dev/null; then
    xset s off -dpms s noblank
fi

BROWSER=$(command -v chromium || command -v chromium-browser) || exit 1

# Ag ve sunucu hazir olana kadar bekle (yoksa hata sayfasinda kalir)
until curl -k -s -o /dev/null --max-time 5 "$URL"; do
    sleep 3
done

# Chromium kapanirsa yeniden ac
while true; do
    "$BROWSER" --kiosk --noerrdialogs --disable-infobars --no-first-run \
        --disable-session-crashed-bubble --disable-features=Translate \
        --password-store=basic --user-data-dir="$HOME/.config/andon-chromium" "$URL"
    sleep 3
done
