#!/bin/sh
set -eu

if [ -z "${MQTT_BOOKING_PASSWORD:-}" ]; then
    echo "Define MQTT_BOOKING_PASSWORD no .env antes de criar as palavras-passe MQTT." >&2
    exit 1
fi
if [ -z "${MQTT_SCREEN_PASSWORD:-}" ]; then
    echo "Define MQTT_SCREEN_PASSWORD no .env antes de criar as palavras-passe MQTT." >&2
    exit 1
fi
if [ -z "${MQTT_DEVICE_PASSWORD:-}" ]; then
    echo "Define MQTT_DEVICE_PASSWORD no .env antes de criar as palavras-passe MQTT." >&2
    exit 1
fi

passwords=/mosquitto/data/passwords
if [ -f "$passwords" ]; then
    mosquitto_passwd -b "$passwords" "${MQTT_BOOKING_USER:-booking}" "$MQTT_BOOKING_PASSWORD"
else
    mosquitto_passwd -c -b "$passwords" "${MQTT_BOOKING_USER:-booking}" "$MQTT_BOOKING_PASSWORD"
fi
mosquitto_passwd -b "$passwords" "${MQTT_DEVICE_USER:-dispositivo}" "$MQTT_DEVICE_PASSWORD"
mosquitto_passwd -b "$passwords" "${MQTT_SCREEN_USER:-ecra-sala-1}" "$MQTT_SCREEN_PASSWORD"
chown 1883:1883 "$passwords"
chmod 600 "$passwords"
