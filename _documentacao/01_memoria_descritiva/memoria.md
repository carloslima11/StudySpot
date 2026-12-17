# Memória descritiva - StudySpot

## a) Identificação

- **Nome do projeto:** StudySpot - Sistema distribuído de reserva de salas de estudo com 2FA e check-in IoT.

- **Ano letivo:** 2026/2027

- **Semestre:** 5.º
- **Unidades curriculares:** 
* Projeto de Desenvolvimento de Software; 
* Engenharia de Software; 
* Segurança Informática; 
* Sistemas Distribuídos; 
* Inteligência Artificial.

- **Docentes:** 
* Rui Pascoal e Miguel Boavida (Projeto de Desenvolvimento de Software);
* Rui Ramos (Engenharia de Software); 
* Sérgio Nunes e Pedro Brandão (Segurança Informática); 
* Pedro Rosa (Sistemas Distribuídos); 
* Samuel Gomes (Inteligência Artificial).



## b) Resumo

O StudySpot é um sistema distribuído de reserva de salas de estudo para uma universidade, concebido no âmbito do Projeto de Desenvolvimento de Software da Licenciatura em Engenharia Informática (IADE – Universidade Europeia, 2026/2027, 5.º semestre). O projeto integra, numa única solução, conhecimentos de Engenharia de Software, Segurança Informática, Sistemas Distribuídos e Inteligência Artificial.

O problema abordado tem três vertentes: 
* **Primeiro:** as salas de estudo são um recurso escasso e os sistemas de reserva simples não impedem que dois pedidos simultâneos ocupem a mesma sala; 
* **Segundo:** a autenticação apenas por palavra-passe é vulnerável ao roubo e à adivinhação de credenciais;
* **Terceiro:** um sistema centralizado fica totalmente indisponível quando o seu servidor falha, o que é particularmente grave em períodos de exames. 

A estas vertentes junta-se a ocupação ineficiente: salas reservadas que ninguém utiliza.

A solução é uma aplicação web em que os estudantes se autenticam com palavra-passe e um segundo fator (código TOTP gerado, por exemplo, no Authenticator) e submetem pedidos de reserva. Cada pedido é validado automaticamente por um motor de Inteligência Artificial, um Problema de Satisfação de Restrições (CSP), que verifica a capacidade da sala, o horário de funcionamento, a ausência de sobreposição e o limite diário de 4 horas por estudante. Quando não há vaga, o pedido entra numa lista de espera e o estudante recebe os motivos e alternativas. À porta de cada sala, um leitor (ESP32 ou simulado) lê o QR Code da reserva e envia o check-in por MQTT, as reservas sem check-in dentro do prazo são libertadas e a sala é atribuída à lista de espera.

Na configuração final, os serviços de autenticação e reservas correm em duas instâncias, assim como o cliente web, atrás de um Nginx. O Compose configura PostgreSQL com Patroni (dois nós), um DCS etcd de três membros e HAProxy para encaminhar para o líder. O Redis guarda sessões e locks, a consistência das reservas combina lock, restrição `UNIQUE` e idempotência. As migrações de autenticação e as aplicações de runtime usam o mesmo endpoint HAProxy/Patroni.

## c) Contexto

### Problema abordado

- **Concorrência:** pedidos simultâneos para a mesma sala e horário podem originar reservas duplicadas;
- **Autenticação fraca:** a dependência exclusiva da palavra-passe expõe o sistema ao roubo e à adivinhação de credenciais;
- **Indisponibilidade:** um servidor centralizado deixa o serviço totalmente indisponível quando falha, sobretudo em época de exames;
- **Ocupação ineficiente:** salas reservadas que ninguém utiliza.

### Motivação

As salas de estudo de uma universidade são um recurso escasso e muito procurado. O problema é adequado para integrar, de forma coerente, as quatro áreas do semestre: engenharia de software, segurança informática, sistemas distribuídos e inteligência artificial, cumprindo o requisito do briefing de propor uma solução distribuída que resolva uma necessidade real.

### Objetivos

| # | Objetivo | Estado da versão final |
|---|---|---|
| 1 | Autenticar com palavra-passe e segundo fator (TOTP) | Implementado |
| 2 | Arquitetura distribuída com redundância nas camadas de serviços e de dados | Implementada e validada pela equipa (2× auth, booking e web, Patroni com 2 nós e etcd com 3, migrações no mesmo cluster de runtime) |
| 3 | Impedir reservas duplicadas, mesmo sob concorrência e falhas | Implementado (lock Redis + UNIQUE + idempotência) |
| 4 | Validar e atribuir reservas com um CSP | Implementado (motor próprio, 66 testes) |
| 5 | Check-in IoT (MQTT) e libertação automática de reservas não utilizadas | Implementado e validado pela equipa com ESP32, a ligação depende da rede e das credenciais locais |
| 6 | Definir o modelo de faltas e demonstrá-lo com falhas provocadas | Implementado e validado pela equipa, os tempos medidos não foram fornecidos para este documento |
| 7 | Metodologia ágil, com controlo de versões e artefactos auditáveis | Aplicada ao longo do projeto, documentação final preserva os registos das entregas anteriores |

## d) Processo

### Metodologia

Metodologia ágil e iterativa, com ciclos curtos alinhados com as três entregas (11/10, 15/11 e 20/12 de 2026). Cada ciclo percorre as fases do briefing: análise e conceptualização, planeamento, prototipagem, implementação, teste e apresentação. Na 2.ª entrega, o trabalho seguiu esta ordem: serviços isolados com testes, integração em Docker Compose, redundância das instâncias e replicação, e por fim os cenários de falha e a demonstração. Na versão final, foram acrescentados o check-in IoT e a libertação automática de reservas não utilizadas.

