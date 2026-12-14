#include <Arduino.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <time.h>

#include "configuracao.h"
#include "ecra.h"
#include "estado.h"

#if MQTT_TLS
#include <WiFiClientSecure.h>
#endif

#if MQTT_TLS
static WiFiClientSecure clienteRede;
#else
static WiFiClient clienteRede;
#endif
static PubSubClient mqtt(clienteRede);

static char topicoEcra[64];
static char topicoEvento[72];
static char idCliente[48];

static EstadoSala estado{};
static bool temEstado = false;
static uint32_t recebidoEmMs = 0;

static EventoSala evento{};
static bool mostrarEvento = false;
static uint32_t eventoAteMs = 0;

static bool redesenhar = true;
static bool qrValidoMostrado = false;
static Ligacao ligacaoMostrada = Ligacao::SemWifi;
static bool avisoMostrado = false;

static uint32_t proximaTentativaWifi = 0;
static uint32_t proximaTentativaMqtt = 0;
static uint32_t esperaMqttMs = 2000;
static uint32_t ledAteMs = 0;
static bool mqttConfigurado = true;
static bool avisoRelogioNaoSincronizado = false;

static const uint32_t DURACAO_EVENTO_MS = 6000;
static const uint32_t IDADE_MAXIMA_SEM_RELOGIO_MS = 240000;
static const time_t MARGEM_EXPIRACAO_S = 15;

static void escreverLed(int pino, bool aceso) {
  if (pino < 0) return;
  digitalWrite(pino, (aceso != (LED_ATIVO_BAIXO != 0)) ? HIGH : LOW);
}

static void apagarSinais() {
  escreverLed(LED_OK_PIN, false);
  escreverLed(LED_ERRO_PIN, false);
  if (BUZZER_PIN >= 0) digitalWrite(BUZZER_PIN, LOW);
}

static void sinalizar(bool ok) {
  escreverLed(ok ? LED_OK_PIN : LED_ERRO_PIN, true);
  if (BUZZER_PIN >= 0) digitalWrite(BUZZER_PIN, HIGH);
  ledAteMs = millis() + (ok ? 300 : 900);
}

static void prepararPinos() {
  const int pinos[] = {LED_OK_PIN, LED_ERRO_PIN, LED_DESLIGAR_PIN};
  for (int pino : pinos) {
    if (pino >= 0) {
      pinMode(pino, OUTPUT);
      escreverLed(pino, false);
    }
  }
  if (BUZZER_PIN >= 0) {
    pinMode(BUZZER_PIN, OUTPUT);
    digitalWrite(BUZZER_PIN, LOW);
  }
}

static bool relogioAcertado() { return time(nullptr) > 1700000000; }

static bool qrAindaValido() {
  if (!temEstado) return false;
  time_t expira;
  if (relogioAcertado() && converterDataHora(estado.expiraEm, expira)) {
    return time(nullptr) < expira - MARGEM_EXPIRACAO_S;
  }
  return millis() - recebidoEmMs < IDADE_MAXIMA_SEM_RELOGIO_MS;
}

static Ligacao ligacaoAtual() {
  if (WiFi.status() != WL_CONNECTED) return Ligacao::SemWifi;
  if (!mqtt.connected()) return Ligacao::SemMqtt;
  return Ligacao::Ligado;
}

static void aoReceber(char *topico, uint8_t *dados, unsigned int tamanho) {
  if (strcmp(topico, topicoEcra) == 0) {
    EstadoSala novo;
    if (!interpretarEstado(dados, tamanho, SALA_ID, novo)) {
      Serial.println("Estado da sala ignorado: JSON invalido ou de outra sala");
      return;
    }
    if (!temEstado || !mesmoConteudo(novo, estado)) redesenhar = true;
    estado = novo;
    temEstado = true;
    recebidoEmMs = millis();
    Serial.printf("Estado: %s, QR expira em %s\n", nomeSituacao(estado.situacao), estado.expiraEm);
  } else if (strcmp(topico, topicoEvento) == 0) {
    if (!interpretarEvento(dados, tamanho, evento)) return;
    mostrarEvento = true;
    eventoAteMs = millis() + DURACAO_EVENTO_MS;
    desenharEvento(evento);
    sinalizar(evento.ok);
    Serial.printf("Evento: %s\n", evento.mensagem);
  }
}

static void tratarWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  if ((int32_t)(millis() - proximaTentativaWifi) < 0) return;
  Serial.println("A ligar ao Wi-Fi...");
  WiFi.disconnect();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  proximaTentativaWifi = millis() + 15000;
}

