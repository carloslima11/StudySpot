#include "estado.h"

#include <ArduinoJson.h>
#include <stdio.h>
#include <string.h>

#include "texto.h"

static void copiar(char *destino, size_t tamanho, const char *origem) {
  strncpy(destino, origem ? origem : "", tamanho - 1);
  destino[tamanho - 1] = '\0';
}

static Situacao lerSituacao(const char *texto) {
  if (!texto) return Situacao::Desconhecida;
  if (strcmp(texto, "livre") == 0) return Situacao::Livre;
  if (strcmp(texto, "aguarda_checkin") == 0) return Situacao::AguardaCheckin;
  if (strcmp(texto, "ocupada") == 0) return Situacao::Ocupada;
  return Situacao::Desconhecida;
}

static void lerIntervalo(JsonVariantConst origem, Intervalo &destino) {
  destino.existe = origem.is<JsonObjectConst>();
  copiar(destino.inicio, sizeof(destino.inicio), destino.existe ? origem["inicio"].as<const char *>() : "");
  copiar(destino.fim, sizeof(destino.fim), destino.existe ? origem["fim"].as<const char *>() : "");
}

bool interpretarEstado(const uint8_t *dados, size_t tamanho, int salaEsperada, EstadoSala &estado) {
  JsonDocument doc;
  if (deserializeJson(doc, dados, tamanho)) return false;
  if (doc["sala_id"].as<int>() != salaEsperada) return false;
  const char *url = doc["url"].as<const char *>();
  if (!url || strlen(url) >= sizeof(estado.url)) return false;

  EstadoSala novo{};
  novo.salaId = salaEsperada;
  paraAscii(doc["sala"].as<const char *>(), novo.nome, sizeof(novo.nome));
  novo.capacidade = doc["capacidade"] | 0;
  novo.situacao = lerSituacao(doc["estado"].as<const char *>());
  copiar(novo.url, sizeof(novo.url), url);
  copiar(novo.expiraEm, sizeof(novo.expiraEm), doc["expira_em"].as<const char *>());
  novo.renovarSegundos = doc["renovar_em_segundos"] | 30;
  lerIntervalo(doc["reserva"], novo.reserva);
  novo.reservaComCheckin = novo.reserva.existe && (doc["reserva"]["check_in"] | false);
  lerIntervalo(doc["proxima"], novo.proxima);
  estado = novo;
  return true;
}

bool interpretarEvento(const uint8_t *dados, size_t tamanho, EventoSala &evento) {
  JsonDocument doc;
  if (deserializeJson(doc, dados, tamanho)) return false;
  const char *tipo = doc["tipo"].as<const char *>();
  if (!tipo || strcmp(tipo, "checkin") != 0) return false;
  EventoSala novo{};
  novo.ok = doc["ok"] | false;
  paraAscii(doc["mensagem"].as<const char *>(), novo.mensagem, sizeof(novo.mensagem));
  copiar(novo.fim, sizeof(novo.fim), doc["fim"].as<const char *>());
  evento = novo;
  return true;
}

bool converterDataHora(const char *texto, time_t &resultado) {
  if (!texto) return false;
  struct tm partes{};
  int ano, mes, dia, hora, minuto, segundo;
  if (sscanf(texto, "%4d-%2d-%2dT%2d:%2d:%2d", &ano, &mes, &dia, &hora, &minuto, &segundo) != 6) return false;
  partes.tm_year = ano - 1900;
  partes.tm_mon = mes - 1;
  partes.tm_mday = dia;
  partes.tm_hour = hora;
  partes.tm_min = minuto;
  partes.tm_sec = segundo;
  partes.tm_isdst = -1;
  resultado = mktime(&partes);
  return resultado != static_cast<time_t>(-1);
}

static bool mesmoIntervalo(const Intervalo &a, const Intervalo &b) {
  return a.existe == b.existe && strcmp(a.inicio, b.inicio) == 0 && strcmp(a.fim, b.fim) == 0;
}

bool mesmoConteudo(const EstadoSala &a, const EstadoSala &b) {
  return a.salaId == b.salaId && a.capacidade == b.capacidade && a.situacao == b.situacao &&
         a.reservaComCheckin == b.reservaComCheckin && strcmp(a.nome, b.nome) == 0 &&
         strcmp(a.url, b.url) == 0 && mesmoIntervalo(a.reserva, b.reserva) &&
         mesmoIntervalo(a.proxima, b.proxima);
}

const char *nomeSituacao(Situacao situacao) {
  switch (situacao) {
    case Situacao::Livre:
      return "LIVRE";
    case Situacao::AguardaCheckin:
      return "AGUARDA CHECK-IN";
    case Situacao::Ocupada:
      return "OCUPADA";
    default:
      return "SEM DADOS";
  }
}
