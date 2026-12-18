# StudySpot

Sistema distribuído de reserva de salas de estudo com autenticação de dois fatores (2FA), tolerância a faltas e validação de pedidos com IA (CSP). Projeto do 5.º semestre de Engenharia Informática (IADE – Universidade Europeia, 2026/2027), Grupo 6.

![Arquitetura final do StudySpot](_documentacao/02_imagens/img_16.png)

> As arquiteturas e capturas das entregas anteriores foram preservadas como registo histórico. A descrição detalhada da versão final está em [`arquitetura_sistema.md`](_documentacao/04_documentacao_tecnica/arquitetura_sistema.md).

## O que tem

- Login em dois passos com palavra-passe (Argon2) e código TOTP;
- Reservas validadas por um motor CSP próprio (capacidade, horário, sobreposição e limite de 4 h por dia), com lista de espera e alternativas;
- Duas instâncias dos serviços de autenticação e reservas e duas do cliente web, atrás de um Nginx com HTTPS;
- Redis para sessões, tentativas de login e locks; PostgreSQL gerido por Patroni, com dois nós, quorum etcd e encaminhamento pelo HAProxy;
- O modo síncrono do PostgreSQL é não estrito: privilegia disponibilidade, mas não garante perda zero se o líder falhar antes de replicar uma escrita;
- Sem reservas duplicadas: lock no Redis + `UNIQUE (sala_id, slot_inicio)` + chave de idempotência;
- Check-in por QR Code/MQTT e libertação automática configuráveis por variáveis de ambiente.

Os cenários de tolerância a faltas foram validados pela equipa. O serviço de autenticação e as aplicações usam o mesmo cluster Patroni através do HAProxy.

## Arranque rápido

```bash
cp .env.example .env        # preencher segredos e endereços locais
docker compose up -d
```

Para o primeiro arranque são necessários os certificados locais e o provisionamento MQTT. Para usar o telemóvel ou o ESP32, configura também o acesso na rede local. Segue [`checkin_iot.md`](_documentacao/04_documentacao_tecnica/checkin_iot.md).

Abrir https://localhost:8443.

## Documentação

Toda a documentação está em [`_documentacao/`](_documentacao/); o índice dos documentos técnicos está em [`_documentacao/04_documentacao_tecnica/README.md`](_documentacao/04_documentacao_tecnica/README.md). Os relatórios PDF das entregas anteriores são registos históricos.

## Equipa

Carlos Lima (20240740), Daniel Paulo (20240992), Filomeno Sabino (20241963) e Sávio Casimira (20240896).
