#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    echo "Uso: $0 <IPv4_do_computador>" >&2
    exit 2
fi

ip=$1
case "$ip" in
    *[!0-9.]*|'')
        echo "O endereço tem de ser um IPv4." >&2
        exit 2
        ;;
esac

if ! command -v openssl >/dev/null 2>&1; then
    echo "É necessário instalar o OpenSSL." >&2
    exit 1
fi

dir="$(dirname "$0")/../.certs/mqtt"
mkdir -p "$dir"
umask 077

if [ -s "$dir/ca.key" ] && [ -s "$dir/ca.crt" ]; then
    echo "A reutilizar a CA MQTT local existente."
elif [ -e "$dir/ca.key" ] || [ -e "$dir/ca.crt" ]; then
    echo "A CA local está incompleta; não vou substituí-la automaticamente." >&2
    exit 1
else
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout "$dir/ca.key" -out "$dir/ca.crt" -days 3650 \
        -subj "/CN=StudySpot MQTT Local CA" \
        -addext "basicConstraints=critical,CA:TRUE" \
        -addext "keyUsage=critical,keyCertSign,cRLSign" \
        -addext "subjectKeyIdentifier=hash"
fi

openssl req -new -newkey rsa:2048 -nodes \
    -keyout "$dir/server.key" -out "$dir/server.csr" \
    -subj "/CN=mosquitto"
serial=$(openssl rand -hex 16)

cat > "$dir/server.ext" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
subjectAltName=DNS:mosquitto,DNS:localhost,DNS:$ip,IP:$ip
EOF

openssl x509 -req -in "$dir/server.csr" \
    -CA "$dir/ca.crt" -CAkey "$dir/ca.key" -set_serial "0x$serial" \
    -out "$dir/server.crt" -days 825 -sha256 \
    -extfile "$dir/server.ext"

chmod 600 "$dir/ca.key" "$dir/server.key"
chmod 644 "$dir/ca.crt" "$dir/server.crt"
rm -f "$dir/server.csr" "$dir/server.ext"

echo "Certificados gerados em .certs/mqtt (não os adicionar ao Git)."
