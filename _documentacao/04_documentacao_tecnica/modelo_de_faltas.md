# Modelo de Faltas – StudySpot

Estado documental: versão final, 18 de dezembro de 2026. A equipa reporta os cenários D1–D7 como executados com sucesso; não foram fornecidos tempos de recuperação para este documento. O procedimento está no [Guião de teste de tolerância a falhas](./guiao_teste_tolerancia_falhas.md).

## 1. Objetivo

O presente documento define o modelo de faltas do sistema de reserva de salas de estudo: os componentes que podem falhar, os tipos de falha considerados, o número de falhas simultâneas que o sistema suporta, os mecanismos de deteção e recuperação e a informação que pode ou não ser perdida.

Na 1.ª entrega, este modelo fixou as garantias pretendidas. Os ensaios da 2.ª entrega são históricos; a equipa reporta a validação dos cenários D1–D7 na configuração final.

Considera-se um modelo de faltas por paragem (*crash*): um componente deixa de responder, mas não envia respostas incorretas. Falhas bizantinas e ataques ficam fora deste modelo e são tratados no modelo de ameaças (`seguranca_informatica.md`).

## 2. Visão geral da arquitetura

![Arquitetura final](../02_imagens/img_16.png)

- **Cliente web** (`web`, `web2`): Flask + Gunicorn, duas instâncias;
- **Nginx** (`nginx`): proxy reverso, TLS e balanceador, uma instância;
- **Serviço de autenticação** (`auth1`, `auth2`): registo, login, 2FA (TOTP), sessões;
- **Serviço de reservas** (`booking1`, `booking2`): salas, CSP, reservas, lista de espera, check-in;
- **HAProxy** (`haproxy`): encaminha para o líder PostgreSQL;
- **PostgreSQL HA** (`patroni1`, `patroni2`) e **DCS** (`etcd1`, `etcd2`, `etcd3`);
- **Redis** (`redis`): sessões, tentativas de login e locks distribuídos;
- **Broker MQTT** (`mosquitto`): eventos de check-in com TLS e ACL; ativação configurável.

O serviço `auth-migrate` e as aplicações de runtime usam HAProxy/Patroni. A migração aguarda uma ligação funcional antes de executar.

## 3. Componentes suscetíveis a falhas

| Componente | Função | Risco principal |
|---|---|---|
| Cliente web | Interface do utilizador | Indisponibilidade simultânea das duas instâncias |
| Nginx | Distribui tráfego pelas instâncias | Ponto único de falha |
| HAProxy | Encaminha ligações de base de dados | Ponto único de falha |
| Serviço de autenticação | Login e 2FA | Indisponibilidade de uma instância |
| Serviço de reservas | Reservas e CSP | Indisponibilidade de uma instância; falha a meio de um POST |
| Nó líder Patroni | Armazenamento persistente | Eleição/promoção condicionada pelo nó sobrevivente e quorum etcd |
| Réplica Patroni | Cópia de dados do líder | Com `synchronous_mode_strict=false`, escritas podem continuar sem standby síncrono; um failover pode perder escritas ainda não replicadas |
| Quorum etcd | Coordenação Patroni | Sem maioria, eleição/promoção não é segura |
| Redis | Sessões, tentativas e locks | Perda das sessões ativas e dos locks em curso |
| Broker MQTT | Eventos de check-in | Perda de eventos de check-in |
| Containers Docker | Execução de cada serviço | Crash do processo, reinício inesperado |

## 4. Tipos de falhas consideradas

### 4.1. Falha de um container

Um container pode parar por erro da aplicação, encerramento inesperado ou falta de recursos. A política `unless-stopped` volta a arrancá-lo, exceto quando é parado de propósito com `docker compose stop`.

### 4.2. Falha de uma instância de serviço

Uma instância do serviço de autenticação ou de reservas pode ficar indisponível ou deixar de responder. O Nginx deteta a falha no primeiro pedido que falha e passa a usar a outra instância.

### 4.3. Falha de um nó PostgreSQL

O cluster usa Patroni com dois nós, modo síncrono, DCS etcd com três membros e HAProxy a verificar `/primary`. A configuração ativa reporta `synchronous_mode_strict=false` e `synchronous_node_count=1`. A equipa confirma que o failover foi testado; sem standby síncrono, o primário pode continuar a aceitar escritas, pelo que não se garante perda zero em todos os cenários.

### 4.4. Falha da réplica síncrona

Com `synchronous_mode_strict=false`, a perda do standby síncrono não bloqueia necessariamente as escritas. O sistema privilegia disponibilidade, mas uma falha subsequente do líder pode perder dados ainda não replicados. A configuração não promete RPO zero.

### 4.5. Falha do Redis

Sem Redis não há sessões, contadores de tentativas nem locks. O login e a criação de reservas falham de forma segura (503), e o cliente web mostra uma mensagem de indisponibilidade. As reservas já gravadas no PostgreSQL não são afetadas.

