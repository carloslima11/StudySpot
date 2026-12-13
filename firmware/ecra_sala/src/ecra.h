#pragma once

#include "estado.h"

enum class Ligacao : uint8_t { SemWifi, SemMqtt, Ligado };

void iniciarEcra();
void desenharAviso(const char *titulo, const char *linha1, const char *linha2);
void desenharSala(const EstadoSala &estado, bool qrValido, Ligacao ligacao);
void desenharEvento(const EventoSala &evento);
