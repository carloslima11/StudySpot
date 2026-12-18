# Check-in IoT — ecrã ESP32 à porta da sala

## Fluxo

1. Cada instância do serviço de reservas publica, a cada 30 s, o estado de cada sala ativa em `studyspot/salas/<id>/ecra` (QoS 1, mensagem retida).
2. O ESP32 da sala subscreve esse tópico e mostra no ecrã o QR code do campo `url`, o nome da sala e o estado.
3. O estudante lê o QR com o telemóvel. Abre-se `https://<servidor>:8443/checkin/<id>?t=<token>`; se não tiver sessão, inicia sessão e volta à mesma página.
4. O estudante toca em "Fazer check-in". O cliente web chama `POST /api/reservas/checkin` com `sala_id` e `token`.
5. O serviço valida o token (HMAC-SHA256 com `CHECKIN_SEGREDO`, sala certa, não expirado) e procura uma reserva confirmada desse estudante nessa sala, entre 15 minutos antes do início e o fim.
6. Com sucesso, publica um evento em `studyspot/salas/<id>/ecra/evento` e o próximo ciclo publica o estado da sala como `ocupada`.

O token do ecrã é assinado com HMAC-SHA256, é determinístico por sala e janela de 30 s e expira cinco minutos após o fim dessa janela. As duas instâncias podem, por isso, publicar o mesmo valor sem coordenação. O ESP32 não guarda segredo nenhum: só mostra a URL recebida. Há também um QR de reserva (`SS1`) com validade de 2 minutos, usado pelo dispositivo de leitura simulado.

## Contrato MQTT

Broker: `mosquitto`, TLS obrigatório na porta 11883 do anfitrião e 8883 dentro da rede Docker. A autenticação e ACL restringem os tópicos por função.

`studyspot/salas/<id>/ecra` (retido, JSON):

```json
{
  "sala_id": 1,
  "sala": "Sala 1",
  "capacidade": 4,
  "estado": "livre | aguarda_checkin | ocupada",
  "url": "https://192.168.1.50:8443/checkin/1?t=SR1.1.20261202121100.06cd…",
  "expira_em": "2026-12-02T12:11:00",
  "renovar_em_segundos": 30,
  "reserva": {"inicio": "12:00", "fim": "13:00", "check_in": false},
  "proxima": {"inicio": "14:00", "fim": "15:00"},
  "atualizado_em": "2026-12-02T12:05:43"
}
```

`reserva` e `proxima` podem ser `null`. As horas estão na hora de Lisboa, sem fuso.

`studyspot/salas/<id>/ecra/evento` (não retido, JSON): `{"tipo": "checkin", "ok": true, "mensagem": "Check-in registado.", "fim": "13:00"}`. O ecrã pode mostrar uma confirmação durante alguns segundos.

## Dispositivo (firmware)

O código está em `firmware/ecra_sala/` (PlatformIO, Arduino para ESP32). Instruções completas no `README.md` dessa pasta.

| Placa | Ambiente | Ecrã |
|---|---|---|
| ESP32-2432S028R ("Cheap Yellow Display") | `cyd` (por omissão) | ILI9341 2,8", 320×240 |
| ESP32-32E 2,8" com USB-C (E32R28T/Hosyond) | `cyd_usbc` | ILI9341V 2,8", 320×240 |
| LilyGO TTGO T-Display | `tdisplay` | ST7789 1,14", 240×135 |
| ESP32 DevKit + módulo ILI9341 SPI | `esp32dev_ili9341` | ILI9341 2,4"/2,8", ligado por fios |

O que o firmware faz:

- Liga-se ao Wi-Fi e ao broker e subscreve apenas `studyspot/salas/<SALA_ID>/ecra` e `.../ecra/evento`. Não publica nada;
- Desenha o QR do campo `url` com a maior escala que cabe (4 px por módulo no `cyd`), o nome da sala, uma faixa com o estado (livre a verde-lima, à espera de check-in a âmbar, ocupada a preto), a reserva atual, a seguinte e a capacidade;
- Só mostra o QR enquanto é válido: acerta o relógio por NTP (hora de Lisboa) e compara com `expira_em`. Assim, uma mensagem retida antiga (por exemplo, com o serviço de reservas parado) não mostra um QR expirado. Sem NTP, esconde o QR 4 minutos depois da última mensagem;
- No evento de check-in, mostra "CHECK-IN FEITO" durante 6 s e acende o LED verde (na `cyd`) ou o buzzer, se existir;
- Sem Wi-Fi ou sem broker, mostra o que falta e volta a tentar sozinho.

Configuração em `firmware/ecra_sala/include/config_ecra.h` (copiado de `config_ecra.example.h`, ignorado pelo Git): rede Wi-Fi, IP do computador com o Docker, porta 11883, número da sala, utilizador/palavra-passe próprios e certificado da CA MQTT.

Compilar e carregar: `pio run -t upload` dentro de `firmware/ecra_sala`. Os quatro ambientes de placa compilam sem erros (Arduino ESP32 2.0.17, PubSubClient 2.8, ArduinoJson 7.2.1, TFT_eSPI 2.5.43, QR Code generator da Nayuki 1.8.0). O ambiente `cyd_usbc` usa velocidade de upload de 115200 baud.

## Configuração do servidor

| Variável (`.env`) | Uso |
|---|---|
| `MQTT_ATIVO=true` | Liga os clientes MQTT dos serviços de reservas e a publicação dos ecrãs |
| `CHECKIN_SEGREDO` | Chave HMAC dos tokens |
| `CHECKIN_URL_BASE` | Endereço que o telemóvel usa, por exemplo `https://192.168.1.50:8443` |
| `BIND_IP=0.0.0.0` | Publica as portas 8443, 8080 e 11883 na rede local, para o ESP32 e o telemóvel |
| `TAREFA_PERIODICA_ATIVA=true` | Ativa o ciclo periódico de libertação e realocação (60 s); o fallback do Compose é `false`, embora o `.env.example` proponha `true` |

