# Diagramas UML — StudySpot

Estado documental: 17 de dezembro de 2026. As figuras PNG são registos históricos das entregas; os diagramas Mermaid abaixo descrevem os fluxos atuais e as pendências de integração.

## 1. Diagrama de classes

Classes de domínio (modelos SQLAlchemy) e do motor CSP (`backend/booking_service/app/csp.py`). `CodigoRecuperacao` existe como tabela, mas não há endpoints de recuperação; não há modelo/tabela de auditoria no código atual.

```mermaid
classDiagram
    class Utilizador {
        +int id
        +string nome
        +string email
        +string palavraPasseHash
        +string perfil
        +int ultimoPassoTotp
        +bool ativo
    }
    class SegredoTOTP {
        +bytes segredoCifrado
        +bytes nonce
        +bool confirmado
    }
    class CodigoRecuperacao {
        +int id
        +string hash
        +datetime usadoEm
    }
    class Sala {
        +int id
        +string nome
        +int capacidade
        +time abertura
        +time fecho
        +bool ativa
    }
    class Reserva {
        +int id
        +int utilizadorId
        +datetime inicio
        +datetime fim
        +int nPessoas
        +string estado
        +string chaveIdempotencia
        +datetime checkInEm
    }
    class ReservaSlot {
        +int salaId
        +datetime slotInicio
    }
    class ListaEspera {
        +int id
        +int utilizadorId
        +int nPessoas
        +datetime janelaInicio
        +datetime janelaFim
        +int duracao
        +string estado
    }
    class Dispositivo {
        +int id
        +bool ativo
    }
    class MotorCSP {
        +ConfigCSP cfg
        +resolver(pedidos, salas, reservasFixas) Resolucao
        +validar(pedido, sala, reservas) Resultado
        +sugerirAlternativas(pedido, salas, reservas) Alternativas
    }
    class ConfigCSP {
        +int slotMinutos = 30
        +float limiteDiarioHoras = 4.0
        +string estrategia = "fifo"
    }
    class Resolucao {
        +dict atribuicoes
        +dict horarios
        +dict rejeitados
        +list listaEspera
    }

    Utilizador "1" --> "0..1" SegredoTOTP : tem
    Utilizador "1" --> "0..*" CodigoRecuperacao : tem
    Utilizador "1" ..> "0..*" Reserva : faz (referência lógica)
    Utilizador "1" ..> "0..*" ListaEspera : aguarda (referência lógica)
    Sala "1" --> "0..*" Reserva : recebe
    Sala "1" --> "0..1" Dispositivo : tem à porta
    Reserva "1" --> "1..*" ReservaSlot : ocupa
    Sala "1" --> "0..*" ReservaSlot : slots ocupados
    MotorCSP --> ConfigCSP
    MotorCSP ..> Resolucao : devolve
    MotorCSP ..> Reserva : atribui
    MotorCSP ..> ListaEspera : reavalia
    note for ReservaSlot "UNIQUE (sala_id, slot_inicio)"
    note for Reserva "UNIQUE (utilizador_id, chave_idempotencia)"
```

A auditoria prevista na 1.ª entrega não tem tabela nem serviço no código atual.

## 2. Sequência: login com 2FA

O login tem dois passos. O primeiro valida a palavra-passe e devolve um desafio guardado no Redis; o segundo valida o código TOTP e cria a sessão.

```mermaid
sequenceDiagram
    actor E as Estudante
    participant W as Cliente web
    participant N as Nginx
    participant A as auth1 / auth2
    participant R as Redis
    participant DB as PostgreSQL via HAProxy/Patroni

    E->>W: Email e palavra-passe (passo 1)
    W->>N: POST /api/auth/login
    N->>A: Encaminha para uma instância
    A->>R: Bloqueado? (5 falhas em 15 min por email e IP)
    A->>DB: Obtém utilizador e segredo TOTP
    A->>A: Verifica o hash Argon2
    alt Palavra-passe válida e TOTP confirmado
        A->>R: Guarda desafio_login:token (expira)
        A-->>W: 202 token_desafio
        W-->>E: Pede o código de 6 dígitos (passo 2)
        E->>W: Código TOTP
        W->>N: POST /api/auth/login/totp
        N->>A: Encaminha (pode ser a outra instância)
        A->>R: Lê e apaga o desafio
        A->>A: Decifra o segredo (AES-GCM) e valida o código
        A->>DB: Rejeita passos iguais ou anteriores a ultimo_passo_totp e guarda o novo
        A->>R: Cria sessao:token (30 min de inatividade, 8 h no máximo)
        A-->>W: Token de sessão
        W->>W: Guarda o token na sessão Flask (Redis)
        W-->>E: Acesso concedido
    else Inválido
        A->>R: Incrementa o contador de falhas
        A-->>W: Erro genérico (ou 429 se bloqueado)
        W-->>E: Credenciais inválidas
    end
```

