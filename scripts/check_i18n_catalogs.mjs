import { globSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const catalogs = {
  "pt-BR": JSON.parse(readFileSync(resolve(root, "frontend/src/i18n/locales/pt-BR.json"), "utf8")),
  "en-US": JSON.parse(readFileSync(resolve(root, "frontend/src/i18n/locales/en-US.json"), "utf8")),
  "es-ES": JSON.parse(readFileSync(resolve(root, "frontend/src/i18n/locales/es-ES.json"), "utf8")),
};

function flatten(value, prefix = "", result = new Map()) {
  for (const [key, child] of Object.entries(value)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof child === "string" && child.trim()) result.set(path, child);
    else if (child && typeof child === "object" && !Array.isArray(child)) flatten(child, path, result);
    else throw new Error(`Invalid or empty catalog value at ${path}`);
  }
  return result;
}

function placeholders(value) {
  return [...value.matchAll(/{{\s*([\w.]+)\s*}}/g)].map((match) => match[1]).sort();
}

const flat = Object.fromEntries(Object.entries(catalogs).map(([locale, value]) => [locale, flatten(value)]));
const referenceKeys = [...flat["pt-BR"].keys()].sort();
for (const locale of Object.keys(catalogs).slice(1)) {
  const comparedKeys = [...flat[locale].keys()].sort();
  if (JSON.stringify(referenceKeys) !== JSON.stringify(comparedKeys)) {
    const missing = referenceKeys.filter((key) => !flat[locale].has(key));
    const orphan = comparedKeys.filter((key) => !flat["pt-BR"].has(key));
    throw new Error(`Catalog key mismatch in ${locale}. missing=${missing.join(",")} orphan=${orphan.join(",")}`);
  }
  for (const key of referenceKeys) {
    const expected = placeholders(flat["pt-BR"].get(key));
    const actual = placeholders(flat[locale].get(key));
    if (JSON.stringify(expected) !== JSON.stringify(actual)) {
      throw new Error(`Placeholder mismatch at ${key}: pt-BR=${expected} ${locale}=${actual}`);
    }
  }
}
// "ã", "õ" e "ç" não existem em espanhol: são sinal de texto que ficou sem traduzir.
const untranslated = referenceKeys.filter((key) => key !== "locale.pt-BR" && /[ãõç]/i.test(flat["es-ES"].get(key)));
if (untranslated.length) throw new Error(`Portuguese left in es-ES: ${untranslated.join(", ")}`);