### 4.6. Falha de comunicação

Pode ocorrer interrupção temporária de comunicação entre dois componentes (por exemplo, serviço de reservas e PostgreSQL, ou Nginx e uma instância). Do ponto de vista do modelo, é tratada como uma paragem do componente remoto.

### 4.7. Falha do broker MQTT

O broker pode ficar indisponível, impedindo a receção de eventos de check-in. Nesse caso, o ciclo periódico de libertação/realocação é saltado, para não libertar salas de estudantes que não conseguiram fazer check-in.

### 4.8. Perda temporária de conectividade

Um componente pode permanecer ativo, mas inacessível, devido a problemas de rede. Os timeouts (secção 7) transformam esta situação numa falha detetável.

## 5. Número de falhas simultâneas suportadas

O desenho prevê tolerância a uma falha isolada nas camadas redundantes; a equipa reporta os cenários correspondentes como validados:

- 1 instância de **auth**, **booking** ou **web** em baixo: a outra pode atender via Nginx;
- 1 nó **Patroni** em baixo: o nó elegível pode assumir, desde que o quorum etcd e as garantias síncronas se mantenham;
- 1 membro **etcd** em baixo: o quorum de três membros mantém maioria.

Não é suportada a falha simultânea das duas instâncias de uma camada, a perda da maioria etcd, nem a falha de Nginx, HAProxy, Redis ou Mosquitto, que são instâncias únicas.

## 6. Funcionalidades que permanecem disponíveis

| Falha | Funcionalidades que continuam disponíveis | Funcionalidades afetadas |
|---|---|---|
| 1 instância de auth, booking ou web | A outra instância pode servir pedidos pelo Nginx | Um pedido em curso pode falhar; verificar retry e idempotência |
| Nó Patroni | O outro nó pode ser promovido e o HAProxy reencaminha após deteção | Pode existir indisponibilidade transitória; failover validado pela equipa, sem tempos registados |
| 1 membro etcd | Quorum de dois em três mantém-se | Sem capacidade para tolerar outra falha simultânea de etcd |
| Réplica síncrona Patroni | O primário pode aceitar escritas sem standby síncrono | Um failover pode perder escritas ainda não replicadas |
| Redis | Dados persistentes intactos | Login, sessões ativas e criação de reservas, até ao reinício |
| Nginx | — | Entrada HTTPS indisponível |
| HAProxy | Serviços internos podem continuar ativos | Acesso das aplicações à base de dados indisponível |
| Broker MQTT | Reservas e login continuam a funcionar | Check-in e tarefa periódica suspensos |

O sistema privilegia, sempre que uma operação não possa ser confirmada com garantias suficientes, **recusar a operação de forma explícita** em vez de arriscar um estado inconsistente: sem lock no Redis ou sem escrita confirmada no PostgreSQL, a reserva não é confirmada.

## 7. Deteção de falhas

| Mecanismo | Onde | Detalhe |
|---|---|---|
| Health check do Docker | auth, booking, Redis, Mosquitto | `GET /health/live` a cada 10 s nas APIs, `redis-cli ping` e `mosquitto_sub`. Patroni, etcd, HAProxy, Nginx e web não têm health check Compose |
| Deteção passiva no Nginx | `auth_pool`, `booking_pool` | `max_fails` (2 em auth, 1 em reservas), `fail_timeout=10s`, `proxy_connect_timeout 1s`, `proxy_next_upstream` em erro, timeout, 502, 503 e 504 |
| Readiness | `/health/ready` | Verifica as dependências configuradas; devolve 503 se falharem |
| Timeouts no cliente web | Chamadas às APIs | 5 s para a autenticação e 12 s para as reservas |
| Erros de dependência | Serviços | Erros de Redis e de PostgreSQL são convertidos em 503 com mensagem simples |
| Estado do broker | Tarefa periódica | Se o subscritor MQTT não estiver ligado, o ciclo de libertação é saltado |
| Página de estado | Cliente web (`/estado`) | Mostra se os serviços respondem e se a base de dados e o Redis estão prontos |
| Logs | `docker compose logs` | Registo dos pedidos e das falhas por serviço |

## 8. Recuperação e substituição

- **Reinício automático do container** (`unless-stopped`) para serviços de longa duração;
- **Reintegração no Nginx**: passados os 10 s de `fail_timeout`, a instância recuperada volta a receber pedidos;
- **Recuperação PostgreSQL**: Patroni coordena a eleição e o HAProxy verifica qual nó é líder; a equipa reporta o failover como validado, sem tempos registados neste documento;
- **Quorum DCS**: etcd mantém estado de coordenação e requer maioria para decisões;
- **Redis**: após o reinício, os serviços voltam a ligar-se; as sessões perdidas obrigam a novo login.

## 9. Perda de informação possível

A integridade dos dados é um requisito central, especialmente para reservas confirmadas. A situação a evitar é:

