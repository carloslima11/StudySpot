# Ecrã da sala — firmware ESP32

Firmware do dispositivo IoT à porta de cada sala. Liga-se ao Wi-Fi e ao broker MQTT do StudySpot, recebe o estado da sala em `studyspot/salas/<SALA_ID>/ecra` e mostra no ecrã o QR code de check-in, o nome da sala, o estado e as reservas. Quando o estudante faz check-in, recebe o evento em `studyspot/salas/<SALA_ID>/ecra/evento` e mostra a confirmação. O dispositivo só lê: não publica nada e não guarda o segredo dos tokens.

O fluxo completo e o formato das mensagens estão em `_documentacao/04_documentacao_tecnica/checkin_iot.md`.

## Placas suportadas

| Ambiente (`-e`) | Placa | Ecrã |
|---|---|---|
| `cyd` (por omissão) | ESP32-2432S028R ("Cheap Yellow Display") | ILI9341 2,8", 320×240, já integrado |
| `cyd_usbc` | ESP32-32E 2,8" com USB-C (E32R28T, vendida também pela Hosyond) | ILI9341V 2,8", 320×240, já integrado |
| `tdisplay` | LilyGO TTGO T-Display | ST7789 1,14", 240×135, já integrado |
| `esp32dev_ili9341` | ESP32 DevKit + módulo ILI9341 SPI (2,4" ou 2,8") | ligado por fios (tabela abaixo) |

Nas placas `cyd` e `cyd_usbc`, o LED RGB acende verde num check-in aceite e vermelho num recusado.

Para saber qual escolher: a placa com micro-USB e módulo ESP32-WROOM-32 é a `cyd`; a placa com USB-C e módulo ESP32-WROOM-32E é a `cyd_usbc` (LED vermelho no GPIO 22; o GPIO 4 liga o amplificador e fica desligado). Se o ecrã ficar branco ou com as cores trocadas, experimentar a outra.

### Ligações do `esp32dev_ili9341`

| Módulo ILI9341 | ESP32 DevKit |
|---|---|
| VCC | 3V3 |
| GND | GND |
| CS | GPIO 15 |
| RESET | GPIO 4 |
| DC | GPIO 2 |
| SDI (MOSI) | GPIO 23 |
| SCK | GPIO 18 |
| LED | 3V3 |
| SDO (MISO) | GPIO 19 |

Um buzzer ativo opcional liga a um GPIO livre (por exemplo 27) e ao GND; define `BUZZER_PIN` em `config_ecra.h`.

## Configuração

1. Copiar `include/config_ecra.example.h` para `include/config_ecra.h` (ignorado pelo Git);
2. Preencher:

| Constante | Valor |
|---|---|
| `WIFI_SSID`, `WIFI_PASSWORD` | Rede Wi-Fi (2,4 GHz) onde está o computador com o Docker |
| `MQTT_HOST` | IP desse computador na rede local (no Mac, identifica a interface Wi-Fi com `networksetup -listallhardwareports` e consulta-a com `ipconfig getifaddr <interface>`) |
| `MQTT_PORT` | `11883` (porta TLS publicada pelo Docker Compose) |
| `MQTT_USER`, `MQTT_PASSWORD` | `ecra-sala-1` e o valor de `MQTT_SCREEN_PASSWORD` no `.env` |
| `MQTT_TLS`, `MQTT_CA_CERT` | `1` e o conteúdo PEM de `.certs/mqtt/ca.crt` |
| `SALA_ID` | Número da sala (1 a 4 nas salas de teste) |

No `.env` do projeto, define as três palavras-passe MQTT; gera cada uma com `openssl rand -hex 32` apenas na configuração inicial. Para o ESP32 e o telemóvel chegarem ao servidor, mantém também `MQTT_ATIVO=true`, `CHECKIN_SEGREDO` preenchido, `BIND_IP=0.0.0.0` numa rede confiável e `CHECKIN_URL_BASE=https://<IP do computador>:8443`.

Antes de iniciar o Compose pela primeira vez:

1. Gera o certificado do broker para o IP atual do computador:
   `sh mosquitto/generate_tls_certs.sh <IP_DO_COMPUTADOR>`;
2. Cria o ficheiro de palavras-passe no volume Docker:
   `docker compose --profile mqtt-setup run --rm mosquitto-passwords`;
3. Copia a CA para `MQTT_CA_CERT` em `include/config_ecra.h` e define o utilizador/palavra-passe acima;
4. Inicia os serviços com `docker compose up -d --build`.

