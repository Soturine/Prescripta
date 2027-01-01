# Contratos de importação

A importação traduz um arquivo externo para registros pendentes. Ela não escreve no prontuário: uma pessoa aceita ou
rejeita cada item na [reconciliação](../interoperability/clinical-reconciliation.md).

| Entrada | Rota | Código |
| --- | --- | --- |
| `Bundle` FHIR em JSON | `POST /api/integrations/fhir/import-bundle` | `adapters/fhir/fhir_bundle_importer.py` |
| JSON simples | `POST /api/integrations/json/import` | `adapters/json/generic_json_importer.py` |
| CSV de medicamentos, condições e alergias | `POST /api/integrations/csv/import` | `adapters/csv/csv_importer.py` |

O código fica em `backend/app/integrations`. Há arquivos de exemplo em [dados fictícios](sample-payloads.md), e os recursos
FHIR aceitos estão em [mapeamento FHIR](../interoperability/fhir-mapping.md).

## Regras

- Cada lote declara sistema de origem, finalidade e consentimento ou base legal.
- O registro de origem fica guardado ao lado do valor normalizado.
- Valor importado e valor local aparecem lado a lado. Um não substitui o outro sem decisão humana auditada.
- O `Bundle` tem limites: tipo `collection`, 1 MB, 200 entradas, 20.000 nós, profundidade 32 e anexo de 256 KiB.

## Respostas

| Código | Quando |
| --- | --- |
| 401 ou 403 | falta sessão ou permissão |
| 404 | o lote ou o paciente não existe para quem pediu |
| 409 | conflito com o cadastro, ou chave de idempotência repetida com outro conteúdo |
| 422 | conteúdo inválido; nada é aplicado |

Repetir o pedido com a mesma chave e o mesmo conteúdo devolve o lote já criado.

## Antes de usar uma fonte real

Uma fonte real exige API oficial, contrato, base legal, finalidade, minimização, retenção, resposta a incidente e aprovação
da instituição. Não automatize login em portal nem faça scraping. Veja
[privacidade e LGPD](../security/privacy-and-lgpd.md) e [rede de saída](../security/outbound-network.md).
