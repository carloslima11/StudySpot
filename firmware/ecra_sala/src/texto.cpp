#include "texto.h"

#include <stdint.h>

static char latin1ParaAscii(uint8_t c) {
  if (c >= 0xC0 && c <= 0xC5) return 'A';
  if (c == 0xC7) return 'C';
  if (c >= 0xC8 && c <= 0xCB) return 'E';
  if (c >= 0xCC && c <= 0xCF) return 'I';
  if (c == 0xD1) return 'N';
  if (c >= 0xD2 && c <= 0xD6) return 'O';
  if (c >= 0xD9 && c <= 0xDC) return 'U';
  if (c >= 0xE0 && c <= 0xE5) return 'a';
  if (c == 0xE7) return 'c';
  if (c >= 0xE8 && c <= 0xEB) return 'e';
  if (c >= 0xEC && c <= 0xEF) return 'i';
  if (c == 0xF1) return 'n';
  if (c >= 0xF2 && c <= 0xF6) return 'o';
  if (c >= 0xF9 && c <= 0xFC) return 'u';
  if (c == 0xAA) return 'a';
  if (c == 0xBA) return 'o';
  return '?';
}

void paraAscii(const char *origem, char *destino, size_t tamanho) {
  if (tamanho == 0) return;
  size_t j = 0;
  const uint8_t *s = reinterpret_cast<const uint8_t *>(origem ? origem : "");
  while (*s && j + 1 < tamanho) {
    uint8_t c = *s;
    if (c < 0x80) {
      destino[j++] = static_cast<char>(c);
      s++;
    } else if ((c & 0xE0) == 0xC0 && (s[1] & 0xC0) == 0x80) {
      uint8_t ponto = static_cast<uint8_t>(((c & 0x1F) << 6) | (s[1] & 0x3F));
      destino[j++] = (c <= 0xC3) ? latin1ParaAscii(ponto) : '?';
      s += 2;
    } else if ((c & 0xF0) == 0xE0 && (s[1] & 0xC0) == 0x80 && (s[2] & 0xC0) == 0x80) {
      bool traco = c == 0xE2 && s[1] == 0x80 && (s[2] == 0x93 || s[2] == 0x94);
      destino[j++] = traco ? '-' : '?';
      s += 3;
    } else {
      s++;
      while ((*s & 0xC0) == 0x80) s++;
      destino[j++] = '?';
    }
  }
  destino[j] = '\0';
}
