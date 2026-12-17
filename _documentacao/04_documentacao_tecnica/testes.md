# Testes — StudySpot

Há dois níveis de verificação:

1. **Testes automatizados (pytest):** verificam a lógica de cada componente sem Docker, com SQLite em memória e um Redis simulado;
2. **Cenários de falha:** executados com a composição completa em funcionamento, parando containers (ver `guiao_teste_tolerancia_falhas.md` e `modelo_de_faltas.md`, secção 12).

## 1. Testes automatizados

Na revisão documental de 17/12/2026, as suites foram executadas separadamente e passaram: **181 testes** (147 reservas, 27 autenticação, 7 cliente web). Executar da raiz, com o ambiente virtual criado:

```bash
(cd backend/auth_service && PYTHONPATH=. ../../.venv/bin/pytest -q)
(cd backend/booking_service && PYTHONPATH=. ../../.venv/bin/pytest -q)
(cd frontend/web_client && PYTHONPATH=. ../../.venv/bin/pytest -q)
```

| Componente | Ficheiros principais | Testes |
|---|---|---|
| Reservas (`backend/booking_service/tests/`) | CSP, reservas, repositório, check-in QR/MQTT, tarefas, sessões, locks e health | 147 |
| Autenticação (`backend/auth_service/tests/`) | `test_auth.py`, `test_auth_flow.py`, `test_routes_auth.py`, `test_health.py`, `test_models.py`, `test_schemas.py` | 27 |
| Cliente web (`frontend/web_client/tests/`) | `test_auth_routes.py`, `test_checkin_admin.py` | 7 |
| **Total** | | **181** |

Os testes são locais e não necessitam de Docker. Cobrem o código de check-in, QR/MQTT e libertação; a ativação em runtime depende das variáveis de configuração documentadas em `checkin_iot.md`.

## 2. Rastreabilidade entre requisitos e testes

| Requisito | Verificado por |
|---|---|
| Registo e login com TOTP | `test_registo_confirma_totp_e_login_emite_sessao`, `test_registo_e_confirmacao_totp_usam_auth_service` |
| Regras da reserva (capacidade, horário, sobreposição, limite diário) | `test_csp.py` |
| Sem duas reservas para o mesmo slot | `test_base_de_dados_recusa_slot_duplicado_mesmo_sem_o_servico`, `test_corrida_conflito_de_slot_e_decidido_de_novo_noutra_sala`, cenário D3 |
| Idempotência | `test_idempotencia_reenvio_nao_duplica`, `test_chave_repetida_devolve_a_reserva_existente` |
| Lista de espera e alternativas | `test_sala_ocupada_vai_para_espera_com_alternativas`, `test_pedido_impossivel_e_recusado_e_nao_entra_em_espera` |
| Cancelar e sair da lista de espera | `test_cancelar_e_idempotente_e_so_pelo_dono`, `test_esperas_do_utilizador_e_sair` |
| Logout revoga a sessão | `test_login_totp_guarda_token_central_e_logout_revoga` |
| Argon2 e AES-GCM | `test_hash_e_verificacao_de_palavra_passe`, `test_cifra_e_decifra_segredo_totp`, `test_rejeita_chave_incorreta_ao_decifrar_totp` |
| Limitação de tentativas e anti-reutilização do TOTP | `test_login_tem_mensagem_generica_e_limita_tentativas`, `test_totp_reutilizado_nao_emite_outra_sessao` |
| Health checks | `test_ready_devolve_503_se_postgres_falhar`, `test_ready_devolve_503_se_redis_falhar` |
| Falha segura sem Redis | `test_lock_indisponivel_falha_segura_sem_gravar`, `test_falha_redis_devolve_503` |
| Expiração das sessões | `test_sessao_expirada_devolve_401`, `test_sessao_bearer_valida_e_renova_inatividade` |
| Continuidade com uma instância em baixo | cenários D1 e D2 |
| Failover e replicação Patroni | cenário D4; validado pela equipa, sem tempos de recuperação registados |
| Libertação e realocação | `test_liberta_fantasma_e_realoca_a_lista_de_espera`, `test_broker_em_baixo_nao_liberta_nada`, `test_tarefa_repetida_e_idempotente` |

## 3. Cenários de falha

O guião atual abrange os cenários D1–D7 (instâncias de auth e booking, concorrência, Patroni, etcd, Redis e MQTT). A equipa reporta que todos foram executados com sucesso; os tempos de recuperação não foram fornecidos. Os resultados da 2.ª entrega são históricos e não substituem os ensaios da topologia atual.

| ID | Cenário | Comportamento esperado |
|---|---|---|
| D1 | Parar `auth1` e iniciar sessão | Login funciona através de `auth2` |
| D2 | Parar `booking1` e criar reserva | Reserva criada através de `booking2` |
| D3 | Dois pedidos simultâneos para a mesma sala e slot | Sem reserva duplicada |
| D4 | Parar o líder Patroni | Patroni promove um líder e HAProxy encaminha para ele; validado pela equipa |
| D5 | Parar um membro etcd | Os dois membros restantes mantêm quorum; validado pela equipa |
| D6 | Parar Redis | Operações dependentes falham de forma segura |
| D7 | Parar o broker MQTT | A tarefa periódica não liberta reservas sem check-in |

Registar em `06_dados_investigacao/` os tempos de deteção e recuperação quando forem medidos; esses valores não foram fornecidos para esta versão documental.
