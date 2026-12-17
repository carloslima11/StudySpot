# Estrutura da base de dados — StudySpot (PostgreSQL)

Estado documental: 17 de dezembro de 2026. A figura `02_imagens/img_08.png` é histórica; as tabelas abaixo seguem os modelos e migrações atuais.

![Modelo entidade-relação](../02_imagens/img_08.png)

## Onde é criado cada grupo de tabelas

| Tabelas | Serviço dono | Como são criadas |
|---|---|---|
| `utilizadores`, `segredos_totp`, `codigos_recuperacao` | Autenticação | Migrações Alembic em `database/migrations/versions/`, aplicadas pelo serviço `auth-migrate` |
| `salas`, `reservas`, `reserva_slots`, `lista_espera`, `dispositivos` | Reservas | `criar_tabelas()` (SQLAlchemy) no arranque de `booking1`/`booking2`; com `SEMEAR_SALAS=true` são criadas 4 salas de teste |

As aplicações de runtime e `auth-migrate` ligam-se ao PostgreSQL Patroni através de HAProxy. O serviço de migração espera até a base aceitar ligações antes de executar Alembic. As tabelas `reservas` e `lista_espera` têm referências lógicas a utilizadores, sem chave estrangeira entre serviços.

## Diagrama entidade-relação

```mermaid
erDiagram
    UTILIZADORES ||--o| SEGREDOS_TOTP : "tem"
    UTILIZADORES ||--o{ CODIGOS_RECUPERACAO : "tem"
    SALAS ||--o{ RESERVAS : "recebe"
    RESERVAS ||--|{ RESERVA_SLOTS : "ocupa"
    SALAS ||--o{ RESERVA_SLOTS : "bloqueia"
    SALAS ||--o| DISPOSITIVOS : "tem"

    UTILIZADORES {
        int id PK
        text nome
        string email UK
        text palavra_passe_hash "Argon2"
        string perfil "estudante ou administrador"
        bigint ultimo_passo_totp "anti-reutilização"
        boolean ativo
        timestamptz criado_em
    }
    SEGREDOS_TOTP {
        int utilizador_id PK, FK
        bytes segredo_cifrado "AES-GCM"
        bytes nonce
        boolean confirmado
        timestamptz criado_em
    }
    CODIGOS_RECUPERACAO {
        int id PK
        int utilizador_id FK
        text hash
        timestamptz usado_em
    }
    SALAS {
        int id PK
        string nome
        int capacidade
        time abertura
        time fecho
        boolean ativa
    }
    RESERVAS {
        int id PK
        int utilizador_id
        int sala_id FK
        timestamp inicio
        timestamp fim
        int n_pessoas
        string estado
        string chave_idempotencia
        timestamp check_in_em
        timestamp criado_em
    }
    RESERVA_SLOTS {
        int reserva_id PK, FK
        timestamp slot_inicio PK
        int sala_id FK
    }
    LISTA_ESPERA {
        int id PK
        int utilizador_id
        int n_pessoas
        timestamp janela_inicio
        timestamp janela_fim
        int duracao "minutos"
        timestamp criado_em
        string estado
    }
    DISPOSITIVOS {
        int id PK
        int sala_id FK
        boolean ativo
    }
```

## Restrições de integridade

| Tabela | Restrições |
|---|---|
| `utilizadores` | PK `id`; `UNIQUE (email)`; `CHECK perfil IN ('estudante', 'administrador')` |
| `segredos_totp` | PK/FK `utilizador_id`; o segredo só fica ativo depois de `confirmado` |
| `codigos_recuperacao` | FK `utilizador_id`; guarda apenas o hash do código. A tabela existe; geração e utilização de códigos não estão expostas pela API |
| `salas` | `CHECK capacidade > 0`; `CHECK abertura < fecho` |
| `dispositivos` | `UNIQUE (sala_id)`: no máximo um leitor por sala |
| `reservas` | `CHECK estado IN ('confirmada', 'concluida', 'cancelada', 'libertada')`; `CHECK inicio < fim`; `CHECK n_pessoas > 0`; **`UNIQUE (utilizador_id, chave_idempotencia)`**; índice `(sala_id, inicio)` |
| `reserva_slots` | PK `(reserva_id, slot_inicio)`; **`UNIQUE (sala_id, slot_inicio)`**: nunca existem duas reservas ativas para a mesma sala e o mesmo bloco de 30 min; as linhas são apagadas ao cancelar ou libertar (`ON DELETE CASCADE` a partir de `reservas`) |
| `lista_espera` | `CHECK estado IN ('ativa', 'atendida', 'expirada')`; `CHECK janela_inicio < janela_fim`; `CHECK duracao > 0`; `CHECK n_pessoas > 0` |

## Estados

| Entidade | Estado | Significado |
|---|---|---|
| Reserva | `confirmada` | Gravada e com os slots ocupados |
| Reserva | `concluida` | Previsto para reservas terminadas; o código ainda não atribui este estado |
| Reserva | `cancelada` | Cancelada pelo estudante; slots libertados |
| Reserva | `libertada` | Sem check-in dentro da tolerância configurada; slots libertados |
| Espera | `ativa` | À espera de vaga |
| Espera | `atendida` | Recebeu uma reserva na realocação |
| Espera | `expirada` | A janela pedida já passou |

## Replicação

O cluster de runtime é composto por `patroni1` e `patroni2`, coordenados por três membros etcd; HAProxy encaminha as ligações para o líder Patroni. A configuração ativa usa modo síncrono com `synchronous_mode_strict=false`; o primário pode aceitar escritas sem standby síncrono, pelo que o sistema não promete perda zero em qualquer falha. O acesso publicado em `localhost:15432` também passa pelo HAProxy. As migrações de autenticação usam o mesmo endpoint.

## Por implementar

| Tabela | Finalidade | Entrega |
|---|---|---|
| `eventos_auditoria` | Registo de eventos de segurança | Não existe no modelo/migrações atuais |
| `credenciais_presenca` | Credenciais RFID guardadas como HMAC | Não usado; o check-in atual é por QR/MQTT |
