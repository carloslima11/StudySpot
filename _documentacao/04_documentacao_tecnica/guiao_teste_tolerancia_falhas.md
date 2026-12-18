# Guião de teste de tolerância a falhas

Estado documental: versão final, 18 de dezembro de 2026. A equipa reporta que os cenários D1–D7 foram executados com sucesso; os tempos de recuperação não foram fornecidos para este documento. Os comandos não removem volumes; executa na raiz, com Docker Desktop ativo e `.env` preenchido.

> **Cuidados:** não executes `docker compose down -v`. Confirma o líder Patroni antes de parar um nó. A aplicação e `auth-migrate` usam HAProxy/Patroni.

## 1. Preparação

Abrir três terminais na raiz do repositório.

No **Terminal 1**, arrancar tudo:

```bash
docker compose up -d --build
docker compose ps
```

Esperar que `redis`, `auth1`, `auth2`, `booking1`, `booking2` e `mosquitto` estejam `healthy`. `nginx`, `web`, `web2`, HAProxy, Patroni e etcd não têm health check Compose; confirmar que estão `Up`. `auth-migrate` tem de terminar com código 0; aguarda a disponibilidade do endpoint HAProxy antes de aplicar as migrações.

No **Terminal 2**, abrir os logs:

```bash
docker compose logs -f --tail=50 nginx web web2 auth1 auth2 booking1 booking2 haproxy patroni1 patroni2 etcd1 etcd2 etcd3 mosquitto
```

Deixar este terminal aberto. `Ctrl+C` termina apenas a visualização dos logs, não os containers.

No **Terminal 3**, confirmar os endpoints através do Nginx e o estado do cluster:

```bash
curl -k -i https://127.0.0.1:8443/health/ready
curl -k -i https://127.0.0.1:8443/health/booking/ready
docker compose exec -T patroni1 patronictl -c /etc/patroni.yml list
curl -i http://127.0.0.1:7000/
```

Esperado: os health checks devolvem `200`; `patronictl list` identifica o líder e o standby; HAProxy mostra os servidores e verifica `/primary`. Com `synchronous_mode_strict=false`, o líder pode continuar a aceitar escritas sem standby síncrono; não assumir perda zero.

Abrir a interface em `https://localhost:8443` e aceitar o certificado local. Se ainda não houver uma conta de teste, selecionar **Criar conta**, preencher os dados, configurar o TOTP no Google Authenticator e confirmar o primeiro código; depois, iniciar sessão com a palavra-passe e o código TOTP. Para os cenários seguintes, usar uma conta já criada. A página **Estado** mostra se os serviços respondem.

## 2. D1 — Falha de uma instância de autenticação

```bash
docker compose stop auth1
curl -i http://127.0.0.1:8080/health/live
```

Na interface, terminar sessão e voltar a entrar (palavra-passe e código TOTP).

**Esperado:** o login funciona através de `auth2`. Nos logs, os pedidos seguintes chegam a `auth2`. Pode haver um atraso de cerca de 1 s no primeiro pedido, enquanto o Nginx deteta que `auth1` deixou de responder (deteção passiva).

Recuperar e esperar que fique `healthy`:

```bash
docker compose start auth1
docker compose ps auth1 auth2
```

## 3. D2 — Falha de uma instância de reservas

```bash
docker compose stop booking1
curl -i http://127.0.0.1:8080/health/booking/live
```

Na interface, criar uma reserva.

**Esperado:** a reserva é confirmada através de `booking2` e os logs mostram os pedidos a chegar a essa instância.

```bash
docker compose start booking1
docker compose ps booking1 booking2
```

## 4. D3 — Pedidos simultâneos para o mesmo slot

Abrir uma janela normal e uma janela anónima no browser, com duas contas diferentes. Em ambas, pedir a **mesma sala** para o **mesmo dia e horário** e carregar em "Reservar" quase ao mesmo tempo.

**Esperado:** um pedido é confirmado; o outro recebe "horário ocupado" e entra na lista de espera (ou recebe alternativas). Em "Salas", o slot aparece ocupado uma única vez. No pgAdmin, `SELECT sala_id, slot_inicio, count(*) FROM reserva_slots GROUP BY 1, 2 HAVING count(*) > 1;` não devolve linhas.

## 5. D4 — Falha do líder Patroni

Identifica primeiro o nó com papel `Leader`:

```bash
docker compose exec -T patroni1 patronictl -c /etc/patroni.yml list
```

Pára **apenas o nó que a saída identifica como líder** (usa uma das linhas):

```bash
docker compose stop patroni1
# ou, se patroni2 for o líder:
docker compose stop patroni2
```

Usa o container Patroni que continua ativo para consultar o estado (se paraste `patroni1`, executa `docker compose exec -T patroni2 patronictl -c /etc/patroni.yml list`, e vice-versa). Verifica também os logs do HAProxy e a disponibilidade dos health checks. Faz uma única operação de escrita de teste e regista o intervalo de indisponibilidade e se a escrita foi confirmada. Não repitas uma submissão com resultado ambíguo antes de consultar as reservas.

Recupera o nó que paraste:

```bash
docker compose start patroni1
# Se paraste patroni2, usa: docker compose start patroni2
docker compose exec -T patroni1 patronictl -c /etc/patroni.yml list
```

**Resultado reportado pela equipa:** o failover foi validado. A configuração ativa usa `synchronous_mode_strict=false`; o primário pode aceitar escritas sem standby síncrono, pelo que não se deve assumir perda zero. Os tempos de recuperação não foram registados neste documento.

## Verificação adicional — Idempotência

Na página "Reservar", submeter uma reserva. Voltar atrás no browser e submeter o **mesmo formulário** outra vez.

**Esperado:** é devolvida a mesma reserva, sem criar outra, porque o formulário reenvia a mesma `Idempotency-Key`.

## 7. D5 — Falha de um membro etcd

Pára um membro etcd e confirma que os dois restantes mantêm quorum e que Patroni ainda identifica um líder:

```bash
docker compose stop etcd1
docker compose exec -T patroni1 patronictl -c /etc/patroni.yml list
docker compose start etcd1
```

Não pares dois membros etcd ao mesmo tempo: o cluster de três membros perderia quorum.

## 8. D6 — Falha do Redis

```bash
docker compose stop redis
curl -k -i https://127.0.0.1:8443/health/ready
```

As operações que necessitam de sessão/lock devem falhar de forma explícita (503); as reservas persistidas não são apagadas. Depois do teste:

```bash
docker compose start redis
docker compose ps redis
```

As sessões temporárias podem ter de ser recriadas; confirma o estado antes de continuar.

## 9. D7 — Falha do broker MQTT

Só executar se `MQTT_ATIVO=true` e `TAREFA_PERIODICA_ATIVA=true` estiverem configurados e uma reserva de teste estiver sem check-in:

```bash
docker compose stop mosquitto
docker compose logs --since=2m booking1 booking2
docker compose start mosquitto
```

Com o broker indisponível, a tarefa deve saltar o ciclo e não libertar reservas sem check-in. Confirmar nos logs e na base de dados/interface.

## 10. Reposição e registo dos resultados

```bash
docker compose up -d
docker compose ps
```

Confirmar novamente os health checks e o líder/standby Patroni. Para cada cenário, registar o que continuou disponível, o tempo de recuperação, erros e resultado das operações em `06_dados_investigacao/`.

> Não executar `docker compose down -v`: a opção `-v` remove os volumes e apaga os dados.