const migratedFiles = [
  "frontend/src/components/Layout.tsx",
  "frontend/src/components/Sidebar.tsx",
  "frontend/src/components/LanguageSelector.tsx",
  "frontend/src/components/PatientDocuments.tsx",
  "frontend/src/components/ThemeSelector.tsx",
  "frontend/src/components/PatientForm.tsx",
  "frontend/src/components/PrescriptionForm.tsx",
  "frontend/src/pages/Dashboard.tsx",
  "frontend/src/pages/Login.tsx",
  "frontend/src/pages/Help.tsx",
  "frontend/src/pages/Pharmacy.tsx",
  "frontend/src/pages/Evidence.tsx",
  "frontend/src/pages/Research.tsx",
  "frontend/src/pages/Patients.tsx",
  "frontend/src/pages/PatientDetails.tsx",
  "frontend/src/pages/PrescriptionCheck.tsx",
  "frontend/src/pages/Audit.tsx",
  "frontend/src/components/AlternativeMedicationsCard.tsx",
  "frontend/src/components/ClinicalContextGraphCard.tsx",
  "frontend/src/components/ClinicalProfileCard.tsx",
  "frontend/src/components/CompatibilityBadge.tsx",
  "frontend/src/components/DoseAccumulationCard.tsx",
  "frontend/src/components/FunctionalProfileCard.tsx",
  "frontend/src/components/LoadingState.tsx",
  "frontend/src/components/MedicationForm.tsx",
  "frontend/src/components/MedicationOrganProcessingCard.tsx",
  "frontend/src/components/PatientRiskFactorsCard.tsx",
  "frontend/src/components/ProtectedRoute.tsx",
  "frontend/src/components/QuickTriageForm.tsx",
  "frontend/src/components/RagEvidencePanel.tsx",
  "frontend/src/components/SourceBadge.tsx",
  "frontend/src/components/ui/DemoContext.tsx",
  "frontend/src/components/ui/Modal.tsx",
  "frontend/src/components/ui/TechnicalDetails.tsx",
  "frontend/src/components/research/AttritionFlow.tsx",
  "frontend/src/components/research/CohortBuilder.tsx",
  "frontend/src/components/research/PopulationAnalytics.tsx",
  "frontend/src/components/research/ComparativeResearchPanel.tsx",
  "frontend/src/components/research/TerminologyOmopPanel.tsx",
  "frontend/src/pages/AccessDenied.tsx",
  "frontend/src/pages/AISettings.tsx",
  "frontend/src/pages/ClinicalImports.tsx",
  "frontend/src/pages/Medications.tsx",
  "frontend/src/pages/Protocols.tsx",
  "frontend/src/pages/Reports.tsx",
  "frontend/src/pages/Users.tsx",
];
const forbiddenResiduals = ["Medication Safety", "Pharmacy workflow", ">Sources<", ">Workspace<"];
for (const file of migratedFiles) {
  const source = readFileSync(resolve(root, file), "utf8");
  if (!source.includes("useTranslation")) throw new Error(`Migrated file does not use i18n: ${file}`);
  for (const residual of forbiddenResiduals) {
    if (source.includes(residual)) throw new Error(`Hardcoded residual '${residual}' in ${file}`);
  }
}

// Chave escrita errada aparece crua na tela. Olha o primeiro argumento de cada t(...), inclusive em ternário.
function firstArgument(source, start) {
  let depth = 0;
  let quote = "";
  for (let at = start; at < source.length; at += 1) {
    const char = source[at];
    if (quote) {
      if (char === "\\") at += 1;
      else if (char === quote) quote = "";
    } else if ("\"'`".includes(char)) quote = char;
    else if ("([{".includes(char)) depth += 1;
    else if (")]}".includes(char) && depth-- === 0) return source.slice(start, at);
    else if (char === "," && depth === 0) return source.slice(start, at);
  }
  return "";
}

const namespaces = new Set(Object.keys(catalogs["pt-BR"]));
const known = new Set(referenceKeys.map((key) => key.replace(/_(one|other)$/, "")));
const unknown = [];
for (const file of globSync("frontend/src/**/*.{ts,tsx}", { cwd: root })) {
  if (/\.test\.tsx?$/.test(file)) continue;
  const source = readFileSync(resolve(root, file), "utf8");
  for (const call of source.matchAll(/(?<![\w$])t\(/g)) {
    for (const [, , key] of firstArgument(source, call.index + call[0].length).matchAll(/(["'])([\w.]+)\1/g)) {
      if (namespaces.has(key.split(".")[0]) && key.includes(".") && !known.has(key)) unknown.push(`${file}: ${key}`);
    }
  }
}
// Ação de auditoria sem rótulo chega à tela com o código em inglês.
for (const file of globSync("backend/app/**/*.py", { cwd: root })) {
  for (const [, action] of readFileSync(resolve(root, file), "utf8").matchAll(/(?:\baction=|_?audit\w*\(\s*(?:(?:self\.)?db,\s*)?)"([a-z_]+\.[a-z_.]+)"/g)) {
    const key = `auditActions.${action.replaceAll(".", "_")}`;
    if (!known.has(key)) unknown.push(`${file}: ${key}`);
  }
}
if (unknown.length) throw new Error(`Unknown catalog keys:\n${unknown.join("\n")}`);

console.log(`i18n catalogs OK: ${referenceKeys.length} aligned keys, placeholders and migrated surfaces checked.`);