Os ficheiros de certificados ficam em `.certs/mqtt/` (ignorado pelo Git). O broker aceita apenas TLS na porta 11883 do anfitrião. O certificado valida o IP do computador e o nome interno `mosquitto`.

### Sempre que mudares a rede

O ESP32 e o telemóvel têm de conseguir comunicar com o computador pela mesma rede local. Usa Wi-Fi de 2,4 GHz; redes de convidados e alguns hotspots isolam os clientes. Não uses o mesmo telefone como hotspot e leitor do QR se esse hotspot não permitir acesso ao Mac.

1. Identifica a interface Wi-Fi ativa do computador; no macOS pode ser `en0`, `en1` ou outro:
   ```bash
   networksetup -listallhardwareports
   ipconfig getifaddr en1
   ```
   Substitui `en1` pela interface Wi-Fi identificada.
2. Em `include/config_ecra.h`, atualiza `WIFI_SSID`/`WIFI_PASSWORD` apenas se mudaram e atualiza `MQTT_HOST` para o IP atual. Não partilhes nem guardes as credenciais no Git.
3. No `.env`, atualiza `CHECKIN_URL_BASE` para `https://<IP_ATUAL>:8443` e mantém `BIND_IP=0.0.0.0` apenas numa rede confiável.
4. A partir da raiz do projeto, regenera os certificados e recria os serviços:
   ```bash
   # Substitui en1 pela interface Wi-Fi ativa no teu Mac.
   IP_ATUAL="$(ipconfig getifaddr en1)"
   sh mosquitto/generate_tls_certs.sh "$IP_ATUAL"
   mkcert -cert-file .certs/studyspot.pem \
     -key-file .certs/studyspot-key.pem "$IP_ATUAL" localhost 127.0.0.1
   docker compose run --rm mosquitto-certificates
   docker compose up -d --force-recreate mosquitto booking1 booking2 nginx
   ```
5. Se o Wi-Fi ou o IP mudou, fecha o monitor serial e volta a carregar o firmware; primeiro confirma a porta com `pio device list`:
   ```bash
   cd firmware/ecra_sala
   ../../.venv/bin/pio run -e cyd_usbc -t upload --upload-port /dev/cu.usbserial-XXX
   ```

O script MQTT reutiliza a CA existente: ao mudar apenas o IP, não precisas de alterar a CA ou a palavra-passe MQTT no firmware. Se apenas reiniciares o computador e os endereços não mudarem, inicia Docker Desktop e executa `docker compose up -d`, sem voltar a provisionar as palavras-passe.

## Compilar e carregar

Com o PlatformIO (`pip install platformio` no `.venv`, ou a extensão PlatformIO):

```bash
cd firmware/ecra_sala
pio run                          # compila para a placa cyd
pio run -e cyd_usbc              # placa com USB-C
pio run -e tdisplay              # outra placa
pio run -t upload                # compila e carrega pela USB
pio device monitor               # mensagens da placa (115200 baud)
```

Na primeira compilação o PlatformIO descarrega a plataforma ESP32 (Arduino 2.0.17) e as bibliotecas fixadas no `platformio.ini`: PubSubClient 2.8, ArduinoJson 7.2.1 e TFT_eSPI 2.5.43. O gerador de QR code (Nayuki, licença MIT) está incluído em `lib/qrcodegen`.

Se a placa não aparecer na USB no macOS, usar um cabo de dados (não só de carga) e confirmar com `ls /dev/cu.*`.

## Comportamento

- Sem Wi-Fi ou sem broker, o ecrã diz o que falta e o firmware tenta de novo sozinho (Wi-Fi a cada 15 s, broker com espera crescente até 30 s);
- Com TLS ativo, aguarda a sincronização NTP antes de ligar, para validar a validade do certificado;
- O QR só é mostrado enquanto é válido: com o relógio acertado por NTP compara com `expira_em`; sem NTP, esconde-o 4 minutos depois da última mensagem;
- O QR é gerado com correção de erros baixa e a maior escala que cabe no ecrã (4 px por módulo no `cyd`, 2 px no `tdisplay` para um endereço com IP);
- Acentos recebidos do servidor são convertidos para letras simples, porque as fontes do ecrã só têm ASCII.

## Verificação

Os quatro ambientes (`cyd`, `cyd_usbc`, `tdisplay` e `esp32dev_ili9341`) compilam sem erros nem avisos do código do projeto (Arduino ESP32 2.0.17), com e sem TLS. A leitura do JSON, a conversão de texto e a geração do QR foram testadas no computador. O `cyd_usbc` usa o mesmo código e só muda os pinos dos LED; a velocidade de upload está definida em 115200 baud.