## 3. Sequência: pedido de reserva

![Sequência da reserva](../02_imagens/img_07.png)

```mermaid
sequenceDiagram
    actor E as Estudante
    participant W as Cliente web
    participant N as Nginx
    participant B as booking1 / booking2
    participant R as Redis
    participant H as HAProxy
    participant P as Líder PostgreSQL (Patroni)
    participant S as Standby síncrono (Patroni)

    E->>W: POST /reservar (pessoas, dia, início, fim, sala opcional)
    W->>N: POST /api/reservas (Bearer + Idempotency-Key)
    N->>B: Encaminha para uma instância disponível
    B->>R: Valida sessao:token e renova a inatividade
    B->>H: Já existe reserva com esta chave?
    alt Chave repetida
        B-->>W: 200 duplicada (devolve a reserva existente)
    else Pedido novo
        B->>H: Lê salas e reservas ativas do dia
        B->>B: Motor CSP escolhe sala e horário
        alt Existe solução
            B->>R: SET NX PX 5000 por (sala, slot), por ordem
            B->>H: INSERT reserva + slots
            H->>P: Encaminha para o líder
            P->>S: WAL síncrono
            S-->>P: Confirmação WAL
            P-->>B: COMMIT
            B->>R: Liberta os locks
            B-->>W: 201 confirmada
        else Conflito UNIQUE (outro pedido gravou o slot)
            B->>B: Volta ao CSP (até 3 tentativas), depois lista de espera
        else Sem solução
            B->>H: Guarda em lista_espera (se só faltar vaga)
            B-->>W: 202 espera ou 422 recusada, com motivos e alternativas
        end
    end
    W-->>E: Resultado
```

Respostas possíveis: 201 confirmada, 200 duplicada, 202 espera, 422 recusada, 409 slot bloqueado por outro pedido em curso, 503 Redis indisponível.

## 4. Sequência: check-in por QR Code/MQTT

Ativado quando `MQTT_ATIVO=true`, `CHECKIN_SEGREDO` e credenciais MQTT estão definidos. O ESP32 apresenta o QR do tópico de ecrã, que abre a página web; o dispositivo simulado usa o fluxo MQTT.

```mermaid
sequenceDiagram
    actor E as Estudante
    participant ESP as ESP32
    participant M as Broker MQTT
    participant W as Cliente web
    participant B as Serviço de reservas
    participant DB as PostgreSQL via HAProxy/Patroni

    B->>M: Publica URL e token SR1 no tópico ecra (TLS, QoS 1, retido)
    M-->>ESP: Entrega estado da sala
    E->>ESP: Lê o QR apresentado
    ESP-->>E: Abre /checkin/{sala_id}?t=...
    E->>W: Inicia sessão, se necessário
    W->>B: POST /api/reservas/checkin
    B->>B: Valida assinatura, sala e expiração
    B->>DB: Valida reserva do utilizador na janela permitida
    DB-->>B: Regista check_in_em
    B->>M: Publica confirmação e estado atualizado

    opt Leitor simulado por MQTT
        E->>W: Obtém QR de reserva SS1 (válido 2 min)
        W->>M: O simulador publica o token em .../<sala>/checkin
        M->>B: Entrega evento ao subscritor
        B->>B: Valida assinatura, sala e validade
        B->>DB: Regista check_in_em
    end
```

## 5. Sequência: libertação automática e realocação

Ativada com `TAREFA_PERIODICA_ATIVA=true`; corre a cada 60 s em cada instância de reservas. O ciclo salta se o broker MQTT não estiver ligado.

```mermaid
sequenceDiagram
    participant T as Tarefa periódica (booking)
    participant DB as PostgreSQL via HAProxy/Patroni
    participant C as MotorCSP
    participant R as Redis

    T->>T: Broker MQTT saudável? Se não, salta o ciclo
    T->>DB: Reservas sem check-in 15 min após o início (FOR UPDATE SKIP LOCKED)
    T->>DB: Marca como libertadas e apaga os slots
    T->>DB: Lê a lista de espera ativa (janelas truncadas ao próximo bloco)
    T->>C: Resolve todos os pedidos em espera, por ordem de chegada
    C-->>T: Nova atribuição
    T->>R: Locks dos slots
    T->>DB: Grava a reserva com a chave espera-<id> (UNIQUE sala e slot)
    T->>DB: Marca o pedido como atendido
```

O `FOR UPDATE SKIP LOCKED` permite que as duas instâncias corram o ciclo ao mesmo tempo sem libertar a mesma reserva duas vezes, e a chave `espera-<id>` impede que repetir o ciclo duplique reservas.
