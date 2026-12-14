#pragma once

#if __has_include("config_ecra.h")
#include "config_ecra.h"
#else
#warning "Sem include/config_ecra.h: a usar include/config_ecra.example.h"
#include "config_ecra.example.h"
#endif

#ifndef LED_OK_PIN
#define LED_OK_PIN -1
#endif

#ifndef LED_ERRO_PIN
#define LED_ERRO_PIN -1
#endif

#ifndef LED_DESLIGAR_PIN
#define LED_DESLIGAR_PIN -1
#endif

#ifndef LED_ATIVO_BAIXO
#define LED_ATIVO_BAIXO 0
#endif

#ifndef BUZZER_PIN
#define BUZZER_PIN -1
#endif

#ifndef ECRA_ROTACAO
#define ECRA_ROTACAO 1
#endif

#ifndef MQTT_TLS
#define MQTT_TLS 1
#endif

#ifndef MQTT_CA_CERT
#define MQTT_CA_CERT ""
#endif

#ifndef FUSO_HORARIO
#define FUSO_HORARIO "WET0WEST,M3.5.0/1,M10.5.0"
#endif

#ifndef SERVIDOR_NTP
#define SERVIDOR_NTP "pool.ntp.org"
#endif
