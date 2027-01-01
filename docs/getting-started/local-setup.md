# Setup local

Um único programa cuida do ambiente nativo: `scripts/prescripta.py`. Os atalhos `prescripta.ps1` e
`prescripta.sh` só encontram o Python certo e repassam o comando.

## Comandos

Os exemplos usam o atalho do Windows. No Linux e no macOS, troque por `./scripts/prescripta.sh`.

| Comando | O que faz |
| --- | --- |
| `prescripta.ps1 check` | Mostra o que está instalado e o que falta |
| `prescripta.ps1 setup` | Cria `.venv`, instala as dependências travadas e cria `.env` se não existir |
| `prescripta.ps1 setup --runtime-only` | Instala sem as ferramentas de teste |
| `prescripta.ps1 start` | Inicia a API, espera ela ficar pronta e inicia a interface no mesmo terminal |
| `prescripta.ps1 status` | Diz se a API e a interface estão respondendo |
| `prescripta.ps1 test` | Roda lint, tipos, testes e cobertura; não inclui os testes de navegador |
| `prescripta.ps1 reset-demo` | Recria o banco SQLite demonstrativo, depois de confirmar |

O setup usa `npm ci` e o arquivo de versões travadas do Python, então instala as mesmas versões da CI.

## Portas

```powershell
.\scripts\prescripta.ps1 start --backend-port 8010 --frontend-port 5174
```

O CORS e o endereço da API acompanham as portas escolhidas. Se uma porta estiver ocupada, o comando
avisa antes de iniciar e não encerra o programa que a usa.

Outras opções: `--open` abre o navegador e `--reload` recarrega a API quando o código muda.

## Versões

| Ferramenta | Mínimo | Referência da CI |
| --- | --- | --- |
| Python | 3.12 | 3.12 |
| Node.js | 24 | 26 |
| npm | 11.18.0 | 11.18.0 |

## Variáveis úteis

| Variável | Uso |
| --- | --- |
| `PRESCRIPTA_ENV` | `development` libera seed e contas demonstrativas |
| `PRESCRIPTA_DATABASE_URL` | SQLite local por padrão |
| `PRESCRIPTA_AI_ENABLE_EXTERNAL_CALLS` | `false` por padrão |
| `PRESCRIPTA_SECRET_KEY` | Assina as sessões e cifra os segredos do segundo fator; troque o valor de exemplo fora da demonstração |
| `PRESCRIPTA_CONFIG_ENCRYPTION_KEY` | Cifra só as chaves de IA salvas pela tela |
| `PRESCRIPTA_PLATFORM_INSTITUTION_ID` | Instituição que administra a IA da instalação; `demo` por padrão |
| `PRESCRIPTA_PUBLIC_BOOKING_ENABLED` | `false` por padrão; ver [agenda](../product/clinic-operations.md) |

As variáveis comuns, com comentários, estão em `.env.example`. As de IA, busca de evidência e OCR estão em
[configuração de IA e serviços externos](../ai/provider-configuration.md).

## Saúde

- `GET /health` diz que o processo está vivo e não consulta o banco.
- `GET /ready` diz que o banco responde e, fora do modo local, que o esquema está na versão da API. Responde `503` quando
  não.
- `GET /api/health` mostra versão e ambiente, sem segredos.

## Banco demonstrativo

As tabelas do SQLite local são criadas a partir dos modelos quando a API inicia; não há migração nem conversão. Se o arquivo
for de outra versão, a API não inicia, não altera o arquivo e diz qual comando recria os dados fictícios:

```powershell
python scripts/prescripta.py reset-demo
```

`reset-demo` apaga somente o arquivo SQLite dentro deste repositório. Ele não toca no volume do Docker
nem em outro banco configurado em `PRESCRIPTA_DATABASE_URL`. Nunca coloque dados reais de paciente nesse banco.
