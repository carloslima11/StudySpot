#include "ecra.h"

#include <TFT_eSPI.h>
#include <stdio.h>
#include <string.h>

#include "configuracao.h"
#include "qrcodegen.h"

static TFT_eSPI tft;

static const uint16_t COR_PAPEL = 0xF79D;
static const uint16_t COR_TINTA = 0x10A2;
static const uint16_t COR_LIMA = 0xDFAB;
static const uint16_t COR_AMBAR = 0xFDE0;
static const uint16_t COR_CINZA = 0x8410;
static const uint16_t COR_VERDE = 0x2DA6;
static const uint16_t COR_VERMELHO = 0xC104;

static const int MARGEM = 6;
static const int ZONA_SILENCIO = 2;

static uint8_t qrTemporario[qrcodegen_BUFFER_LEN_FOR_VERSION(12)];
static uint8_t qrCodigo[qrcodegen_BUFFER_LEN_FOR_VERSION(12)];

static bool ecraGrande() { return tft.height() >= 200; }

static int alturaCabecalho() { return ecraGrande() ? 34 : 22; }

static int escreverLinhas(const char *texto, int x, int y, int largura, uint8_t fonte, uint16_t cor,
                          uint16_t fundo = COR_PAPEL) {
  tft.setTextFont(fonte);
  tft.setTextColor(cor, fundo);
  tft.setTextDatum(TL_DATUM);
  int alturaLinha = tft.fontHeight(fonte) + 2;
  char linha[64] = "";
  char palavra[64];
  const char *p = texto;
  while (*p) {
    while (*p == ' ') p++;
    size_t n = 0;
    while (p[n] && p[n] != ' ' && n < sizeof(palavra) - 1) n++;
    if (n == 0) break;
    memcpy(palavra, p, n);
    palavra[n] = '\0';
    p += n;
    char tentativa[128];
    snprintf(tentativa, sizeof(tentativa), "%s%s%s", linha, linha[0] ? " " : "", palavra);
    if (linha[0] && tft.textWidth(tentativa, fonte) > largura) {
      tft.drawString(linha, x, y, fonte);
      y += alturaLinha;
      strncpy(linha, palavra, sizeof(linha) - 1);
      linha[sizeof(linha) - 1] = '\0';
    } else {
      strncpy(linha, tentativa, sizeof(linha) - 1);
      linha[sizeof(linha) - 1] = '\0';
    }
  }
  if (linha[0]) {
    tft.drawString(linha, x, y, fonte);
    y += alturaLinha;
  }
  return y;
}

static void desenharCabecalho(const char *nome, Situacao situacao) {
  uint16_t fundo = COR_CINZA;
  uint16_t letra = COR_PAPEL;
  if (situacao == Situacao::Livre) {
    fundo = COR_LIMA;
    letra = COR_TINTA;
  } else if (situacao == Situacao::AguardaCheckin) {
    fundo = COR_AMBAR;
    letra = COR_TINTA;
  } else if (situacao == Situacao::Ocupada) {
    fundo = COR_TINTA;
    letra = COR_PAPEL;
  }
  int altura = alturaCabecalho();
  uint8_t fonte = ecraGrande() ? 4 : 2;
  tft.fillRect(0, 0, tft.width(), altura, fundo);
  tft.setTextColor(letra, fundo);
  tft.setTextDatum(ML_DATUM);
  tft.drawString(nome, MARGEM, altura / 2, fonte);
  tft.setTextDatum(MR_DATUM);
  tft.drawString(nomeSituacao(situacao), tft.width() - MARGEM, altura / 2, 2);
}

static bool desenharQr(const char *texto, int x, int y, int lado) {
  bool ok = qrcodegen_encodeText(texto, qrTemporario, qrCodigo, qrcodegen_Ecc_LOW, qrcodegen_VERSION_MIN, 12,
                                 qrcodegen_Mask_AUTO, true);
  if (!ok) return false;
  int modulos = qrcodegen_getSize(qrCodigo);
  int total = modulos + 2 * ZONA_SILENCIO;
  int escala = lado / total;
  if (escala < 1) return false;
  int tamanho = total * escala;
  int x0 = x + (lado - tamanho) / 2;
  int y0 = y + (lado - tamanho) / 2;
  tft.fillRect(x0, y0, tamanho, tamanho, TFT_WHITE);
  for (int linha = 0; linha < modulos; linha++) {
    for (int coluna = 0; coluna < modulos; coluna++) {
      if (qrcodegen_getModule(qrCodigo, coluna, linha)) {
        tft.fillRect(x0 + (coluna + ZONA_SILENCIO) * escala, y0 + (linha + ZONA_SILENCIO) * escala, escala, escala,
                     TFT_BLACK);
      }
    }
  }
  return true;
}

static void desenharSemQr(int x, int y, int lado, const char *motivo) {
  tft.drawRect(x, y, lado, lado, COR_CINZA);
  escreverLinhas(motivo, x + MARGEM, y + lado / 2 - 10, lado - 2 * MARGEM, 2, COR_CINZA);
}

