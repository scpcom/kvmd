#!/bin/bash
set -euo pipefail

systemd-sysusers /usr/lib/sysusers.d/kvmd.conf /usr/lib/sysusers.d/kvmd-webterm.conf
systemd-tmpfiles --create /usr/lib/tmpfiles.d/kvmd.conf
mkdir -p /etc/kvmd/nginx/ssl /etc/kvmd/vnc/ssl /etc/sudoers.d /home/kvmd-webterm /data

if [ ! -s /etc/kvmd/nginx/ssl/server.key ] || [ ! -s /etc/kvmd/nginx/ssl/server.crt ]; then
    if [ -s /etc/kvm/server.key ] && [ -s /etc/kvm/server.crt ]; then
        ln -sf /etc/kvm/server.key /etc/kvmd/nginx/ssl/server.key
        ln -sf /etc/kvm/server.crt /etc/kvmd/nginx/ssl/server.crt
    else
        kvmd-gencert --do-the-thing
    fi
fi
if [ ! -s /etc/kvmd/vnc/ssl/server.key ] || [ ! -s /etc/kvmd/vnc/ssl/server.crt ]; then
    kvmd-gencert --do-the-thing --vnc
fi

if [ ! -e /usr/bin/nginx ]; then ln -s /usr/sbin/nginx /usr/bin/nginx; fi
if [ ! -e /usr/bin/iptables ]; then ln -s /usr/sbin/iptables /usr/bin/iptables; fi
if [ ! -e /usr/share/tessdata ]; then
    for tessdata in /usr/share/tesseract-ocr/*/tessdata; do
        [ -d "$tessdata" ] || continue
        ln -s "$tessdata" /usr/share/tessdata
        break
    done
fi

if [ ! -e /etc/sudoers.d/kvmd-webterm ]; then
    printf '%s\n' 'kvmd-webterm ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/kvmd-webterm
    chmod 440 /etc/sudoers.d/kvmd-webterm
fi
chown kvmd:kvmd /etc/kvmd/htpasswd /etc/kvmd/totp.secret
chown kvmd-ipmi:kvmd-ipmi /etc/kvmd/ipmipasswd
chown kvmd-vnc:kvmd-vnc /etc/kvmd/vncpasswd
chown kvmd-webterm:kvmd-webterm /home/kvmd-webterm
chmod 600 /etc/kvmd/htpasswd /etc/kvmd/ipmipasswd /etc/kvmd/vncpasswd
chmod 644 /etc/kvmd/totp.secret
usermod -a -G video,dialout,disk kvmd
for command in rw ro; do
    if [ ! -e "/usr/local/bin/$command" ]; then
        printf '#!/bin/sh\nexit 0\n' > "/usr/local/bin/$command"
        chmod 755 "/usr/local/bin/$command"
    fi
done

if [ -d /run/systemd/system ] && [ "$(stat -c %d:%i /)" = "$(stat -c %d:%i /proc/1/root/.)" ]; then
    udevadm control --reload-rules
    udevadm trigger
fi
