# Check-in IoT — ecrã ESP32 à porta da sala

## Fluxo

1. Cada instância do serviço de reservas publica, a cada 30 s, o estado de cada sala ativa em `studyspot/salas/<id>/ecra` (QoS 1, mensagem retida).
2. O ESP32 da sala subscreve esse tópico e mostra no ecrã o QR code do campo `url`, o nome da sala e o estado.
3. O estudante lê o QR com o telemóvel. Abre-se `https://<servidor>:8443/checkin/<id>?t=<token>`; se não tiver sessão, inicia sessão e volta à mesma página.
4. O estudante toca em "Fazer check-in". O cliente web chama `POST /api/reservas/checkin` com `sala_id` e `token`.
5. O serviço valida o token (HMAC-SHA256 com `CHECKIN_SEGREDO`, sala certa, não expirado) e procura uma reserva confirmada desse estudante nessa sala, entre 15 minutos antes do início e o fim.
6. Com sucesso, publica um evento em `studyspot/salas/<id>/ecra/evento` e republica o estado da sala, que passa a `ocupada`.

O token muda a cada 30 s e é válido durante mais 5 minutos (tempo para iniciar sessão com TOTP). É determinístico por janela de tempo, por isso as duas instâncias publicam o mesmo valor sem coordenação. O ESP32 não guarda segredo nenhum: só mostra o que recebe.

## Contrato MQTT

Broker: `mosquitto`, porta 11883 no anfitrião (1883 dentro da rede Docker).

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
| LilyGO TTGO T-Display | `tdisplay` | ST7789 1,14", 240×135 |
| ESP32 DevKit + módulo ILI9341 SPI | `esp32dev_ili9341` | ILI9341 2,4"/2,8", ligado por fios |

O que o firmware faz:

- Liga-se ao Wi-Fi e ao broker e subscreve apenas `studyspot/salas/<SALA_ID>/ecra` e `.../ecra/evento`. Não publica nada;
- Desenha o QR do campo `url` com a maior escala que cabe (4 px por módulo no `cyd`), o nome da sala, uma faixa com o estado (livre a verde-lima, à espera de check-in a âmbar, ocupada a preto), a reserva atual, a seguinte e a capacidade;
- Só mostra o QR enquanto é válido: acerta o relógio por NTP (hora de Lisboa) e compara com `expira_em`. Assim, uma mensagem retida antiga (por exemplo, com o serviço de reservas parado) não mostra um QR expirado. Sem NTP, esconde o QR 4 minutos depois da última mensagem;
- No evento de check-in, mostra "CHECK-IN FEITO" durante 6 s e acende o LED verde (na `cyd`) ou o buzzer, se existir;
- Sem Wi-Fi ou sem broker, mostra o que falta e volta a tentar sozinho.

Configuração em `firmware/ecra_sala/include/config_ecra.h` (copiado de `config_ecra.example.h`, ignorado pelo Git): rede Wi-Fi, IP do computador com o Docker, porta 11883, número da sala e, quando o broker tiver autenticação, utilizador e palavra-passe.

Compilar e carregar: `pio run -t upload` dentro de `firmware/ecra_sala`. As três placas compilam sem erros (Arduino ESP32 2.0.17, PubSubClient 2.8, ArduinoJson 7.2.1, TFT_eSPI 2.5.43, QR Code generator da Nayuki 1.8.0).

## Configuração do servidor

| Variável (`.env`) | Uso |
|---|---|
| `MQTT_ATIVO=true` | Liga o cliente MQTT dos serviços de reservas |
| `CHECKIN_SEGREDO` | Chave HMAC dos tokens |
| `CHECKIN_URL_BASE` | Endereço que o telemóvel usa, por exemplo `https://192.168.1.50:8443` |
| `BIND_IP=0.0.0.0` | Publica as portas 8443, 8080 e 11883 na rede local, para o ESP32 e o telemóvel |
| `TAREFA_PERIODICA_ATIVA=true` | Liberta reservas sem check-in e realoca a lista de espera |

O projeto não inclui um painel web de administração dos ecrãs. O estado é publicado pelo serviço de reservas diretamente no tópico MQTT de cada sala.

## Segurança do broker

**Problema:** com `allow_anonymous true` e `BIND_IP=0.0.0.0`, qualquer dispositivo da rede pode ligar-se ao broker e publicar num tópico de ecrã. Os tokens continuam protegidos pelo HMAC (um ecrã falso não consegue gerar um QR válido), mas pode mostrar informação errada ou um QR que leve a outro sítio.

**Solução:** autenticação e listas de acesso (ACL) no Mosquitto, e TLS se a rede não for de confiança.

1. `mosquitto/mosquitto.conf`: `allow_anonymous false`, `password_file /mosquitto/config/passwords` e `acl_file /mosquitto/config/acl`;
2. Um utilizador por papel, criado com `mosquitto_passwd` (as palavras-passe ficam só no `.env` e no ficheiro de palavras-passe, nunca no Git):
   - `booking`: usado pelos dois serviços de reservas;
   - `ecra-sala-1`, `ecra-sala-2`, …: um por ESP32;
3. ACL com o mínimo de permissões:

   ```
   user booking
   topic readwrite studyspot/salas/#

   pattern read studyspot/salas/+/ecra
   pattern read studyspot/salas/+/ecra/evento
   ```

   Os ESP32 só podem ler; só o serviço de reservas pode publicar. Para prender cada ecrã à sua sala, usar uma linha por utilizador (`user ecra-sala-1` + `topic read studyspot/salas/1/ecra/#`);
4. No serviço de reservas, passar o utilizador e a palavra-passe ao cliente MQTT (`username_pw_set`) a partir de duas variáveis novas do `.env`;
5. No ESP32, preencher `MQTT_USER` e `MQTT_PASSWORD` em `config_ecra.h` (o firmware já os usa);
6. Opcional, TLS na porta 8883 do Mosquitto (`listener 8883`, `certfile`, `keyfile`) e, no ESP32, `MQTT_TLS 1` com o certificado da CA em `MQTT_CA_CERT`. Evita que as palavras-passe e as mensagens circulem em claro na rede.

## Limitações

- Enquanto a secção anterior não estiver aplicada, o broker aceita ligações anónimas.
- O certificado HTTPS é autoassinado, por isso o telemóvel mostra um aviso na primeira vez.
- Uma fotografia do QR enviada a quem não está na sala serve durante 5 minutos, mas só para quem tem uma reserva nessa sala e nesse horário.
