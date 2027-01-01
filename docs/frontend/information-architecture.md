# Arquitetura da informação

## Navegação principal

```text
Início
Cuidado e segurança
  Agenda · Pacientes · Portal do paciente · Meus registros · Medicamentos
  Checagem clínica · Farmácia clínica · Reconciliação
Administração
  Financeiro · Estoque de insumos
Evidência
  Protocolos · Relatórios · Evidências
Pesquisa
  Pesquisa e RWE
Governança
  Auditoria · IA assistiva · Acessos e perfis · Modelos de registro · Organização · Plataforma
Ajuda
```

Os destinos ficam em `frontend/src/config/routes.ts` e dependem das capacidades da sessão e dos módulos da organização.
**Plataforma** só aparece para quem opera a instalação. Em mobile, as tarefas principais ficam na barra inferior e o conjunto completo no drawer.

## Profundidade progressiva

A ação e o estado principal aparecem primeiro. Detalhes técnicos, filtros avançados e payload de auditoria ficam em disclosure controlado. A checagem usa cinco etapas: paciente, medicamentos, contexto, checagem e resultado. Research mantém estudos, coortes, concept sets, desfechos, runs, qualidade e proveniência no mesmo workspace conceitual.

## Estados

Loading, vazio, erro, offline e acesso negado têm significados diferentes. Estados vazios são específicos de intervenção, estudo, evidência ou evento e oferecem ação ou ajuda adequada. Resultado vazio nunca é apresentado como ausência de risco.
