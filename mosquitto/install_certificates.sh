#!/bin/sh
set -eu

for name in ca.crt server.crt server.key; do
    if [ ! -s "/source/$name" ]; then
        echo "Certificado em falta: /source/$name" >&2
        exit 1
    fi
done
if [ ! -s /source-acl/acl ]; then
    echo "ACL em falta: /source-acl/acl" >&2
    exit 1
fi

cp /source/ca.crt /certs/ca.crt
cp /source/server.crt /certs/server.crt
cp /source/server.key /certs/server.key
cp /source-acl/acl /certs/acl
chown 1883:1883 /certs/ca.crt /certs/server.crt /certs/server.key /certs/acl
chmod 644 /certs/ca.crt /certs/server.crt
chmod 640 /certs/server.key
chmod 640 /certs/acl
