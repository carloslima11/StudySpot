# Arquitetura do sistema — StudySpot

Estado documental: versão final, 17 de dezembro de 2026. `img_01.png` e `img_06.png` são figuras históricas das primeiras entregas; a topologia abaixo segue o `docker-compose.yml` atual.

![Arquitetura da 2.ª entrega](../02_imagens/img_06.png)

## Componentes

Os componentes correm em containers definidos em `docker-compose.yml`. Health checks e políticas de reinício são configurados por serviço; Patroni, etcd, HAProxy, Nginx e os clientes web não têm health check Compose.

| Componente | Serviço no Compose | Responsabilidade | Tecnologia | Instâncias |
|---|---|---|---|---|
| Nginx | `nginx` | Ponto de entrada, TLS, balanceamento e deteção passiva de falhas | Nginx (alpine) | 1 |
| Cliente web | `web`, `web2` | Páginas do estudante; chama as APIs pelo Nginx | Flask + Flask-Session + Gunicorn | 2 |
| Serviço de autenticação | `auth1`, `auth2` | Registo, TOTP, login em dois passos, sessões, logout | Python 3.12, FastAPI | 2 |
| Serviço de reservas | `booking1`, `booking2` | Salas, reservas, CSP, lista de espera, locks, QR e check-in | Python 3.12, FastAPI | 2 |
| HAProxy | `haproxy` | Encaminha ligações PostgreSQL para o líder Patroni e expõe estatísticas | HAProxy 3.2 | 1 |
| PostgreSQL HA | `patroni1`, `patroni2` | Nós PostgreSQL com modo síncrono e eleição/recuperação geridas por Patroni | PostgreSQL 18, Patroni | 2 |
| Quorum DCS | `etcd1`, `etcd2`, `etcd3` | Guarda o estado do cluster Patroni | etcd 3.7 | 3 |
| Redis | `redis` | Sessões, tentativas de login, sessões do cliente web, locks | Redis 7 | 1 |
| Broker MQTT | `mosquitto` | Estado dos ecrãs e eventos de check-in, com TLS e ACL | Eclipse Mosquitto 2 | 1 |
| Dispositivo de check-in | `backend/booking_service/scripts/dispositivo_qr.py` | Simula o leitor da porta: lê o QR e publica em MQTT | Python, paho-mqtt | N (simulado) |

Serviços auxiliares, que correm uma vez no arranque e terminam:

| Serviço | Função |
|---|---|
| `auth-migrate` | Aguarda que a base esteja acessível através de HAProxy e aplica as migrações Alembic no cluster Patroni |
| `mosquitto-certificates` | Instala os certificados e a ACL no volume do broker |

As tabelas do serviço de reservas são criadas pelo próprio `booking1`/`booking2` no arranque (SQLAlchemy), que também semeia as quatro salas de teste (`SEMEAR_SALAS=true`).

## Portas

O endereço de publicação é controlado por `BIND_IP`. O exemplo (`.env.example`) usa `127.0.0.1`, acessível apenas no próprio computador. Para um ecrã/telemóvel na rede local, `BIND_IP=0.0.0.0` publica as portas em todas as interfaces; usa esta opção apenas numa rede confiável.

| Porta no anfitrião | Destino | Uso |
|---|---|---|
| 8443 | `nginx:443` | Plataforma em HTTPS (`https://localhost:8443`) |
| 8080 | `nginx:80` | Redireciona para HTTPS (308); expõe também `/health/*` para testes |
| 15432 | `haproxy:5000` | Acesso PostgreSQL encaminhado para o líder Patroni |
| 7000 | `haproxy:7000` | Estatísticas HAProxy |
| 16379 | `redis:6379` | Inspeção do Redis |
| 11883 | `mosquitto:8883` | MQTT com TLS para o ecrã e dispositivos |
| — (interna) | `nginx:8081` | Porta interna usada pelo cliente web para chamar as APIs |

## Percurso de um pedido

1. O browser liga-se ao Nginx por HTTPS;
2. O Nginx envia as páginas para o cliente web (`location /`) e as chamadas de API para `auth_pool` ou `booking_pool`;
3. O cliente web chama as APIs através do Nginx (porta interna 8081), com o token de sessão no cabeçalho `Authorization: Bearer`;
4. As instâncias consultam o Redis (sessão, locks) e escrevem através do HAProxy, que seleciona o nó PostgreSQL que Patroni identifica como líder.

O diagrama de sequência completo de uma reserva está em `02_imagens/img_07.png` e em `diagramas_uml.md`.

## Balanceamento e deteção de falhas (Nginx)

| Parâmetro | Valor | Efeito |
|---|---|---|
| `upstream auth_pool` | `auth1:8000`, `auth2:8000`, `max_fails=2 fail_timeout=10s` | Uma instância com 2 falhas fica 10 s fora do grupo |
| `upstream booking_pool` | `booking1:8000`, `booking2:8000`, `max_fails=1 fail_timeout=10s` | Uma falha basta para a excluir durante 10 s |
| `proxy_connect_timeout` | `1s` | Tempo máximo para abrir ligação a uma instância |
| `proxy_next_upstream` | `error timeout http_502 http_503 http_504` | O pedido passa à outra instância nestes casos |
| `proxy_next_upstream_tries` | `2` | No máximo duas tentativas por pedido |

