# Prescripta: a day at the clinic

## 00:00 What Prescripta is

This is Prescripta: an open-source system for clinics where several professions care for the same people.

It is an educational project. It has not been clinically validated, and everyone you are about to see is made up.

> A day at the clinic, with safer prescribing  
> Open-source educational project. Fictional data only.  
> Schedule, Visit notes, Portal, Pharmacy, Finance, Research

## 00:13 Try it with nothing to install

You don't need to install anything to look around. The demo runs entirely in your browser, in three languages, in a light or dark theme.

Each button signs you in with a different job, and the guided tours walk you through it step by step.

Let's follow one day, with a fictional patient called Ana.

## 00:32 The patient asks for a visit

On her phone, Ana signs in to the clinic's portal. Her visits are there, along with the documents the team has shared.

She picks the kind of visit and a free time, and sends her request. The time is held until the clinic answers.

The portal never opens the medical record. Ana sees only what was shared, and the team can take it back.

> Visits and documents on the phone  
> Time held until the clinic answers  
> Never opens the medical record

## 00:53 Front desk and schedule

At the front desk, today's schedule is already open: who is coming, who has arrived, and who will see them.

Requests from the portal land here. One click approves the visit, and its history shows what happened.

Booking a visit gives no access to the medical record. For that, you need to be part of the person's care.

## 01:12 Notes for each profession

Each profession writes in its own kind of note. This one is from physiotherapy, with pain, function and plan.

Once signed, the text never changes. If something is wrong, the correction goes alongside it, with the reason, and both stay visible.

## 01:28 A report that arrives on paper

Ana has brought an old report. The physician attaches the file, and the system reads the text.

It picks out possible allergies and medicines, and shows the sentence and page each one came from. The diabetes is her mother's, so it stays off the list.

Nothing enters the chart by itself. The physician accepts the allergy, and whatever is left unticked is recorded as rejected.

## 01:53 A blocked prescription

Now, the prescription. The physician picks Ana and Novalgina, a pain reliever, then sets the dose, how often, and the route.

The prescription is blocked. Ana has a recorded allergy to dipyrone, the active ingredient in Novalgina. The app is in English, but the rule text is still in Portuguese.

A fixed rule makes the decision, and the same data always gets the same answer. Artificial intelligence may explain it, but it never changes the result.

And when something is missing, it says so. For Carlos, the answer is that there isn't enough data, rather than a guess.

## 02:31 Pharmacy, catalogue and stock

The pharmacist reviews the case independently, records an intervention, and waits for the prescriber's answer.

In the catalogue, every medicine shows where its data came from and whether someone has reviewed it. Anything unreviewed is marked as pending.

Data from other systems can arrive in the FHIR standard, and is accepted item by item.

And stock keeps track of gloves, gauze and other supplies by lot and expiry date.

## 02:58 Charges and payments

Back at the front desk, the visit becomes a charge. The payment is written down, and Ana's balance goes to zero.

Nothing is erased from the history: a correction goes in as a new line. And Prescripta only writes down what was paid. It doesn't move money.

## 03:14 Two clinics, one account

This psychologist works at two clinics with one account. When she switches, the patients, schedule and permissions all change.

## 03:23 Team, modules and AI

Administrators look after the team, the active modules and the plan limits. Running the system gives no clinical access.

External artificial intelligence comes switched off. Even without it, everything you have seen keeps working.

## 03:37 Research on synthetic data

For researchers, there are studies with a protocol, a cohort and an analysis, using synthetic data only. The results are exploratory and don't prove cause.

## 03:48 Audit trail and reports

The audit trail keeps who did what, and when.

Each report carries a verification code, so you can check whether the file was altered.

## 03:59 How it works inside

Inside, the path is always the same. The screen talks to the API, and the API calls the services, where the rules live.

The database checks the clinic on every row. If the program forgets a filter, it won't hand over another clinic's data.

The decision comes back with the evidence behind it, and can become a report. Artificial intelligence stays to one side: it explains, but doesn't decide.

> The request goes in  
> Screen: React and TypeScript  
> API: FastAPI, checked contracts  
> Services and rules: Python, no AI in the decision  
> PostgreSQL: Clinics separated row by row  
> The answer comes back  
> Decision: Blocks, asks for review or abstains  
> Evidence: Rule, source and audit trail  
> Report: PDF with a verification code  
> Assistive AI: Optional. Explains with the source beside it and never changes the result.

## 04:25 How quality is checked

A version is only published after passing thousands of tests: rules, screens, accessibility, security and full journeys in a real browser.

The project also puts its own quality tools to the test. When it finds a fault in one, it proposes the fix in that tool's repository.

> 2,328: server tests on PostgreSQL  
> 391: interface tests  
> 87: real-browser journeys  
> Open: Results, faults found and what was not tested are in the repository.  
> Tools: Assertiva, Derivanta, functional test design and execution, all open source.

## 04:43 Install it and go further

To run it on your computer, download the project and start it with Docker. The guide explains every step, with or without Docker.

Don't enter real data, and don't use it to decide a treatment. Explore it, question it, and tell us what you find.

> Try it, read the code, take part  
> soturine.github.io/Prescripta/en  
> Educational project. Do not use it to decide treatment.  
> `git clone https://github.com/Soturine/Prescripta`  
> `docker compose up --build`