### Ferramentas

GitHub (branch `main` só com as versões entregues, branch `develop` para o trabalho diário), ClickUp (uma lista por área e uma lista de marcos com as datas das entregas), draw.io e Mermaid (diagramas) e pgAdmin (consulta da base de dados).

### Tecnologias

Python 3.12, FastAPI, Flask, SQLAlchemy, Alembic, PostgreSQL 18 (primário e réplica síncrona), Redis 7, Nginx, Eclipse Mosquitto (MQTT), argon2-cffi, PyOTP, cryptography (AES-GCM), segno, Docker, Docker Compose e pytest.

Face à 1.ª entrega, duas escolhas mudaram com a implementação:
- **Cliente web em Flask em vez de Streamlit:** o Streamlit guarda o estado de cada utilizador na memória do processo, o que dificulta pôr várias instâncias atrás de um balanceador. Com Flask, a sessão fica no Redis e o cliente web é stateless como os restantes serviços;
- **Motor CSP próprio em vez de `python-constraint`:** dá controlo sobre a explicação de cada recusa, a lista de espera, as alternativas e a estratégia de resolução (ver `04_documentacao_tecnica/componente_ia.md`).

### Estrutura da equipa

Equipa de quatro elementos, com uma área principal cada: segurança informática (serviço de autenticação), inteligência artificial e IoT (serviço de reservas, CSP e MQTT), sistemas distribuídos (infraestrutura, replicação e testes de falhas) e engenharia de software (interface, modelação e documentação). A integração e os testes de ponta a ponta são responsabilidade partilhada.

## e) Resultados

### Descrição da solução desenvolvida

Na 2.ª entrega, o protótipo permitia registo, TOTP, reservas, lista de espera e cancelamento. Na versão final existe também o fluxo de check-in por QR/MQTT: o ecrã publica uma URL assinada que abre a página de check-in, e o serviço de reservas valida a sala, o token e a reserva ativa. A equipa confirma que o fluxo foi testado com o ESP32.

Por baixo, o Nginx distribui os pedidos pelas instâncias web, auth e booking. O HAProxy encaminha ligações PostgreSQL para o líder do cluster Patroni. A arquitetura final está descrita em `arquitetura_sistema.md`. As capturas `img_09.png` a `img_15.png` e os relatórios PDF são artefactos históricos da 2.ª entrega, não capturas da configuração final.

### Funcionalidades principais

- Registo e login em dois passos com TOTP (Authenticator);
- Reserva de salas com validação automática por CSP, recusa fundamentada, alternativas e lista de espera;
- Consulta da disponibilidade de todas as salas, por dia e em blocos de 30 minutos;
- Consulta e cancelamento das próprias reservas, QR Code de check-in e perfil com o resumo das reservas;
- Página de estado com os health checks das APIs e dependências verificadas;
- Tolerância a faltas demonstrada na topologia final, conforme validação reportada pela equipa;
- Check-in por QR Code/MQTT com firmware ESP32 e autenticação TLS;
- Libertação automática de reservas sem check-in e realocação, quando `TAREFA_PERIODICA_ATIVA=true`.

### Contributos relevantes

- Modelo de faltas com garantias e não-garantias explícitas, validado com falhas provocadas;
- Consistência das reservas assente na base de dados (restrição única por slot), com o lock distribuído como otimização e a idempotência para reenvios;
- PostgreSQL com Patroni e modo síncrono configurado; `synchronous_mode_strict=false` permite priorizar disponibilidade, sem garantia de perda zero quando não há standby síncrono;
- Motor CSP próprio, explicável, com duas estratégias (FIFO e maximizar) e análise de desempenho;
- 181 testes automatizados passaram na revisão documental (147 reservas, 27 autenticação, 7 cliente web).

## f) Reflexão

### Lições aprendidas

- Definir primeiro as garantias que o sistema oferece e só depois escolher os mecanismos que as cumprem;
- Um lock distribuído reduz a contenção, mas só uma restrição na base de dados garante a correção;
- Com `synchronous_mode_strict=false`, o primário pode aceitar escritas sem standby síncrono; a disponibilidade aumenta, mas um failover pode perder escritas ainda não replicadas;
- O Nginx não repete um POST já enviado a uma instância que falhou, sem chave de idempotência, o reenvio do utilizador podia criar uma reserva duplicada;
- Ficheiros de configuração com fins de linha do Windows (CRLF) podem partir scripts dos containers; manter os scripts com fins de linha LF evita esse problema;
- A coerência entre relatório, slides e modelo de faltas exige revisão cruzada entre as áreas.

### Limitações

- Instâncias únicas de Nginx, HAProxy, Redis e broker MQTT;
- Patroni está configurado com `synchronous_mode_strict=false`: sem standby síncrono, o primário pode continuar a aceitar escritas, pelo que não se garante perda zero em todos os cenários de failover;
- Sem token CSRF nos formulários; 
- Sem tabela/serviço de auditoria e sem endpoints de recuperação TOTP;
- Certificados HTTPS/MQTT locais e não confiados automaticamente por telemóveis;
- Endereços IP e conectividade dependem da rede local; alguns hotspots isolam clientes.

### Evolução futura

As melhorias fora do âmbito desta versão incluem token CSRF nos formulários, auditoria de eventos de segurança e endpoints de recuperação TOTP. Os passos para atualizar credenciais e endereços IoT ao mudar de rede estão em `checkin_iot.md`.