> O utilizador submete uma reserva → o sistema indica que foi confirmada → ocorre uma falha → a reserva não fica persistida.

Para prevenir isto:

- Uma reserva só é confirmada ao utilizador depois de o COMMIT ser confirmado pelo líder PostgreSQL. Com `synchronous_mode_strict=false`, se não houver standby síncrono, o líder pode confirmar escritas sem replicação síncrona;
- Cada pedido de reserva leva uma **chave de idempotência** (`Idempotency-Key`), gerada pelo cliente web e guardada num campo oculto do formulário. Um reenvio, por timeout ou por o utilizador carregar outra vez, devolve a reserva já criada (200) em vez de criar outra;
- Se a confirmação exceder o timeout do cliente, verificar "As minhas reservas" antes de repetir; a chave de idempotência protege contra duplicação.

As reservas confirmadas e os dados de autenticação persistem no PostgreSQL; contudo, se o primário aceitar escritas sem standby síncrono e falhar antes da replicação, essas últimas escritas podem perder-se no failover. Não se promete RPO zero. **Podem ser perdidos sem impacto crítico:** sessões ativas (novo login), locks em curso (a restrição UNIQUE mantém a correção), formulários por submeter.

## 10. Consistência de dados

**PostgreSQL:** Patroni está configurado com `synchronous_mode=true` e `synchronous_mode_strict=false`, dois nós e três membros etcd. O primário pode continuar a aceitar escritas sem standby síncrono, favorecendo disponibilidade mas permitindo perda de escritas ainda não replicadas em falha do líder. A configuração não substitui backups. As migrações de autenticação e as aplicações usam o mesmo endpoint HAProxy/Patroni; a equipa reporta o failover como validado.

**Redis:** o lock distribuído reduz a contenção, mas não é a garantia de correção: um lock com expiração pode perder-se ou expirar a meio da operação. A garantia é a restrição `UNIQUE (sala_id, slot_inicio)` na tabela `reserva_slots`: mesmo que o lock falhe, a base de dados rejeita o slot duplicado, e o serviço volta a pedir uma sala ao CSP.

Esta combinação (lock + UNIQUE + idempotência) garante que não existe inconsistência entre o que o sistema mostra como reservado e o que está na base de dados, mesmo com pedidos simultâneos em instâncias diferentes.

## 11. Falhas do ponto de vista do utilizador

O cliente web é Flask + Gunicorn, com sessão no Redis (não num cookie com os dados de autenticação). Existem duas instâncias; ambas usam o mesmo Redis e `WEB_SECRET_KEY`, sem afinidade de sessão.

| Situação | Comportamento |
|---|---|
| Um serviço devolve 503 | Mensagem simples de indisponibilidade temporária, com sugestão de tentar dentro de instantes |
| Timeout ao criar reserva | Verificar "As minhas reservas" antes de repetir; a mesma chave de idempotência não duplica o pedido |
| Perda de sessão | Reencaminhamento para o login |
| Reserva recusada | Motivo em linguagem simples e alternativas (outras salas e até três horários) |
| Horário ocupado | Opção de ficar em lista de espera até uma hora indicada |

As mensagens seguem três princípios: linguagem simples, explicação do que aconteceu e indicação do próximo passo. O erro técnico continua registado nos logs.

## 12. Cenários de teste

| ID | Cenário | Resultado esperado | Estado |
|---|---|---|---|
| D1 | Parar `auth1` e iniciar sessão | Login funciona através de `auth2` | Validado pela equipa |
| D2 | Parar `booking1` e criar reserva | Pedido passa por `booking2` | Validado pela equipa |
| D3 | Pedidos simultâneos para o mesmo slot | Sem reserva duplicada | Validado por testes automatizados e pela equipa |
| D4 | Parar o nó Patroni líder | HAProxy encaminha para o líder após failover | Validado pela equipa; sem tempos registados |
| D5 | Parar um membro etcd | Quorum mantém-se com dois de três membros | Validado pela equipa; sem tempos registados |
| D6 | Parar Redis | Operações dependentes falham de forma segura | Validado por testes automatizados e pela equipa |
| D7 | Broker MQTT indisponível | A tarefa periódica não liberta reservas | Validado por teste automatizado e pela equipa |

Para cada falha real regista o componente, deteção, disponibilidade, impacto, eventual perda de dados e tempos de recuperação em `06_dados_investigacao/`. Não apresentar os resultados da 2.ª entrega como resultados de testes à topologia Patroni atual.

## 13. Resumo

O desenho inclui redundância nos serviços e PostgreSQL gerido por Patroni, com quorum etcd e encaminhamento HAProxy. A equipa reporta a validação dos cenários D1–D7. Nginx, HAProxy, Redis e Mosquitto continuam a ser instâncias únicas. A configuração `synchronous_mode_strict=false` favorece disponibilidade, mas não garante RPO zero.
