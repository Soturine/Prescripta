# Entrar com a conta da organização

A equipe pode entrar com a conta que já usa em outro lugar, se ele falar OpenID Connect (Keycloak, Entra ID, Google
Workspace e outros). É uma opção da instalação inteira. A entrada com e-mail e senha continua, e o portal do paciente não
usa esta opção.

## Como ligar

No provedor, cadastre um aplicativo web com código de autorização e PKCE, e o endereço de retorno
`https://SEU-ENDERECO/connect/login`. Depois:

| Variável | Valor |
| --- | --- |
| `PRESCRIPTA_OIDC_ISSUER` | O emissor, igual ao campo `issuer` de `/.well-known/openid-configuration` |
| `PRESCRIPTA_OIDC_CLIENT_ID` | O código do aplicativo |
| `PRESCRIPTA_OIDC_CLIENT_SECRET` | O segredo, quando o provedor exige um |
| `PRESCRIPTA_OIDC_NAME` | O nome no botão, como "Conta da rede" |
| `PRESCRIPTA_PUBLIC_URL` | Endereço público da interface, com `https` |

O código sempre vai com PKCE `S256`. Um provedor que anuncia só outro método é recusado; um que não diz nada, como o Entra ID, é
aceito. Ele precisa assinar com RS256, PS256 ou ES256.

## Como cada pessoa liga a conta

1. A pessoa entra com e-mail e senha.
2. Em **Segurança da conta**, escolhe ligar a conta externa e confirma a senha.
3. Da próxima vez, usa o botão na tela de entrada.

Uma conta externa serve a uma pessoa. Ligar outra troca a anterior. Trocar ou recuperar a senha desliga a conta externa, porque
quem recupera pode estar tirando da conta alguém que entrou nela.

## O que o Prescripta não faz

- **Não cria conta nem liga pelo e-mail.** Se bastasse o e-mail igual, quem criasse no provedor uma conta com o e-mail de
  outra pessoa entraria na dela. O e-mail nem é pedido: o único escopo é `openid`.
- **Não dispensa o segundo fator.** Quem o ligou no Prescripta continua a informá-lo.
- **Não guarda o identificador de fora.** Fica um hash do emissor com o identificador, e nenhum código de acesso.
- **Não encerra a sessão quando a conta externa é desligada.** Ao tirar alguém da equipe, tire também no Prescripta: isso
  fecha a entrada por qualquer caminho.

## Verificado

Em teste automático, contra um provedor fictício local com HTTP e assinatura RSA de verdade: emissor, destino, `nonce`,
prazo, assinatura trocada, `alg` nenhum e HS256, troca de chave, volta em outro navegador, código repetido e conta já
ligada a outra pessoa. **Não executado** com um provedor real.
