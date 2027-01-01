"""Escreve storyboards/tour.json. Os três idiomas lado a lado, para que nenhum fique para trás."""
import json
from pathlib import Path

L = ("pt-BR", "en-US", "es-ES")
tr = lambda *v: dict(zip(L, v, strict=True))
play = lambda step, speed=1.3, **k: {"play": step, "speed": speed, **k}


def line(pt, en, es, *beats, **k):
    return {"say": tr(pt, en, es), **({"beats": list(beats)} if beats else {}), **k}


def scene(id, chapter, lines, **k):
    return {"id": id, **k, "chapter": tr(*chapter), "lines": lines}


REPO = "github.com/Soturine/Prescripta"
NUMBERS = json.loads((Path(__file__).parent / "numbers.json").read_text("utf-8"))
thousands = lambda n: (f"{n:,}".replace(",", "."), f"{n:,}", f"{n:,}".replace(",", "."))
number = lambda key: NUMBERS[key]

scenes = [
    scene("title", ("O que é o Prescripta", "What Prescripta is", "Qué es Prescripta"), [
        line("Este é o Prescripta: um sistema aberto para clínicas em que várias profissões cuidam das mesmas pessoas.",
             "This is Prescripta: an open-source system for clinics where several professions care for the same people.",
             "Esto es Prescripta: un sistema abierto para clínicas en las que varias profesiones atienden a las mismas personas.",
             {"at": 0.45, "show": 3}, {"at": 0.75, "show": 6}),
        line("É um projeto educacional. Não passou por validação clínica, e tudo o que você vai ver usa pessoas inventadas.",
             "It is an educational project. It has not been clinically validated, and everyone you are about to see is made up.",
             "Es un proyecto educativo. No ha pasado por una validación clínica, y todas las personas que verá son inventadas."),
    ], card="title", text=tr(
        {"headline": "Um dia na clínica, com segurança na prescrição", "note": "Projeto educacional de código aberto. Somente dados fictícios.", "chips": ["Agenda", "Registros", "Portal", "Farmácia", "Financeiro", "Pesquisa"]},
        {"headline": "A day at the clinic, with safer prescribing", "note": "Open-source educational project. Fictional data only.", "chips": ["Schedule", "Visit notes", "Portal", "Pharmacy", "Finance", "Research"]},
        {"headline": "Un día en la clínica, con prescripciones más seguras", "note": "Proyecto educativo de código abierto. Solo datos ficticios.", "chips": ["Agenda", "Registros", "Portal", "Farmacia", "Finanzas", "Investigación"]})),

    scene("start", ("Experimentar sem instalar", "Try it with nothing to install", "Probarlo sin instalar nada"), [
        line("Você não precisa instalar nada para conhecer. A demonstração roda inteira no seu navegador, em três idiomas, com tema claro ou escuro.",
             "You don't need to install anything to look around. The demo runs entirely in your browser, in three languages, in a light or dark theme.",
             "No necesita instalar nada para conocerlo. La demostración funciona entera en su navegador, en tres idiomas, con tema claro u oscuro.",
             play("page", 1.1, at=0.45)),
        line("Cada botão entra com uma função da clínica, e os roteiros mostram o caminho passo a passo.",
             "Each button signs you in with a different job, and the guided tours walk you through it step by step.",
             "Cada botón entra con una función de la clínica, y los recorridos muestran el camino paso a paso.",
             play("accounts", 1.2), play("tours", 1.1, at=0.5)),
        line("Vamos acompanhar um dia, com uma paciente fictícia: a Ana.",
             "Let's follow one day, with a fictional patient called Ana.",
             "Vamos a seguir un día, con una paciente ficticia: Ana."),
    ], clip="start"),

    scene("portal", ("A paciente pede um horário", "The patient asks for a visit", "La paciente pide una cita"), [
        line("Do telefone, a Ana entra no portal da clínica. Ali ficam os horários dela e os documentos que a equipe liberou.",
             "On her phone, Ana signs in to the clinic's portal. Her visits are there, along with the documents the team has shared.",
             "Desde el móvil, Ana entra en el portal de la clínica. Allí están sus citas y los documentos que el equipo ha compartido.",
             play("open", 1.4), play("enter", 1.3), {"at": 0.5, "show": 1}),
        line("Ela escolhe o atendimento, um horário livre, e envia o pedido. O horário fica guardado até a clínica responder.",
             "She picks the kind of visit and a free time, and sends her request. The time is held until the clinic answers.",
             "Elige el tipo de atención y una hora libre, y envía la petición. La hora queda reservada hasta que la clínica responda.",
             play("ask", 1.3), {"at": 0.6, "show": 2}),
        line("O portal nunca abre o prontuário. Ela vê só o que foi liberado, e a equipe pode retirar quando precisar.",
             "The portal never opens the medical record. Ana sees only what was shared, and the team can take it back.",
             "El portal nunca abre la historia clínica. Ana ve solo lo que se ha compartido, y el equipo puede retirarlo.",
             {"at": 0.1, "show": 3}),
    ], clip="portal", text=tr(
        {"points": ["Horários e documentos no telefone", "Pedido guardado até a resposta", "Nunca abre o prontuário"]},
        {"points": ["Visits and documents on the phone", "Time held until the clinic answers", "Never opens the medical record"]},
        {"points": ["Citas y documentos en el móvil", "Hora reservada hasta la respuesta", "Nunca abre la historia clínica"]})),

    scene("reception", ("Recepção e agenda", "Front desk and schedule", "Recepción y agenda"), [
        line("Na recepção, a agenda do dia já está aberta: quem vem, quem chegou, e com qual profissional.",
             "At the front desk, today's schedule is already open: who is coming, who has arrived, and who will see them.",
             "En recepción, la agenda del día ya está abierta: quién viene, quién ha llegado y con qué profesional.",
             play("sign-in", 1.4), play("day", 1.1)),
        line("Os pedidos feitos no portal chegam aqui. Com um clique o horário é aprovado, e o histórico mostra o que aconteceu.",
             "Requests from the portal land here. One click approves the visit, and its history shows what happened.",
             "Las peticiones del portal llegan aquí. Con un clic se aprueba la cita, y el historial muestra lo que ha pasado.",
             play("requests", 1.1), play("answer", 1.1)),
        line("Marcar um horário não dá acesso ao prontuário. Para isso, é preciso ter vínculo de cuidado com a pessoa.",
             "Booking a visit gives no access to the medical record. For that, you need to be part of the person's care.",
             "Dar una cita no da acceso a la historia clínica. Para eso hay que participar en la atención de esa persona."),
    ], clip="reception"),

    scene("record", ("Registro por profissão", "Notes for each profession", "Registro por profesión"), [
        line("Cada profissão escreve no próprio modelo de registro. Este é o da fisioterapia, com dor, função e plano.",
             "Each profession writes in its own kind of note. This one is from physiotherapy, with pain, function and plan.",
             "Cada profesión escribe en su propio modelo de registro. Este es el de fisioterapia, con dolor, función y plan.",
             play("sign-in", 1.6), play("open", 1.5), play("signed", 1.2)),
        line("Depois de assinado, o texto não muda mais. Se houver erro, a correção fica ao lado, com o motivo, e as duas versões continuam visíveis.",
             "Once signed, the text never changes. If something is wrong, the correction goes alongside it, with the reason, and both stay visible.",
             "Una vez firmado, el texto ya no cambia. Si hay un error, la corrección se añade al lado, con el motivo, y ambas versiones quedan visibles.",
             play("correct", 1.0, at=0.15)),
    ], clip="record"),

    scene("document", ("Um laudo que chega em papel", "A report that arrives on paper", "Un informe que llega en papel"), [
        line("A Ana trouxe um laudo antigo. O médico anexa o arquivo, e o sistema lê o texto.",
             "Ana has brought an old report. The physician attaches the file, and the system reads the text.",
             "Ana ha traído un informe antiguo. El médico adjunta el archivo, y el sistema lee el texto.",
             play("sign-in", 1.8), play("open", 1.7), play("attach", 1.3)),
        line("Ele separa possíveis alergias e remédios, e mostra a frase e a página de onde cada item saiu. A diabetes é da mãe, então fica fora da lista.",
             "It picks out possible allergies and medicines, and shows the sentence and page each one came from. The diabetes is her mother's, so it stays off the list.",
             "Separa posibles alergias y medicamentos, y muestra la frase y la página de donde sale cada uno. La diabetes es de la madre, así que queda fuera de la lista.",
             play("review", 1.0), {"at": 0.25, "zoom": "items", "spotlight": "items"}),
        line("Nada entra sozinho na ficha. O médico aceita a alergia, e o que ele não marcou fica registrado como rejeitado.",
             "Nothing enters the chart by itself. The physician accepts the allergy, and whatever is left unticked is recorded as rejected.",
             "Nada entra solo en la ficha. El médico acepta la alergia, y lo que no ha marcado queda registrado como rechazado.",
             {"at": 0, "zoom": None, "spotlight": None}, play("accept", 1.0, at=0.12)),
    ], clip="document"),

    scene("check", ("Uma prescrição bloqueada", "A blocked prescription", "Una prescripción bloqueada"), [
        line("Agora, a prescrição. O médico escolhe a Ana, a Novalgina, e informa dose, frequência e via.",
             "Now, the prescription. The physician picks Ana and Novalgina, a pain reliever, then sets the dose, how often, and the route.",
             "Ahora, la prescripción. El médico elige a Ana y Novalgina, un analgésico, e indica la dosis, la frecuencia y la vía.",
             play("open", 1.5), play("fill", 1.7), play("run", 1.4)),
        line("A prescrição foi bloqueada. A Ana tem alergia registrada a dipirona, que é o princípio ativo da Novalgina.",
             "The prescription is blocked. Ana has a recorded allergy to dipyrone, the active ingredient in Novalgina. The app is in English, but the rule text is still in Portuguese.",
             "La prescripción queda bloqueada. Ana tiene registrada una alergia a la dipirona, el principio activo de Novalgina. La aplicación está en español, pero el texto de la regla sigue en portugués.",
             {"at": 0, "zoom": "blocked-area", "spotlight": "blocked"}, {"at": 0.3, "play": "finding", "zoom": "finding", "spotlight": "finding"}),
        line("Quem decide é uma regra fixa, que dá sempre a mesma resposta para os mesmos dados. A inteligência artificial pode explicar, mas nunca muda o resultado.",
             "A fixed rule makes the decision, and the same data always gets the same answer. Artificial intelligence may explain it, but it never changes the result.",
             "Decide una regla fija, que da siempre la misma respuesta a los mismos datos. La inteligencia artificial puede explicarla, pero nunca cambia el resultado."),
        line("E quando falta informação, ele avisa. Para o Carlos, o sistema responde que não há dados suficientes, em vez de arriscar uma conclusão.",
             "And when something is missing, it says so. For Carlos, the answer is that there isn't enough data, rather than a guess.",
             "Y cuando falta información, avisa. Para Carlos, el sistema responde que no hay datos suficientes, en lugar de arriesgar una conclusión.",
             {"at": 0, "zoom": None, "spotlight": None}, play("second", 2.0), {"at": 0.98, "zoom": "missing", "spotlight": "missing"}, after=0.9),
    ], clip="check"),

    scene("pharmacy", ("Farmácia, catálogo e estoque", "Pharmacy, catalogue and stock", "Farmacia, catálogo y existencias"), [
        line("A farmácia confere o caso por conta própria, registra uma intervenção, e espera a resposta de quem prescreveu.",
             "The pharmacist reviews the case independently, records an intervention, and waits for the prescriber's answer.",
             "La farmacia revisa el caso por su cuenta, registra una intervención y espera la respuesta de quien prescribió.",
             play("sign-in", 1.6), play("interventions", 1.2)),
        line("No catálogo, cada medicamento mostra de onde veio o dado e se alguém já revisou. O que falta revisar aparece como pendente.",
             "In the catalogue, every medicine shows where its data came from and whether someone has reviewed it. Anything unreviewed is marked as pending.",
             "En el catálogo, cada medicamento muestra de dónde viene el dato y si alguien lo ha revisado. Lo que falta por revisar aparece como pendiente.",
             play("catalogue", 1.1)),
        line("Dados de outros sistemas podem chegar no padrão FHIR, e são aceitos item por item.",
             "Data from other systems can arrive in the FHIR standard, and is accepted item by item.",
             "Los datos de otros sistemas pueden llegar en el estándar FHIR, y se aceptan uno por uno.",
             play("import", 1.1)),
        line("E o estoque controla luvas, gaze e outros insumos por lote e validade.",
             "And stock keeps track of gloves, gauze and other supplies by lot and expiry date.",
             "Y las existencias controlan guantes, gasas y otros materiales por lote y caducidad.",
             play("stock", 1.1)),
    ], clip="pharmacy"),

    scene("money", ("Cobrança e recebimento", "Charges and payments", "Cobros y pagos"), [
        line("De volta à recepção, o atendimento vira cobrança. O recebimento é anotado, e o saldo da Ana zera.",
             "Back at the front desk, the visit becomes a charge. The payment is written down, and Ana's balance goes to zero.",
             "De vuelta en recepción, la atención se convierte en un cobro. Se anota el pago, y el saldo de Ana queda a cero.",
             play("open", 1.4), play("charge", 1.2), play("receive", 1.1)),
        line("Nada se apaga do histórico: uma correção entra como linha nova. E o Prescripta só anota o que foi pago, não movimenta dinheiro.",
             "Nothing is erased from the history: a correction goes in as a new line. And Prescripta only writes down what was paid. It doesn't move money.",
             "Nada se borra del historial: una corrección entra como una línea nueva. Y Prescripta solo anota lo que se ha pagado, no mueve dinero."),
    ], clip="money"),

    scene("clinics", ("Duas clínicas, uma conta", "Two clinics, one account", "Dos clínicas, una cuenta"), [
        line("Esta psicóloga trabalha em duas clínicas com a mesma conta. Ao trocar, mudam os pacientes, a agenda e as permissões.",
             "This psychologist works at two clinics with one account. When she switches, the patients, schedule and permissions all change.",
             "Esta psicóloga trabaja en dos clínicas con la misma cuenta. Al cambiar, cambian los pacientes, la agenda y los permisos.",
             play("sign-in", 1.5), play("switch", 1.0)),
    ], clip="clinics"),

    scene("management", ("Equipe, módulos e IA", "Team, modules and AI", "Equipo, módulos e IA"), [
        line("Na administração ficam a equipe, os módulos ligados e os limites do plano. Administrar o sistema não dá acesso clínico.",
             "Administrators look after the team, the active modules and the plan limits. Running the system gives no clinical access.",
             "En administración están el equipo, los módulos activos y los límites del plan. Administrar el sistema no da acceso clínico.",
             play("sign-in", 1.6), play("team", 1.2), play("modules", 1.2)),
        line("A inteligência artificial externa vem desligada. Mesmo sem ela, tudo o que você viu continua funcionando.",
             "External artificial intelligence comes switched off. Even without it, everything you have seen keeps working.",
             "La inteligencia artificial externa viene apagada. Incluso sin ella, todo lo que ha visto sigue funcionando.",
             play("ai", 1.0)),
    ], clip="management"),

    scene("evidence", ("Pesquisa com dados sintéticos", "Research on synthetic data", "Investigación con datos sintéticos"), [
        line("Para quem pesquisa, há estudos com protocolo, coorte e análise, feitos só com dados sintéticos. Os resultados são exploratórios e não provam causa.",
             "For researchers, there are studies with a protocol, a cohort and an analysis, using synthetic data only. The results are exploratory and don't prove cause.",
             "Para quien investiga, hay estudios con protocolo, cohorte y análisis, hechos solo con datos sintéticos. Los resultados son exploratorios y no prueban causas.",
             play("sign-in", 1.6), play("study", 1.1), play("analysis", 1.0)),
    ], clip="evidence"),

    scene("audit", ("Auditoria e relatórios", "Audit trail and reports", "Auditoría e informes"), [
        line("A auditoria guarda quem fez o quê, e quando.",
             "The audit trail keeps who did what, and when.",
             "La auditoría guarda quién hizo qué, y cuándo.",
             play("sign-in", 1.6), play("events", 1.1)),
        line("O relatório sai com um código de verificação, que permite conferir se o arquivo foi alterado.",
             "Each report carries a verification code, so you can check whether the file was altered.",
             "El informe sale con un código de verificación, que permite comprobar si el archivo ha cambiado.",
             play("reports", 1.0)),
    ], clip="audit"),

    scene("flow", ("Como funciona por dentro", "How it works inside", "Cómo funciona por dentro"), [
        line("Por dentro, o caminho é sempre o mesmo. A tela fala com a API, e a API chama os serviços, onde moram as regras.",
             "Inside, the path is always the same. The screen talks to the API, and the API calls the services, where the rules live.",
             "Por dentro, el camino es siempre el mismo. La pantalla habla con la API, y la API llama a los servicios, donde viven las reglas.",
             {"at": 0.35, "show": 1}, {"at": 0.52, "show": 2}, {"at": 0.72, "show": 3}),
        line("O banco de dados confere a clínica em cada linha. Se o programa esquecer um filtro, ele não entrega dados de outra.",
             "The database checks the clinic on every row. If the program forgets a filter, it won't hand over another clinic's data.",
             "La base de datos comprueba la clínica en cada fila. Si el programa olvida un filtro, no entrega datos de otra.",
             {"at": 0, "show": 4}),
        line("A decisão volta junto com a evidência que a sustenta, e pode virar relatório. A inteligência artificial fica ao lado: explica, mas não decide.",
             "The decision comes back with the evidence behind it, and can become a report. Artificial intelligence stays to one side: it explains, but doesn't decide.",
             "La decisión vuelve con la evidencia que la sostiene, y puede convertirse en un informe. La inteligencia artificial queda al lado: explica, pero no decide.",
             {"at": 0.02, "show": 5}, {"at": 0.2, "show": 6}, {"at": 0.42, "show": 7}, {"at": 0.6, "show": 8}),
    ], card="flow", text=tr(
        {"rows": [
            {"kind": "path", "label": "O pedido vai", "items": [["Tela", "React e TypeScript"], ["API", "FastAPI, contratos verificados"], ["Serviços e regras", "Python, sem IA na decisão"], ["PostgreSQL", "Cada clínica separada por linha"]]},
            {"kind": "path", "label": "A resposta volta", "items": [["Decisão", "Bloqueia, pede revisão ou se abstém"], ["Evidência", "Regra, fonte e auditoria"], ["Relatório", "PDF com código de verificação"]]},
            {"kind": "aside", "items": [["IA assistiva", "Opcional. Explica com a fonte ao lado e nunca muda o resultado."]]}]},
        {"rows": [
            {"kind": "path", "label": "The request goes in", "items": [["Screen", "React and TypeScript"], ["API", "FastAPI, checked contracts"], ["Services and rules", "Python, no AI in the decision"], ["PostgreSQL", "Clinics separated row by row"]]},
            {"kind": "path", "label": "The answer comes back", "items": [["Decision", "Blocks, asks for review or abstains"], ["Evidence", "Rule, source and audit trail"], ["Report", "PDF with a verification code"]]},
            {"kind": "aside", "items": [["Assistive AI", "Optional. Explains with the source beside it and never changes the result."]]}]},
        {"rows": [
            {"kind": "path", "label": "La petición entra", "items": [["Pantalla", "React y TypeScript"], ["API", "FastAPI, contratos verificados"], ["Servicios y reglas", "Python, sin IA en la decisión"], ["PostgreSQL", "Clínicas separadas fila a fila"]]},
            {"kind": "path", "label": "La respuesta vuelve", "items": [["Decisión", "Bloquea, pide revisión o se abstiene"], ["Evidencia", "Regla, fuente y auditoría"], ["Informe", "PDF con código de verificación"]]},
            {"kind": "aside", "items": [["IA de apoyo", "Opcional. Explica con la fuente al lado y nunca cambia el resultado."]]}]})),

    scene("facts", ("Como a qualidade é verificada", "How quality is checked", "Cómo se verifica la calidad"), [
        line("Uma versão só é publicada depois de passar por milhares de testes: regras, telas, acessibilidade, segurança e percursos completos no navegador.",
             "A version is only published after passing thousands of tests: rules, screens, accessibility, security and full journeys in a real browser.",
             "Una versión solo se publica tras superar miles de pruebas: reglas, pantallas, accesibilidad, seguridad y recorridos completos en el navegador.",
             {"at": 0, "show": 3}),
        line("O projeto também põe à prova as ferramentas de qualidade que usa. Quando acha um defeito nelas, propõe a correção no repositório de origem.",
             "The project also puts its own quality tools to the test. When it finds a fault in one, it proposes the fix in that tool's repository.",
             "El proyecto también pone a prueba las herramientas de calidad que usa. Cuando encuentra un fallo en ellas, propone la corrección en su repositorio.",
             {"at": 0.05, "show": 5}),
    ], card="facts", text=tr(*(
        {"rows": [
            {"kind": "numbers", "items": [[thousands(number("backend"))[i], a[i]], [thousands(number("frontend"))[i], b[i]], [thousands(number("browser"))[i], c[i]]]},
            {"kind": "aside", "items": [[d[i], e[i]]]}, {"kind": "aside", "items": [[f[i], g[i]]]}]}
        for i in range(3)
        for a, b, c, d, e, f, g in [(
            ("testes do servidor em PostgreSQL", "server tests on PostgreSQL", "pruebas del servidor en PostgreSQL"),
            ("testes da interface", "interface tests", "pruebas de la interfaz"),
            ("percursos em navegador real", "real-browser journeys", "recorridos en un navegador real"),
            ("Aberto", "Open", "Abierto"),
            ("Resultados, falhas achadas e o que não foi testado estão no repositório.", "Results, faults found and what was not tested are in the repository.", "Resultados, fallos encontrados y lo que no se probó están en el repositorio."),
            ("Ferramentas", "Tools", "Herramientas"),
            ("Assertiva, Derivanta, desenho e execução de testes funcionais, todas de código aberto.", "Assertiva, Derivanta, functional test design and execution, all open source.", "Assertiva, Derivanta, diseño y ejecución de pruebas funcionales, todas de código abierto."))]
    ))),

    scene("close", ("Instalar e continuar", "Install it and go further", "Instalarlo y seguir"), [
        line("Para usar no seu computador, baixe o projeto e inicie com o Docker. O guia explica cada passo, também sem Docker.",
             "To run it on your computer, download the project and start it with Docker. The guide explains every step, with or without Docker.",
             "Para usarlo en su ordenador, descargue el proyecto e inícielo con Docker. La guía explica cada paso, también sin Docker."),
        line("Não use dados reais, e não decida um tratamento por aqui. Explore, questione, e conte o que encontrou.",
             "Don't enter real data, and don't use it to decide a treatment. Explore it, question it, and tell us what you find.",
             "No use datos reales, ni decida un tratamiento con esto. Explore, cuestione y cuente lo que ha encontrado."),
    ], card="close", after=1.2, text=tr(
        {"headline": "Experimente, leia o código, participe", "url": "soturine.github.io/Prescripta", "commands": [f"git clone https://{REPO}", "docker compose up --build"], "note": "Projeto educacional. Não use para decidir tratamento."},
        {"headline": "Try it, read the code, take part", "url": "soturine.github.io/Prescripta/en", "commands": [f"git clone https://{REPO}", "docker compose up --build"], "note": "Educational project. Do not use it to decide treatment."},
        {"headline": "Pruébelo, lea el código, participe", "url": "soturine.github.io/Prescripta/es", "commands": [f"git clone https://{REPO}", "docker compose up --build"], "note": "Proyecto educativo. No lo use para decidir un tratamiento."})),
]

board = {"id": "tour", "locales": list(L), "title": tr("Prescripta: um dia na clínica", "Prescripta: a day at the clinic", "Prescripta: un día en la clínica"),
         "poster": {"scene": "check", "line": 1, "at": 0.25}, "scenes": scenes}
Path(__file__).with_suffix(".json").write_text(json.dumps(board, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
print({l: sum(len(x["say"][l].split()) for s in scenes for x in s["lines"]) for l in L}, "palavras;", len(scenes), "cenas")