O projeto não inclui um painel web de administração dos ecrãs. O estado é publicado pelo serviço de reservas diretamente no tópico MQTT de cada sala. As duas opções de ativação são independentes: MQTT pode publicar o ecrã sem ativar a tarefa de libertação automática.

## Segurança do broker

**Configuração aplicada:** o broker exige autenticação, restringe os tópicos por função através de ACL e aceita apenas TLS. O utilizador `booking` é usado pelos serviços de reservas, `ecra-sala-1` só pode ler os tópicos do ecrã da Sala 1 e `dispositivo` só pode publicar check-ins e ler os respetivos resultados. A chave privada e as palavras-passe não são guardadas no Git.

Para provisionar uma instalação local pela primeira vez:

1. Define `MQTT_BOOKING_PASSWORD`, `MQTT_SCREEN_PASSWORD` e `MQTT_DEVICE_PASSWORD` no `.env` (gera cada uma com `openssl rand -hex 32`);
2. Gera a CA e o certificado do broker com `sh mosquitto/generate_tls_certs.sh <IP_DO_COMPUTADOR>`;
3. Cria o ficheiro de palavras-passe com `docker compose --profile mqtt-setup run --rm mosquitto-passwords`;
4. Copia `.certs/mqtt/ca.crt` para `MQTT_CA_CERT` em `firmware/ecra_sala/include/config_ecra.h`;
5. Gera também o certificado HTTPS de desenvolvimento e inicia/recria os serviços:
   ```bash
   # Substitui en1 pela interface Wi-Fi ativa no teu Mac.
   IP_ATUAL="$(ipconfig getifaddr en1)"
   mkcert -cert-file .certs/studyspot.pem \
     -key-file .certs/studyspot-key.pem "$IP_ATUAL" localhost 127.0.0.1
   docker compose run --rm mosquitto-certificates
   docker compose up -d --build
   ```

O dispositivo QR simulado usa `MQTT_DEVICE_USER`, `MQTT_DEVICE_PASSWORD` e a CA em `.certs/mqtt/ca.crt`; exporta as duas variáveis antes de executar o script. Não voltes a criar as palavras-passe quando apenas mudares de rede.

## Mudança de rede/IP do computador

O ecrã, o computador e o telefone têm de comunicar pela mesma rede local. Usa Wi-Fi de 2,4 GHz para o ESP32. Um hotspot de telefone pode impedir que os clientes acedam uns aos outros; se o telefone que vai ler o QR também fornece o hotspot, usa um router ou um segundo hotspot.

Quando muda o IP do computador:

1. Identifica a interface Wi-Fi ativa no macOS e obtém o respetivo IP. O nome da interface pode ser `en0`, `en1` ou outro:
   ```bash
   networksetup -listallhardwareports
   ipconfig getifaddr en1
   ```
   Substitui `en1` pela interface Wi-Fi identificada.
2. Em `firmware/ecra_sala/include/config_ecra.h`, atualiza `MQTT_HOST`; atualiza `WIFI_SSID` e `WIFI_PASSWORD` apenas se a rede/credencial mudou. Não partilhes estes valores nem os adiciones ao Git.
3. No `.env`, mantém `BIND_IP=0.0.0.0` apenas numa rede confiável e define `CHECKIN_URL_BASE=https://<IP_ATUAL>:8443`.
4. A partir da raiz do repositório, gera certificados para o novo endereço. O script MQTT reutiliza a CA existente, pelo que o certificado da CA embutido no firmware não muda:
   ```bash
   # Substitui en1 pela interface Wi-Fi ativa no teu Mac.
   IP_ATUAL="$(ipconfig getifaddr en1)"
   sh mosquitto/generate_tls_certs.sh "$IP_ATUAL"
   mkcert -cert-file .certs/studyspot.pem \
     -key-file .certs/studyspot-key.pem "$IP_ATUAL" localhost 127.0.0.1
   ```
5. Instala o certificado MQTT e recria os serviços que publicam/consomem os endereços:
   ```bash
   docker compose run --rm mosquitto-certificates
   docker compose up -d --force-recreate mosquitto booking1 booking2 nginx
   ```
6. Se mudou o IP do broker ou o Wi-Fi, fecha o monitor serial, compila e carrega o firmware. Descobre a porta atual com `pio device list`:
   ```bash
   cd firmware/ecra_sala
   ../../.venv/bin/pio run -e cyd_usbc -t upload --upload-port /dev/cu.usbserial-XXX
   ```
7. Testa `https://<IP_ATUAL>:8443` no telefone. O certificado `mkcert` é local e não é confiado automaticamente por outros dispositivos; a rede também tem de permitir tráfego entre clientes.

Se apenas reiniciares o computador e o IP, Wi-Fi e certificados continuarem iguais, basta iniciar Docker Desktop e executar `docker compose up -d`; não alteres nem voltes a provisionar as credenciais MQTT.

## Limitações

- A CA local é autoassinada e deve ser instalada no firmware; não substituas a verificação do certificado por uma ligação insegura.
- O certificado HTTPS de desenvolvimento é local (`mkcert`); os telefones não confiam nele automaticamente. Para evitar o aviso, instala a CA local de forma segura no dispositivo ou usa uma CA confiável; não desatives a validação TLS.
- Uma fotografia do QR enviada a quem não está na sala serve durante 5 minutos, mas só para quem tem uma reserva nessa sala e nesse horário.
