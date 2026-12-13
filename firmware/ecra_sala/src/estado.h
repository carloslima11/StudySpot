#pragma once

#include <stddef.h>
#include <stdint.h>
#include <time.h>

enum class Situacao : uint8_t { Livre, AguardaCheckin, Ocupada, Desconhecida };

struct Intervalo {
  bool existe;
  char inicio[6];
  char fim[6];
};

struct EstadoSala {
  int salaId;
  char nome[32];
  int capacidade;
  Situacao situacao;
  char url[256];
  char expiraEm[20];
  uint32_t renovarSegundos;
  Intervalo reserva;
  bool reservaComCheckin;
  Intervalo proxima;
};

struct EventoSala {
  bool ok;
  char mensagem[96];
  char fim[6];
};

bool interpretarEstado(const uint8_t *dados, size_t tamanho, int salaEsperada, EstadoSala &estado);
bool interpretarEvento(const uint8_t *dados, size_t tamanho, EventoSala &evento);
bool converterDataHora(const char *texto, time_t &resultado);
bool mesmoConteudo(const EstadoSala &a, const EstadoSala &b);
const char *nomeSituacao(Situacao situacao);