static void tratarMqtt() {
  if (!mqttConfigurado) return;
#if MQTT_TLS
  if (!relogioAcertado()) {
    if (!avisoRelogioNaoSincronizado) {
      Serial.println("A aguardar sincronizacao NTP antes de validar TLS MQTT.");
      avisoRelogioNaoSincronizado = true;
    }
    return;
  }
#endif
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if ((int32_t)(millis() - proximaTentativaMqtt) < 0) return;
  Serial.printf("A ligar ao broker %s:%d...\n", MQTT_HOST, MQTT_PORT);
  bool ligado = mqtt.connect(idCliente, MQTT_USER, MQTT_PASSWORD);
  if (ligado) {
    mqtt.subscribe(topicoEcra, 1);
    mqtt.subscribe(topicoEvento, 1);
    esperaMqttMs = 2000;
    redesenhar = true;
    Serial.println("Ligado ao broker");
  } else {
    Serial.printf("Falha no broker (estado %d)\n", mqtt.state());
#if MQTT_TLS
    char erroTls[128] = {};
    int codigoTls = clienteRede.lastError(erroTls, sizeof(erroTls));
    Serial.printf("Falha TLS (%d): %s; epoch=%lld\n", codigoTls, erroTls,
                  static_cast<long long>(time(nullptr)));
#endif
    esperaMqttMs = esperaMqttMs < 30000 ? esperaMqttMs * 2 : 30000;
  }
  proximaTentativaMqtt = millis() + esperaMqttMs;
}

static void atualizarEcra() {
  if (mostrarEvento) {
    if ((int32_t)(millis() - eventoAteMs) < 0) return;
    mostrarEvento = false;
    redesenhar = true;
  }
  Ligacao ligacao = ligacaoAtual();
  if (!temEstado) {
    if (avisoMostrado && ligacao == ligacaoMostrada && !redesenhar) return;
    char sala[24];
    snprintf(sala, sizeof(sala), "Sala %d", SALA_ID);
    if (ligacao == Ligacao::SemWifi) {
      desenharAviso(sala, "A ligar ao Wi-Fi...", WIFI_SSID);
    } else if (ligacao == Ligacao::SemMqtt) {
      desenharAviso(sala, "A ligar ao servidor...", MQTT_HOST);
    } else {
      desenharAviso(sala, "Ligado. A aguardar o estado da sala...", "");
    }
    avisoMostrado = true;
    ligacaoMostrada = ligacao;
    redesenhar = false;
    return;
  }
  bool qrValido = qrAindaValido();
  if (!redesenhar && qrValido == qrValidoMostrado && ligacao == ligacaoMostrada) return;
  desenharSala(estado, qrValido, ligacao);
  qrValidoMostrado = qrValido;
  ligacaoMostrada = ligacao;
  redesenhar = false;
}

void setup() {
  Serial.begin(115200);
  prepararPinos();
  iniciarEcra();

  snprintf(topicoEcra, sizeof(topicoEcra), "studyspot/salas/%d/ecra", SALA_ID);
  snprintf(topicoEvento, sizeof(topicoEvento), "studyspot/salas/%d/ecra/evento", SALA_ID);
  uint64_t chip = ESP.getEfuseMac();
  snprintf(idCliente, sizeof(idCliente), "studyspot-ecra-%d-%04X%08X", SALA_ID, (uint16_t)(chip >> 32),
           (uint32_t)chip);

  WiFi.mode(WIFI_STA);
  char nomeRede[32];
  snprintf(nomeRede, sizeof(nomeRede), "studyspot-sala-%d", SALA_ID);
  WiFi.setHostname(nomeRede);
  WiFi.setAutoReconnect(true);

  configTzTime(FUSO_HORARIO, SERVIDOR_NTP, "time.google.com");

#if MQTT_TLS
  if (strlen(MQTT_CA_CERT) > 0) {
    clienteRede.setCACert(MQTT_CA_CERT);
  } else {
    mqttConfigurado = false;
    Serial.println("Configuracao MQTT invalida: falta o certificado CA.");
  }
#endif
  if (strlen(MQTT_USER) == 0 || strlen(MQTT_PASSWORD) == 0) {
    mqttConfigurado = false;
    Serial.println("Configuracao MQTT invalida: faltam as credenciais.");
  }
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(2048);
  mqtt.setKeepAlive(30);
  mqtt.setSocketTimeout(5);
  mqtt.setCallback(aoReceber);

  Serial.printf("StudySpot: ecra da sala %d\n", SALA_ID);
}

void loop() {
  tratarWifi();
  tratarMqtt();
  mqtt.loop();
  if (ledAteMs && (int32_t)(millis() - ledAteMs) >= 0) {
    apagarSinais();
    ledAteMs = 0;
  }
  atualizarEcra();
  delay(20);
}
