import type { SupportedLocale } from "../src/i18n";

type Text = Record<SupportedLocale, string>;
export type TourStep = {
  /** Endereço da tela, sem o `#`. */
  route: string;
  /** O que destacar. Só seletor que não muda com o idioma. */
  spot: string;
  text: Text;
};
export type Tour = { id: string; account: [email: string, password: string] | null; title: Text; steps: TourStep[] };

const text = (pt: string, en: string, es: string): Text => ({ "pt-BR": pt, "en-US": en, "es-ES": es });

/** Cada roteiro entra com a conta fictícia de quem faz aquele trabalho. `null` é o portal do paciente. */
export const TOURS: Tour[] = [
  {
    id: "check",
    account: ["medico@prescripta.local", "Medico@12345"],
    title: text("Médica: uma prescrição bloqueada", "Physician: a blocked prescription", "Médica: una prescripción bloqueada"),
    steps: [
      {
        route: "/prescription-check",
        spot: '[name="patient_id"]',
        text: text(
          "Escolha a primeira paciente da lista. O prontuário dela já registra alergia a dipirona.",
          "Pick the first patient on the list. Her record already shows an allergy to dipyrone.",
          "Elija a la primera paciente de la lista. Su historia ya registra alergia a la dipirona.",
        ),
      },
      {
        route: "/prescription-check",
        spot: '[name="medication_id"]',
        text: text(
          "Escolha Novalgina Demo, com dose 500, 3 vezes ao dia, via oral. O nome comercial é diferente do nome da alergia.",
          "Pick Novalgina Demo, dose 500, 3 times a day, oral. The brand name is not the name of the allergy.",
          "Elija Novalgina Demo, con dosis 500, 3 veces al día, vía oral. El nombre comercial no es el nombre de la alergia.",
        ),
      },
      {
        route: "/prescription-check",
        spot: 'main form button[type="submit"]',
        text: text(
          "Execute a checagem. O sistema reconhece a substância, bloqueia e mostra a regra, a fonte e o que ainda falta saber.",
          "Run the check. The system recognises the substance, blocks it, and shows the rule, the source and what is still unknown.",
          "Ejecute la comprobación. El sistema reconoce la sustancia, la bloquea y muestra la regla, la fuente y lo que falta saber.",
        ),
      },
      {
        route: "/patients/1",
        spot: "main h1",
        text: text(
          "No prontuário, cada informação diz de onde veio. Um laudo só entra depois de alguém revisar item por item.",
          "In the record, each piece of information says where it came from. A report only goes in after someone reviews it item by item.",
          "En la historia, cada dato dice de dónde vino. Un informe solo entra después de que alguien lo revise punto por punto.",
        ),
      },
    ],
  },
  {
    id: "reception",
    account: ["recepcao@prescripta.local", "Recepcao@12345"],
    title: text("Recepção: um dia da clínica", "Front desk: a day at the clinic", "Recepción: un día en la clínica"),
    steps: [
      {
        route: "/schedule",
        spot: "main h1",
        text: text(
          "A agenda de hoje, com horários próximos de agora. A recepção marca e recebe, mas não abre o prontuário.",
          "Today's schedule, with times close to now. The front desk books and welcomes, but cannot open the clinical record.",
          "La agenda de hoy, con horas cercanas a la actual. Recepción cita y recibe, pero no abre la historia clínica.",
        ),
      },
      {
        route: "/schedule?tab=requested",
        spot: 'main [role="tab"][aria-selected="true"]',
        text: text(
          "Estes pedidos vieram do portal do paciente. Abra um e responda: o paciente vê a resposta no portal.",
          "These requests came from the patient portal. Open one and answer it: the patient sees the answer there.",
          "Estas solicitudes llegaron del portal del paciente. Abra una y responda: el paciente ve la respuesta en el portal.",
        ),
      },
      {
        route: "/finance",
        spot: "main h1",
        text: text(
          "Marque um atendimento, crie a cobrança e registre o recebimento. Nenhum dinheiro se move de verdade.",
          "Select a visit, create the charge and record the payment. No real money moves.",
          "Marque una consulta, cree el cobro y registre el pago. No se mueve dinero real.",
        ),
      },
    ],
  },
  {
    id: "pharmacy",
    account: ["farmacia@prescripta.local", "Farmacia@12345"],
    title: text("Farmácia: conferir e intervir", "Pharmacy: check and step in", "Farmacia: revisar e intervenir"),
    steps: [
      {
        route: "/pharmacy",
        spot: "main h1",
        text: text(
          "A farmácia registra o que encontrou e acompanha a resposta de quem prescreveu.",
          "Pharmacy records what it found and follows the prescriber's answer.",
          "Farmacia registra lo que encontró y sigue la respuesta de quien prescribió.",
        ),
      },
      {
        route: "/medications",
        spot: "main h1",
        text: text(
          "O catálogo separa marca, princípio ativo e fonte, e diz o que já foi revisado por alguém.",
          "The catalogue separates brand, active ingredient and source, and says what someone has already reviewed.",
          "El catálogo separa marca, principio activo y fuente, y dice lo que alguien ya ha revisado.",
        ),
      },
      {
        route: "/clinical-imports",
        spot: "main h1",
        text: text(
          "Dados de outro sistema chegam como proposta. Cada item é aceito ou recusado por uma pessoa.",
          "Data from another system arrives as a proposal. A person accepts or refuses each item.",
          "Los datos de otro sistema llegan como propuesta. Una persona acepta o rechaza cada punto.",
        ),
      },
    ],
  },
  {
    id: "psychology",
    account: ["psicologia@prescripta.local", "Psicologia@12345"],
    title: text("Psicologia: registrar e trocar de clínica", "Psychology: write notes and change clinic", "Psicología: registrar y cambiar de clínica"),
    steps: [
      {
        route: "/records",
        spot: "main h1",
        text: text(
          "Cada profissão escreve no próprio modelo. Um registro assinado não muda: a correção vira um novo registro ligado a ele.",
          "Each profession writes in its own template. A signed note does not change: a correction becomes a new note linked to it.",
          "Cada profesión escribe en su propio modelo. Un registro firmado no cambia: la corrección es un registro nuevo vinculado a él.",
        ),
      },
      {
        route: "/records",
        spot: "header details > summary",
        text: text(
          "Esta profissional atende em duas clínicas. Troque aqui: pacientes, menu e permissões mudam juntos.",
          "This professional works at two clinics. Change here: patients, menu and permissions change together.",
          "Esta profesional atiende en dos clínicas. Cambie aquí: pacientes, menú y permisos cambian juntos.",
        ),
      },
    ],
  },
  {
    id: "management",
    account: ["admin@prescripta.local", "Admin@12345"],
    title: text("Gestão: organizar a clínica", "Management: run the clinic", "Gestión: organizar la clínica"),
    steps: [
      {
        route: "/organization",
        spot: "main h1",
        text: text(
          "Aqui a clínica escolhe especialidades e módulos. O que ela não usa sai do menu de todos.",
          "Here the clinic chooses its specialties and modules. What it does not use leaves everyone's menu.",
          "Aquí la clínica elige especialidades y módulos. Lo que no usa sale del menú de todos.",
        ),
      },
      {
        route: "/users",
        spot: "main h1",
        text: text(
          "Cada pessoa recebe só as permissões da profissão dela. Quem administra não vê prontuário por isso.",
          "Each person gets only the permissions of their profession. Managing the clinic does not open clinical records.",
          "Cada persona recibe solo los permisos de su profesión. Administrar no abre la historia clínica.",
        ),
      },
      {
        route: "/stock",
        spot: "main h1",
        text: text(
          "Insumos por lote e validade. O que vence primeiro sai primeiro.",
          "Supplies by batch and expiry date. What expires first leaves first.",
          "Insumos por lote y caducidad. Lo que caduca primero sale primero.",
        ),
      },
    ],
  },
  {
    id: "research",
    account: ["pesquisa@prescripta.local", "Pesquisa@12345"],
    title: text("Pesquisa: do estudo ao resultado", "Research: from study to result", "Investigación: del estudio al resultado"),
    steps: [
      {
        route: "/research",
        spot: "main h1",
        text: text(
          "Um estudo define o grupo, a pergunta e o método antes de calcular. Os números vêm do programa, nunca da IA.",
          "A study sets the group, the question and the method before calculating. The numbers come from the program, never from AI.",
          "Un estudio define el grupo, la pregunta y el método antes de calcular. Los números salen del programa, nunca de la IA.",
        ),
      },
      {
        route: "/evidence",
        spot: "main h1",
        text: text(
          "As fontes ficam aqui, com país, versão e quem revisou.",
          "Sources live here, with country, version and who reviewed them.",
          "Las fuentes están aquí, con país, versión y quién las revisó.",
        ),
      },
    ],
  },
  {
    id: "patient",
    account: null,
    title: text("Paciente: pedir um horário", "Patient: ask for an appointment", "Paciente: pedir una cita"),
    steps: [
      {
        route: "/portal/demo",
        spot: "main h1",
        text: text(
          "Este é o aplicativo do paciente, separado do da equipe. Preencha com a conta fictícia, entre e peça um horário.",
          "This is the patient's app, separate from the staff one. Fill in the made-up account, sign in and ask for a time.",
          "Esta es la aplicación del paciente, separada de la del equipo. Rellene con la cuenta ficticia, entre y pida una hora.",
        ),
      },
    ],
  },
];
