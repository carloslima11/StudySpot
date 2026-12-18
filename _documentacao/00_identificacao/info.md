# Identificação do projeto

1. **Título:** StudySpot - Sistema distribuído de reserva de salas de estudo com 2FA e check-in IoT

2. **Ano letivo:** 2026/2027

3. **Semestre:** 5º

4. **Curso envolvido:** Licenciatura em Engenharia Informática (IADE – Universidade Europeia)

5. **Unidades curriculares:** 
* Projeto de Desenvolvimento de Software; 
* Engenharia de Software; 
* Segurança Informática; 
* Sistemas Distribuídos; 
* Inteligência Artificial.

6. **Docentes:** 
* Rui Pascoal e Miguel Boavida (Projeto); 
* Rui Ramos (Engenharia de Software); 
* Sérgio Nunes e Pedro Brandão (Segurança Informática); 
* Pedro Rosa (Sistemas Distribuídos); 
* Samuel Gomes (Inteligência Artificial).

7. **Estudantes participantes (Grupo 6):** 
* Carlos Alexandre Avelino Lima – 20240740 – L-EIF - 26/27 - D02 – 20240740@iade.pt; 
* Filomeno João Chiquete Sabino – 20241963 – L-EIF - 26/27 - D02 – 20241963@iade.pt;
* Savio Netxitxi da Silva Casimira – 20240896 – L-EIF - 26/27 - D02 – 20240896@iade.pt;
* Daniel Alexandre Mbeya Paulo – 20240992 – L-EIF - 26/27 - D02 – 20240992@iade.pt.

8. **Palavras-chave:** reserva de salas, sistemas distribuídos, tolerância a faltas, replicação síncrona não estrita, idempotência, locks distribuídos, segurança informática, autenticação de dois fatores, TOTP, Argon2, inteligência artificial, CSP, IoT, MQTT, Docker.

9. **Tecnologias utilizadas:** Python 3.12, FastAPI, Flask, Flask-Session, Gunicorn, SQLAlchemy, Alembic, PostgreSQL 18 gerido por Patroni, etcd e HAProxy, Redis 7, Nginx, Eclipse Mosquitto (MQTT/TLS), paho-mqtt, segno (QR Codes), argon2-cffi, PyOTP, cryptography (AES-GCM), PlatformIO, pytest, Docker, Docker Compose, GitHub e ClickUp.

10. **Entregas:**
* 1.ª entrega (11/10/2026): análise e conceptualização;
* 2.ª entrega (15/11/2026): protótipo distribuído funcional;
* 3.ª entrega (20/12/2026): check-in IoT, realocação automática e versão final.

11. **Resumo curto:**

O StudySpot é um sistema distribuído de reserva de salas de estudo universitárias, com autenticação TOTP, validação de pedidos por um motor CSP e check-in por QR Code/MQTT. A composição atual inclui duas instâncias dos serviços de autenticação e reservas e duas do cliente web, atrás de Nginx. O PostgreSQL é gerido por Patroni, com dois nós, três membros etcd e HAProxy. A replicação síncrona está configurada como não estrita: favorece disponibilidade, mas não garante perda zero em todos os cenários de failover. O check-in e a tarefa de libertação automática são configuráveis por ambiente. Locks Redis, restrições `UNIQUE` e chaves de idempotência protegem contra reservas duplicadas. A arquitetura final está em `02_imagens/img_16.png`; os relatórios PDF das entregas anteriores documentam os estados apresentados nessas datas.
