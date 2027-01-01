# Privacidade nos relatórios

## Modo anonimizado

O modo `anonymized` reduz identificadores diretos: o nome vira uma referência como `Paciente #P-00042`, e CPF, CNS, telefone,
e-mail, endereço e identificadores externos ficam de fora ou mascarados. Isso é pseudonimização, não anonimização: a combinação de
idade, condições e datas ainda pode identificar alguém.

O hash do `ReportEvidenceBundle` muda com o modo, porque o conteúdo também muda.

## IA

Todo relatório é tratado como dado sensível. A narrativa por IA só usa provedor local autorizado e recebe o pacote sem
identificador direto, chave ou token. Com provedor externo, chamada desligada, erro, JSON inválido, campo reservado ou fonte
inexistente, o texto é o local, e o relatório registra isso. Veja [configuração de IA](../ai/provider-configuration.md).
