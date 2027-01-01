# Demonstração no navegador

<https://soturine.github.io/Prescripta/demo/>

A demonstração abre o Prescripta inteiro em uma aba, sem instalar e sem servidor. A interface é a do projeto, e
as respostas vêm da mesma API em Python, executada no navegador pelo [Pyodide](https://pyodide.org). As regras
clínicas não foram copiadas nem alteradas.

## O que a pessoa pode fazer

Entrar com qualquer um dos perfis de demonstração, cadastrar, anexar um laudo fictício em PDF, checar uma
prescrição e baixar relatórios. Tudo fica na memória da aba e some ao recarregar. Só o idioma e o tema
escolhidos ficam salvos no navegador.

**Ver como paciente**, no alto da página, abre o [portal](../user-guide/portal-for-patients.md) com o mesmo banco. Dá para
pedir um horário como paciente, voltar e aprovar como recepção. As duas entradas continuam valendo.

## O que é diferente da instalação

| Ponto | Na demonstração |
| --- | --- |
| Banco | SQLite na memória, com os pacientes fictícios do projeto |
| IA externa | Desligada; ninguém consegue gravar chave ou trocar de provedor |
| Comparações estatísticas da Pesquisa | Indisponíveis: as bibliotecas são pesadas demais para a página |
| Conexões com outros sistemas | Dá para pedir, aprovar e encerrar. O código não funciona, porque não há servidor para recebê-lo |
| Endereços de convite | Só funcionam na mesma aba: outra aba é outro banco |
| Leitura de PDF | O mesmo leitor, isolado pela aba em vez de um processo separado |
| Criptografia de campos | Sem sigilo, porque só há dado fictício na memória da própria pessoa |
| Senhas | Públicas, com custo de verificação reduzido para abrir mais rápido |

Por isso a demonstração não serve de evidência de segurança, desempenho ou isolamento entre instituições.
Não digite dados reais.

## Privacidade

A página baixa cerca de 20 MB do próprio site. Depois disso, o código em Python não tem acesso à rede: um
pedido a qualquer endereço falha. Os testes reprovam a página se ela buscar algo em outro servidor.

## Montar e testar

```bash
cd frontend
npm ci
npm run demo:build
npm run demo:preview
npm run demo:test
```

O endereço da prévia é <http://127.0.0.1:4180/Prescripta/demo/>. O resultado fica em `_demo/`, fora do Git.

- `frontend/demo/`: página, worker e adaptação do Python ao navegador.
- `frontend/demo/runtime.lock.json`: endereço e SHA-256 de cada arquivo de terceiros.
- `scripts/build_demo.mjs`: confere os hashes, monta os arquivos e reúne as licenças.
- `scripts/update_demo_lock.py`: alinha as bibliotecas com `backend/requirements-lock.txt`. A CI avisa quando
  ficam diferentes, sem reprovar.

A CI abre a demonstração em Chromium, Firefox e WebKit. O workflow `pages.yml` repete o teste em Chromium antes de
publicar, a cada mudança na `main` que afete a API ou a interface.