A deteção é passiva: o Nginx só descobre que uma instância caiu quando um pedido falha. O Nginx não repete um POST que já tenha sido enviado a uma instância; nesse caso o cliente recebe um erro e pode repetir, e a chave de idempotência evita a reserva duplicada.

## Princípios

1. Serviços sem estado: qualquer instância atende qualquer pedido, porque a sessão vive no Redis;
2. Redundância aplicacional: duas instâncias de auth, reservas e web; PostgreSQL tem dois nós Patroni e um quorum etcd de três membros;
3. Falha segura: sem garantia de correção, a operação é recusada de forma explícita (503), nunca confirmada à sorte;
4. A base de dados é a fonte de verdade da consistência; o Redis é uma otimização.

## Consistência das reservas

Lock distribuído por slot no Redis (`SET NX PX 5000`, adquirido por ordem para evitar deadlocks) + restrição `UNIQUE (sala_id, slot_inicio)` na tabela `reserva_slots` (garantia de correção) + `UNIQUE (utilizador_id, chave_idempotencia)` na tabela `reservas` (reenvios). Se a inserção violar a restrição UNIQUE, o serviço volta a pedir uma sala ao CSP, até 3 tentativas, e só depois coloca o pedido em lista de espera.

## PostgreSQL e migrações

O cluster Patroni tem dois nós, três membros etcd e HAProxy, que verifica `/primary` e encaminha ligações para o líder. A configuração ativa reporta `synchronous_mode=true`, `synchronous_mode_strict=false` e `synchronous_node_count=1`. Com `strict=false`, o primário pode continuar a aceitar escritas sem standby síncrono; isso favorece disponibilidade, mas não garante perda zero em qualquer falha. A equipa reporta os cenários de tolerância a faltas como validados; os tempos de recuperação não foram fornecidos para este documento. `auth-migrate` e as aplicações usam o mesmo endpoint Patroni via HAProxy.

## Cliente web

O cliente web Flask não tem base de dados de utilizadores. O serviço de autenticação valida a palavra-passe e o TOTP e mantém sessões opacas no Redis; o cliente web guarda o token na sua própria sessão (Flask-Session, Redis base de dados 1) e envia-o aos serviços como `Bearer`. O token nunca chega ao browser: no browser só existe o cookie da sessão Flask, com `HttpOnly`, `Secure` e `SameSite=Lax`.

## Configuração e segredos

O Compose lê as variáveis do ficheiro `.env` na raiz do repositório (ignorado pelo Git; modelo em `.env.example`):

| Variável | Uso |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Base de dados |
| `POSTGRES_REPLICATION_PASSWORD` | Palavra-passe da role de replicação (64 caracteres hexadecimais) |
| `TOTP_ENCRYPTION_KEY` | Chave AES-GCM dos segredos TOTP (64 caracteres hexadecimais) |
| `WEB_SECRET_KEY` | Chave das sessões do cliente web |
| `MQTT_ATIVO`, `CHECKIN_SEGREDO`, credenciais MQTT | Ligação autenticada e TLS do serviço de reservas ao broker |
| `TAREFA_PERIODICA_ATIVA` | Ativa a libertação de reservas sem check-in e a realocação periódica; o fallback do Compose é `false`, embora o `.env.example` proponha `true` |
| `CHECKIN_URL_BASE` | URL HTTPS incorporado nos QR publicados para o ecrã |
| `BIND_IP` | Interface de anfitrião onde são publicadas as portas |

Os certificados locais ficam em `.certs/` (ignorados pelo Git). O certificado MQTT é gerado por `mosquitto/generate_tls_certs.sh`; o HTTPS de desenvolvimento pode ser gerado com `mkcert`. Os passos para mudar de IP e voltar a carregar o firmware estão em [`checkin_iot.md`](./checkin_iot.md).

## Pontos únicos de falha residuais

| Componente | Mitigação na versão atual | Evolução possível |
|---|---|---|
| Nginx | Reinício automático; continua a ser instância única | Segundo Nginx com IP virtual |
| HAProxy | Reinício automático; continua a ser instância única | HAProxy redundante |
| Cliente web | Duas instâncias atrás do Nginx; sessão partilhada no Redis | Remover pontos únicos do armazenamento de sessão |
| Redis | Reinício automático; falha segura (503) | Redis Sentinel, sessões na base de dados |
| Broker MQTT | Ciclo de libertação suspenso se o broker estiver em baixo | Broker redundante |
| etcd | Três membros; quorum tolera a perda de um membro | Distribuir membros por anfitriões distintos |
| PostgreSQL HA | Dois nós com Patroni; modo síncrono não estrito | Failover validado pela equipa; sem medições RPO/RTO registadas |