void iniciarEcra() {
  tft.init();
  tft.setRotation(ECRA_ROTACAO);
  tft.fillScreen(COR_PAPEL);
}

void desenharAviso(const char *titulo, const char *linha1, const char *linha2) {
  tft.fillScreen(COR_PAPEL);
  int y = ecraGrande() ? 40 : 16;
  int largura = tft.width() - 2 * MARGEM;
  y = escreverLinhas(titulo, MARGEM, y, largura, ecraGrande() ? 4 : 2, COR_TINTA);
  y += 6;
  if (linha1 && linha1[0]) y = escreverLinhas(linha1, MARGEM, y, largura, 2, COR_TINTA);
  if (linha2 && linha2[0]) escreverLinhas(linha2, MARGEM, y, largura, 2, COR_CINZA);
}

void desenharSala(const EstadoSala &estado, bool qrValido, Ligacao ligacao) {
  tft.fillScreen(COR_PAPEL);
  desenharCabecalho(estado.nome, estado.situacao);

  int topo = alturaCabecalho() + MARGEM;
  int rodape = ecraGrande() ? 14 : 10;
  int disponivel = tft.height() - topo - rodape - MARGEM;
  int maximo = tft.width() * 58 / 100;
  int lado = disponivel < maximo ? disponivel : maximo;

  if (!qrValido) {
    desenharSemQr(MARGEM, topo, lado, "QR expirado. A aguardar o servidor.");
  } else if (!desenharQr(estado.url, MARGEM, topo, lado)) {
    desenharSemQr(MARGEM, topo, lado, "Endereco demasiado longo para o ecra.");
  }

  int x = MARGEM + lado + MARGEM;
  int largura = tft.width() - x - MARGEM;
  int y = topo;
  char linha[64];

  if (estado.situacao == Situacao::Ocupada) {
    snprintf(linha, sizeof(linha), "Sala em uso ate as %s.", estado.reserva.fim);
    y = escreverLinhas(linha, x, y, largura, 2, COR_TINTA);
  } else if (estado.situacao == Situacao::AguardaCheckin) {
    y = escreverLinhas("Reserva a comecar. Le o QR com o telemovel para fazer check-in.", x, y, largura, 2,
                       COR_TINTA);
  } else {
    y = escreverLinhas("Para fazer check-in, le o QR com o telemovel.", x, y, largura, 2, COR_TINTA);
  }
  y += 4;

  if (estado.reserva.existe) {
    snprintf(linha, sizeof(linha), "Agora: %s-%s", estado.reserva.inicio, estado.reserva.fim);
    y = escreverLinhas(linha, x, y, largura, 2, COR_TINTA);
  }
  if (estado.proxima.existe) {
    snprintf(linha, sizeof(linha), "Seguinte: %s-%s", estado.proxima.inicio, estado.proxima.fim);
    y = escreverLinhas(linha, x, y, largura, 2, COR_TINTA);
  }
  if (estado.capacidade > 0) {
    snprintf(linha, sizeof(linha), "%d lugares", estado.capacidade);
    escreverLinhas(linha, x, y, largura, 2, COR_CINZA);
  }

  const char *estadoLigacao = "Ligado ao servidor";
  uint16_t corLigacao = COR_VERDE;
  if (ligacao == Ligacao::SemWifi) {
    estadoLigacao = "Sem Wi-Fi: a tentar de novo";
    corLigacao = COR_VERMELHO;
  } else if (ligacao == Ligacao::SemMqtt) {
    estadoLigacao = "Sem ligacao ao broker: a tentar de novo";
    corLigacao = COR_VERMELHO;
  }
  tft.setTextColor(corLigacao, COR_PAPEL);
  tft.setTextDatum(BL_DATUM);
  tft.drawString(estadoLigacao, MARGEM, tft.height() - 2, 1);
}

void desenharEvento(const EventoSala &evento) {
  uint16_t fundo = evento.ok ? COR_LIMA : COR_VERMELHO;
  uint16_t letra = evento.ok ? COR_TINTA : COR_PAPEL;
  tft.fillScreen(fundo);
  tft.setTextColor(letra, fundo);
  tft.setTextDatum(MC_DATUM);
  int meio = tft.height() / 2;
  tft.drawString(evento.ok ? "CHECK-IN FEITO" : "CHECK-IN RECUSADO", tft.width() / 2, meio - 20,
                 ecraGrande() ? 4 : 2);
  int y = escreverLinhas(evento.mensagem, MARGEM, meio, tft.width() - 2 * MARGEM, 2, letra, fundo);
  if (evento.fim[0]) {
    char linha[32];
    snprintf(linha, sizeof(linha), "Ate as %s", evento.fim);
    escreverLinhas(linha, MARGEM, y + 2, tft.width() - 2 * MARGEM, 2, letra, fundo);
  }
}
