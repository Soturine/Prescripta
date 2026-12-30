# Início rápido

Escolha um caminho. Docker é o mais simples para avaliar. O modo nativo é melhor para alterar o
código. Use apenas dados fictícios nos dois.

## Avaliar com Docker

Você precisa do Docker com Compose v2.

```bash
git clone https://github.com/Soturine/Prescripta.git
cd Prescripta
docker compose up --build
```

| O quê | Endereço |
| --- | --- |
| Aplicação | <http://localhost:8080> |
| Documentação da API | <http://localhost:8000/docs> |
| Pronto para receber tráfego | <http://localhost:8000/ready> |

O Compose funciona sem `.env`. Copie `.env.example` para `.env` só quando quiser mudar portas ou
opções. As portas são publicadas apenas em `127.0.0.1`.

Para parar e manter os dados, use `docker compose down`. Para apagar também o banco demonstrativo, use
`docker compose down --volumes`.

## Rodar sem Docker

Você precisa de Python 3.12 ou mais novo e Node.js 24 ou mais novo.

No Windows:

```powershell
.\scripts\prescripta.ps1 setup
.\scripts\prescripta.ps1 start --open
```

No Linux ou macOS:

```bash
./scripts/prescripta.sh setup
./scripts/prescripta.sh start --open
```

Se o Windows recusar o script, rode
`powershell -ExecutionPolicy Bypass -File scripts\prescripta.ps1 setup`.

| O quê | Endereço |
| --- | --- |
| Aplicação | <http://127.0.0.1:5173> |
| Documentação da API | <http://127.0.0.1:8000/docs> |

`Ctrl+C` encerra os dois processos. Os demais comandos estão no
[setup local](../getting-started/local-setup.md).

## Entrar

A tela de login lista os perfis demonstrativos e preenche a senha com um clique. Para começar pelo
percurso clínico, use `medico@prescripta.local` com a senha `Medico@12345`. As contas são públicas,
existem só no banco demonstrativo e estão na [tabela de perfis](../../README.md#perfis-demonstrativos).

Depois de entrar, siga a [jornada inicial](../product/first-run-user-journey.md). Se algo falhar,
consulte a [solução de problemas](troubleshooting.md).
